# -*- coding: utf-8 -*-
"""Конфигурация Company AI из переменных окружения (.env)."""

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = ROOT_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)


@dataclass(frozen=True)
class Settings:
    app_name: str = "Company AI"
    version: str = "1.0.0"

    # Локальный контур (Ollama GPU)
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3.5:9b")
    ollama_embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
    ollama_num_ctx: int = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
    ollama_timeout: float = float(os.getenv("OLLAMA_TIMEOUT", "180.0"))
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")

    # Облачный контур РФ (RouterAI -> DeepSeek)
    routerai_api_key: str = os.getenv("ROUTERAI_API_KEY", "").strip()
    routerai_api_url: str = os.getenv("ROUTERAI_API_URL", "https://routerai.ru/api/v1").rstrip("/")
    routerai_model: str = os.getenv("ROUTERAI_MODEL", "deepseek/deepseek-v4.1-flash-1017").strip()
    routerai_timeout: float = float(os.getenv("ROUTERAI_TIMEOUT", "60.0"))

    # Лимиты контекста и RAG
    max_direct_context_chars: int = int(os.getenv("MAX_DIRECT_CONTEXT_CHARS", "40000"))
    chunk_size: int = int(os.getenv("RAG_CHUNK_SIZE", "1200"))
    chunk_overlap: int = int(os.getenv("RAG_CHUNK_OVERLAP", "200"))

    # Observability (Arize Phoenix / OpenTelemetry)
    phoenix_enabled: bool = os.getenv("PHOENIX_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")
    phoenix_collector_endpoint: str = os.getenv(
        "PHOENIX_COLLECTOR_ENDPOINT",
        "https://aida-platform.ru:6006/v1/traces",
    ).strip()
    phoenix_project_name: str = os.getenv("PHOENIX_PROJECT_NAME", "company-ai").strip()
    phoenix_api_key: str = os.getenv("PHOENIX_API_KEY", "").strip()
    phoenix_mask_pii: bool = os.getenv("PHOENIX_MASK_PII", "true").strip().lower() in ("1", "true", "yes", "on")

    # Папки данных
    skills_dir: Path = ROOT_DIR / "skills"
    uploads_dir: Path = ROOT_DIR / "backend" / "uploads"
    exports_dir: Path = ROOT_DIR / "backend" / "exports"


settings = Settings()
