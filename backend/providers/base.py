# -*- coding: utf-8 -*-
"""Базовый интерфейс и типы для LLM-провайдеров Company AI."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_rub: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseLLMProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Идентификатор провайдера ('ollama' или 'routerai')."""

    @property
    @abstractmethod
    def is_local(self) -> bool:
        """True, если провайдер работает строго локально без выхода в интернет."""

    @abstractmethod
    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        """Выполняет запрос к LLM и возвращает стандартизированный ответ."""
