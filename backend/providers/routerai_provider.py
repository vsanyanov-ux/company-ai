# -*- coding: utf-8 -*-
"""
providers/routerai_provider.py — Облачный провайдер РФ (routerai.ru -> DeepSeek).
Вызывается только после обезличивания данных через PIIMaskingContext.
"""

import time
from typing import Dict, List
import httpx

from core.config import settings
from providers.base import BaseLLMProvider, LLMResponse


class RouterAIConfigError(RuntimeError):
    """Выбрасывается, если не задан ROUTERAI_API_KEY."""


class RouterAIProvider(BaseLLMProvider):
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float | None = None,
    ):
        self.api_key = (api_key if api_key is not None else settings.routerai_api_key).strip()
        self.base_url = (base_url or settings.routerai_api_url).rstrip("/")
        self.default_model = default_model or settings.routerai_model
        self.timeout = timeout or settings.routerai_timeout

    @property
    def name(self) -> str:
        return "routerai"

    @property
    def is_local(self) -> bool:
        return False

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        if not self.api_key:
            raise RouterAIConfigError(
                "Не задан ROUTERAI_API_KEY в файле .env. Добавьте ключ или переключитесь на локальный режим (Ollama)."
            )

        target_model = model or self.default_model
        t0 = time.perf_counter()

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature,
        }

        async with httpx.AsyncClient(timeout=self.timeout, trust_env=False) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        choices = data.get("choices") or []
        content = ""
        if choices:
            content = (choices[0].get("message") or {}).get("content", "")

        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0) or 0)
        out_tok = int(usage.get("completion_tokens", 0) or 0)

        return LLMResponse(
            text=content,
            provider=self.name,
            model=target_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            cost_rub=round((in_tok * 3.36 + out_tok * 33.6) / 1_000_000, 4),
        )
