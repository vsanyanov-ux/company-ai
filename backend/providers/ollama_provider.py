# -*- coding: utf-8 -*-
"""
providers/ollama_provider.py — Строго локальный провайдер (Ollama на GPU).
Не выполняет никаких сетевых запросов за пределы localhost / 127.0.0.1.
"""

import time
from typing import Dict, List
from urllib.parse import urlparse
import httpx

from core.config import settings
from providers.base import BaseLLMProvider, LLMResponse


class LocalSecurityViolation(RuntimeError):
    """Выбрасывается, если OLLAMA_URL указывает не на локальный адрес."""


def _validate_local_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise LocalSecurityViolation(
            f"Локальный провайдер запрещает внешний URL: {url}. Разрешены только 127.0.0.1 / localhost."
        )
    return url.rstrip("/")


class OllamaProvider(BaseLLMProvider):
    def __init__(
        self,
        base_url: str | None = None,
        default_model: str | None = None,
        num_ctx: int | None = None,
        timeout: float | None = None,
    ):
        self.base_url = _validate_local_url(base_url or settings.ollama_url)
        self.default_model = default_model or settings.ollama_model
        self.num_ctx = num_ctx or settings.ollama_num_ctx
        self.timeout = timeout or settings.ollama_timeout

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def is_local(self) -> bool:
        return True

    async def list_models(self) -> List[str]:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            resp = await client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]

    async def embed(self, text: str, model: str | None = None) -> List[float]:
        embed_model = model or settings.ollama_embed_model
        async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
            resp = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": embed_model, "prompt": text},
            )
            resp.raise_for_status()
            return resp.json().get("embedding", [])

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        target_model = model or self.default_model
        t0 = time.perf_counter()

        payload = {
            "model": target_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.num_ctx,
            },
        }

        async with httpx.AsyncClient(timeout=self.timeout, trust_env=False) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        latency_ms = int((time.perf_counter() - t0) * 1000)
        message = data.get("message") or {}
        content = message.get("content", "")

        return LLMResponse(
            text=content,
            provider=self.name,
            model=target_model,
            input_tokens=int(data.get("prompt_eval_count", 0) or 0),
            output_tokens=int(data.get("eval_count", 0) or 0),
            latency_ms=latency_ms,
            cost_rub=0.0,
        )
