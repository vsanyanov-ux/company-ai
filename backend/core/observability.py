# -*- coding: utf-8 -*-
"""
core/observability.py — Интеграция трассировки с Arize Phoenix (OpenTelemetry / OpenInference).

Обеспечивает:
- Отправку трейсов (Chain, Guardrail, Retriever, LLM) на сервер Arize Phoenix.
- Строгое соблюдение 152-ФЗ: перед записью в спаны тексты обезличиваются через PIIMaskingContext,
  а при уровне риска `red` (ДСП/СЕКРЕТНО/паспорта/счета) содержимое полностью редактируется.
- Безопасную деградацию: если Phoenix недоступен или отключён, приложение продолжает работу без сбоев.
"""

import logging
from typing import Any, Dict, Optional

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode, Tracer

from core.config import settings
from core.pii_guard import PIIMaskingContext

logger = logging.getLogger("company_ai.observability")

_INITIALIZED: bool = False
_LAST_ERROR: Optional[str] = None
_TRACER_PROVIDER: Any = None


def _normalize_traces_endpoint(endpoint: str) -> str:
    """Гарантирует путь /v1/traces для OTLP HTTP/protobuf эндпоинта Phoenix."""
    ep = (endpoint or "").strip().rstrip("/")
    if not ep:
        return ""
    if not ep.endswith("/v1/traces"):
        ep = f"{ep}/v1/traces"
    return ep


def init_observability(force: bool = False) -> bool:
    """Инициализирует экспорт трейсов в Arize Phoenix через phoenix.otel.register."""
    global _INITIALIZED, _LAST_ERROR, _TRACER_PROVIDER

    if _INITIALIZED and not force:
        return True

    endpoint = _normalize_traces_endpoint(settings.phoenix_collector_endpoint)
    if not settings.phoenix_enabled or not endpoint:
        _LAST_ERROR = None
        return False

    try:
        from phoenix.otel import register

        kwargs: Dict[str, Any] = {
            "endpoint": endpoint,
            "project_name": settings.phoenix_project_name or "company-ai",
            "batch": True,
            "protocol": "http/protobuf",
            "set_global_tracer_provider": True,
            "verbose": False,
        }
        if settings.phoenix_api_key:
            kwargs["api_key"] = settings.phoenix_api_key

        _TRACER_PROVIDER = register(**kwargs)
        _INITIALIZED = True
        _LAST_ERROR = None
        logger.info(
            "Arize Phoenix observability initialized: endpoint=%s project=%s",
            endpoint,
            settings.phoenix_project_name,
        )
        return True
    except Exception as exc:
        _LAST_ERROR = str(exc)
        logger.warning("Не удалось инициализировать Arize Phoenix observability: %s", exc)
        return False


def shutdown_observability() -> None:
    """Сбрасывает буфер и корректно завершает TracerProvider при остановке сервера."""
    if _TRACER_PROVIDER is not None:
        try:
            if hasattr(_TRACER_PROVIDER, "force_flush"):
                _TRACER_PROVIDER.force_flush(timeout_millis=5000)
            if hasattr(_TRACER_PROVIDER, "shutdown"):
                _TRACER_PROVIDER.shutdown()
        except Exception as exc:
            logger.warning("Ошибка при завершении Arize Phoenix TracerProvider: %s", exc)


def get_tracer(name: str = "company_ai") -> Tracer:
    """Возвращает OpenTelemetry Tracer (безопасный no-op, если провайдер не настроен)."""
    return trace.get_tracer(name)


def sanitize_for_trace(
    text: str,
    scan_level: str = "green",
    mask_amounts: bool = True,
    max_chars: int = 4000,
) -> str:
    """
    Подготавливает текст для записи в спан Arize Phoenix с учётом 152-ФЗ.
    - При уровне риска 'red' текст полностью скрывается.
    - При включённом phoenix_mask_pii текст обезличивается через PIIMaskingContext.
    """
    if not text:
        return ""

    if settings.phoenix_mask_pii:
        if scan_level == "red":
            return "[REDACTED: критичные данные / ДСП — локальный контур 152-ФЗ]"
        ctx = PIIMaskingContext(mask_amounts=mask_amounts)
        sanitized = ctx.mask(text)
    else:
        sanitized = text

    if len(sanitized) > max_chars:
        return sanitized[:max_chars] + "\n...[truncated]"
    return sanitized


def mark_span_error(span: trace.Span, exc: Exception) -> None:
    """Фиксирует исключение и статус ERROR в текущем спане."""
    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, str(exc)))


def get_observability_status() -> Dict[str, Any]:
    """Возвращает статус подключения Arize Phoenix для core.doctor и /api/health."""
    return {
        "enabled": settings.phoenix_enabled,
        "initialized": _INITIALIZED,
        "endpoint": _normalize_traces_endpoint(settings.phoenix_collector_endpoint),
        "project_name": settings.phoenix_project_name,
        "mask_pii": settings.phoenix_mask_pii,
        "error": _LAST_ERROR,
    }
