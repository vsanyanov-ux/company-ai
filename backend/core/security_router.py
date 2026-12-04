# -*- coding: utf-8 -*-
"""
core/security_router.py — Маршрутизатор «Светофор данных».

Режимы:
- local (🔴): Строго локально на Ollama GPU. Никакого интернета и облачных API.
- cloud_masked (🟡): Обязательное обратимое обезличивание через PIIMaskingContext -> RouterAI (DeepSeek РФ) -> Unmask.
- auto (🤖): Автосканирование текста и файлов. Критичные данные (паспорт, СНИЛС, р/с, грифы) -> local; остальное -> cloud_masked.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from openinference.semconv.trace import OpenInferenceSpanKindValues, SpanAttributes

from core.config import settings
from core.observability import get_tracer, mark_span_error, sanitize_for_trace
from core.pii_guard import PIIMaskingContext, PIIScanResult, scan_pii_risks
from providers.base import BaseLLMProvider, LLMResponse
from providers.ollama_provider import OllamaProvider
from providers.routerai_provider import RouterAIProvider


class SecurityMode(str, Enum):
    LOCAL = "local"
    CLOUD_MASKED = "cloud_masked"
    AUTO = "auto"


_TOKEN_PRESERVATION_INSTRUCTION = (
    "\n\n[ВАЖНО ПО БЕЗОПАСНОСТИ]: В тексте присутствуют обезличенные токены вида "
    "[FIO_1], [PHONE_1], [EMAIL_1], [INN_1], [COMPANY_1], [CONTRACT_1], [AMOUNT_1] и т.п. "
    "Сохраняй эти токены в ответе ТОЧНО В ТАКОМ ЖЕ ВИДЕ (в квадратных скобках, не изменяя и не склоняя их), "
    "чтобы локальная система могла подставить реальные значения обратно."
)


@dataclass
class RoutedExecutionResult:
    response: LLMResponse
    requested_mode: str
    effective_route: str  # "local" | "cloud_masked"
    scan_result: PIIScanResult
    masked_items: List[Dict[str, str]] = field(default_factory=list)
    masked_preview: str = ""
    route_reason: str = ""


class SecurityRouter:
    def __init__(
        self,
        ollama: Optional[OllamaProvider] = None,
        routerai: Optional[RouterAIProvider] = None,
    ):
        self.ollama = ollama or OllamaProvider()
        self.routerai = routerai or RouterAIProvider()

    def decide_route(
        self,
        mode: SecurityMode,
        full_text: str,
        force_local_reasons: Optional[List[str]] = None,
    ) -> tuple[str, PIIScanResult, str]:
        scan = scan_pii_risks(full_text)

        if mode == SecurityMode.LOCAL:
            return "local", scan, "Выбран строго локальный контур (Ollama GPU, без интернета)."

        if mode == SecurityMode.CLOUD_MASKED:
            return "cloud_masked", scan, "Выбран облачный контур РФ с принудительным обезличиванием."

        # Авто-режим: учитываем как текущий текст, так и критичные находки из полных файлов (до RAG-нарезки)
        if scan.level == "red" or force_local_reasons:
            merged_reasons = list(dict.fromkeys([*(scan.reasons or []), *(force_local_reasons or [])]))
            if scan.level != "red":
                scan = PIIScanResult(
                    level="red",
                    reasons=merged_reasons,
                    counts=scan.counts,
                )
            reasons = ", ".join(merged_reasons) if merged_reasons else "критические данные"
            return (
                "local",
                scan,
                f"Авто-защита: обнаружены критичные данные ({reasons}). Направлено локально на Ollama GPU.",
            )

        if not (self.routerai.api_key or settings.routerai_api_key):
            return (
                "local",
                scan,
                "Авто-режим: ключ ROUTERAI_API_KEY не задан, используется локальная Ollama GPU.",
            )

        return (
            "cloud_masked",
            scan,
            "Авто-режим: критичных секретов не найдено, данные обезличены и отправлены в RouterAI (РФ).",
        )

    @staticmethod
    def _build_local_messages(
        system_prompt: str,
        history_msgs: List[Dict[str, str]],
        user_prompt: str,
        context_text: str,
    ) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for h in history_msgs:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})

        final_user = user_prompt
        if context_text:
            final_user = f"=== ПРИКРЕПЛЁННЫЕ ДАННЫЕ ===\n{context_text}\n\n=== ЗАДАЧА ===\n{user_prompt}"
        messages.append({"role": "user", "content": final_user})
        return messages

    @staticmethod
    async def _call_llm_with_span(
        provider: BaseLLMProvider,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        scan_level: str,
        mask_amounts: bool,
        already_masked: bool = False,
    ) -> LLMResponse:
        tracer = get_tracer("company_ai.llm")
        with tracer.start_as_current_span("company_ai.llm.chat") as span:
            span.set_attribute(
                SpanAttributes.OPENINFERENCE_SPAN_KIND,
                OpenInferenceSpanKindValues.LLM.value,
            )
            span.set_attribute(SpanAttributes.LLM_PROVIDER, provider.name)
            span.set_attribute(SpanAttributes.LLM_MODEL_NAME, model)
            span.set_attribute("company_ai.is_local", provider.is_local)

            user_content = messages[-1].get("content", "") if messages else ""
            trace_input = (
                user_content[:4000]
                if already_masked
                else sanitize_for_trace(user_content, scan_level=scan_level, mask_amounts=mask_amounts)
            )
            span.set_attribute(SpanAttributes.INPUT_VALUE, trace_input)

            try:
                resp = await provider.chat(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                )
            except Exception as exc:
                mark_span_error(span, exc)
                raise

            span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_PROMPT, resp.input_tokens)
            span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_COMPLETION, resp.output_tokens)
            span.set_attribute(
                SpanAttributes.LLM_TOKEN_COUNT_TOTAL,
                resp.input_tokens + resp.output_tokens,
            )
            if resp.cost_rub:
                span.set_attribute(SpanAttributes.LLM_COST_TOTAL, resp.cost_rub)
            span.set_attribute("company_ai.latency_ms", resp.latency_ms)

            trace_output = (
                resp.text[:4000]
                if already_masked
                else sanitize_for_trace(resp.text, scan_level=scan_level, mask_amounts=mask_amounts)
            )
            span.set_attribute(SpanAttributes.OUTPUT_VALUE, trace_output)
            return resp

    async def execute(
        self,
        mode: SecurityMode,
        system_prompt: str,
        user_prompt: str,
        context_text: str = "",
        history: Optional[List[Dict[str, str]]] = None,
        model_override: Optional[str] = None,
        mask_amounts: bool = True,
        temperature: float = 0.2,
        force_local_reasons: Optional[List[str]] = None,
    ) -> RoutedExecutionResult:
        tracer = get_tracer("company_ai.router")
        with tracer.start_as_current_span("company_ai.security_router") as route_span:
            route_span.set_attribute(
                SpanAttributes.OPENINFERENCE_SPAN_KIND,
                OpenInferenceSpanKindValues.GUARDRAIL.value,
            )
            route_span.set_attribute("company_ai.requested_mode", mode.value)

            combined_for_scan = "\n".join(filter(None, [user_prompt, context_text]))
            effective_route, scan, route_reason = self.decide_route(
                mode,
                combined_for_scan,
                force_local_reasons=force_local_reasons,
            )
            route_span.set_attribute("company_ai.effective_route", effective_route)
            route_span.set_attribute("company_ai.pii_level", scan.level)
            route_span.set_attribute("company_ai.pii_findings", scan.total_findings)
            route_span.set_attribute("company_ai.route_reason", route_reason)

            history_msgs = history or []

            if effective_route == "local":
                messages = self._build_local_messages(system_prompt, history_msgs, user_prompt, context_text)
                llm_resp = await self._call_llm_with_span(
                    provider=self.ollama,
                    messages=messages,
                    model=model_override or settings.ollama_model,
                    temperature=temperature,
                    scan_level=scan.level,
                    mask_amounts=mask_amounts,
                    already_masked=False,
                )
                return RoutedExecutionResult(
                    response=llm_resp,
                    requested_mode=mode.value,
                    effective_route="local",
                    scan_result=scan,
                    masked_items=[],
                    masked_preview="",
                    route_reason=route_reason,
                )

            # Облачный контур с обратимым обезличиванием
            pii_ctx = PIIMaskingContext(mask_amounts=mask_amounts)

            masked_context = pii_ctx.mask(context_text) if context_text else ""
            masked_user = pii_ctx.mask(user_prompt)

            messages = [
                {"role": "system", "content": system_prompt + _TOKEN_PRESERVATION_INSTRUCTION}
            ]
            for h in history_msgs:
                messages.append({
                    "role": h.get("role", "user"),
                    "content": pii_ctx.mask(h.get("content", "")),
                })

            final_masked_user = masked_user
            if masked_context:
                final_masked_user = (
                    f"=== ПРИКРЕПЛЁННЫЕ ДАННЫЕ (ОБЕЗЛИЧЕНО) ===\n{masked_context}\n\n"
                    f"=== ЗАДАЧА ===\n{masked_user}"
                )
            messages.append({"role": "user", "content": final_masked_user})

            try:
                llm_resp = await self._call_llm_with_span(
                    provider=self.routerai,
                    messages=messages,
                    model=model_override or settings.routerai_model,
                    temperature=temperature,
                    scan_level=scan.level,
                    mask_amounts=mask_amounts,
                    already_masked=True,
                )
            except Exception as cloud_exc:
                # Резервный локальный контур: если RouterAI недоступен (502/таймаут), переключаемся на Ollama GPU
                fallback_reason = (
                    f"Облако RouterAI недоступно ({cloud_exc}). Выполнен резервный переход на локальную Ollama GPU."
                )
                route_span.set_attribute("company_ai.effective_route", "local")
                route_span.set_attribute("company_ai.route_reason", fallback_reason)
                route_span.set_attribute("company_ai.cloud_fallback", True)

                local_messages = self._build_local_messages(system_prompt, history_msgs, user_prompt, context_text)
                llm_resp = await self._call_llm_with_span(
                    provider=self.ollama,
                    messages=local_messages,
                    model=settings.ollama_model,
                    temperature=temperature,
                    scan_level=scan.level,
                    mask_amounts=mask_amounts,
                    already_masked=False,
                )
                return RoutedExecutionResult(
                    response=llm_resp,
                    requested_mode=mode.value,
                    effective_route="local",
                    scan_result=scan,
                    masked_items=[],
                    masked_preview="",
                    route_reason=fallback_reason,
                )

            llm_resp.text = pii_ctx.unmask(llm_resp.text)
            masked_items = pii_ctx.get_mapping_summary()
            route_span.set_attribute("company_ai.masked_count", len(masked_items))

            preview_src = masked_context[:2000] if masked_context else masked_user[:2000]
            return RoutedExecutionResult(
                response=llm_resp,
                requested_mode=mode.value,
                effective_route="cloud_masked",
                scan_result=scan,
                masked_items=masked_items,
                masked_preview=preview_src,
                route_reason=route_reason,
            )
