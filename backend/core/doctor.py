# -*- coding: utf-8 -*-
"""
core/doctor.py — Экспресс-диагностика здоровья Company AI.
Проверяет:
1. Локальную Ollama (доступность 127.0.0.1:11434, наличие qwen3.5:9b и nomic-embed-text).
2. Наличие NVIDIA GPU (nvidia-smi).
3. Конфигурацию RouterAI (ключ и URL).
4. Модуль PII Guard (проверка маскирования/размаскирования).
"""

import asyncio
import subprocess
from typing import Any, Dict

from core.config import settings
from core.observability import get_observability_status
from core.pii_guard import PIIMaskingContext
from providers.ollama_provider import OllamaProvider


async def run_diagnostics() -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "status": "ok",
        "ollama": {"ok": False, "url": settings.ollama_url, "models": [], "target_model": settings.ollama_model},
        "gpu": {"ok": False, "info": "Не обнаружена"},
        "routerai": {"ok": bool(settings.routerai_api_key), "url": settings.routerai_api_url, "model": settings.routerai_model},
        "pii_guard": {"ok": False},
        "phoenix": get_observability_status(),
    }

    # 1. Проверка Ollama
    try:
        ollama = OllamaProvider()
        models = await ollama.list_models()
        report["ollama"]["models"] = models
        report["ollama"]["ok"] = any(settings.ollama_model in m for m in models)
        if not report["ollama"]["ok"]:
            report["ollama"]["warning"] = f"Модель {settings.ollama_model} не найдена среди установленных"
    except Exception as e:
        report["ollama"]["error"] = str(e)
        report["status"] = "degraded"

    # 2. Проверка GPU
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            report["gpu"]["ok"] = True
            report["gpu"]["info"] = proc.stdout.strip()
    except Exception as e:
        report["gpu"]["error"] = str(e)

    # 3. Проверка PII Guard
    try:
        ctx = PIIMaskingContext()
        sample = "Иванов Иван Иванович, тел +7 999 123-45-67, ИНН 7701234567"
        masked = ctx.mask(sample)
        unmasked = ctx.unmask(masked)
        report["pii_guard"]["ok"] = ("7701234567" not in masked) and (unmasked == sample)
    except Exception as e:
        report["pii_guard"]["error"] = str(e)
        report["status"] = "degraded"

    return report


if __name__ == "__main__":
    import json
    res = asyncio.run(run_diagnostics())
    print(json.dumps(res, ensure_ascii=False, indent=2))
