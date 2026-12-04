# -*- coding: utf-8 -*-
"""Тесты безопасности, маскирования 152-ФЗ и маршрутизации Company AI."""

import io
import pytest

from core.pii_guard import PIIMaskingContext, scan_pii_risks
from core.security_router import SecurityMode, SecurityRouter
from export.doc_exporter import export_to_docx, export_to_xlsx
from ingestion.file_parser import parse_uploaded_file
from providers.base import BaseLLMProvider, LLMResponse
from providers.ollama_provider import LocalSecurityViolation, OllamaProvider


class _FakeLocalProvider(BaseLLMProvider):
    def __init__(self):
        self.called = False
        self.last_messages = []

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def is_local(self) -> bool:
        return True

    async def chat(self, messages, model=None, temperature=0.2) -> LLMResponse:
        self.called = True
        self.last_messages = messages
        return LLMResponse(text="Локальный ответ", provider="ollama", model="qwen3.5:9b")


class _FakeCloudProvider(BaseLLMProvider):
    def __init__(self, api_key: str = "test-key"):
        self.api_key = api_key
        self.called = False
        self.last_messages = []

    @property
    def name(self) -> str:
        return "routerai"

    @property
    def is_local(self) -> bool:
        return False

    async def chat(self, messages, model=None, temperature=0.2) -> LLMResponse:
        self.called = True
        self.last_messages = messages
        joined = "\n".join(m["content"] for m in messages)
        # Эмулируем возврат ответа модели с сохранёнными токенами
        return LLMResponse(
            text=f"Проверено для [COMPANY_1] (ИНН [INN_1]), контакт [FIO_1] ([PHONE_1]).",
            provider="routerai",
            model="deepseek/deepseek-v4.1-flash-1017",
        )


def test_ollama_rejects_external_url():
    with pytest.raises(LocalSecurityViolation):
        OllamaProvider(base_url="https://evil.example.com:11434")


def test_pii_mask_and_unmask_roundtrip():
    src = (
        "Договор № Д-123/26 с ООО «Альфа-Тех», ИНН 7701234567, "
        "контакт: Иванов Иван Иванович, тел +7 (999) 123-45-67, email: ivanov@alpha.ru, сумма 150 000 руб."
    )
    ctx = PIIMaskingContext(mask_amounts=True)
    masked = ctx.mask(src)

    assert "7701234567" not in masked
    assert "Иванов Иван Иванович" not in masked
    assert "123-45-67" not in masked
    assert "ivanov@alpha.ru" not in masked
    assert "ООО «Альфа-Тех»" not in masked
    assert "150 000" not in masked

    assert ctx.unmask(masked) == src


def test_scan_pii_risks_levels():
    assert scan_pii_risks("Общий вопрос про маркетинг и ГОСТ.").level == "green"
    assert scan_pii_risks("ООО «Ромашка», ИНН 7701234567, тел +7 999 111-22-33").level == "yellow"
    assert scan_pii_risks("КОНФИДЕНЦИАЛЬНО. Паспорт 45 10 № 123456, р/с 40702810100000012345").level == "red"


@pytest.mark.asyncio
async def test_local_mode_never_calls_cloud():
    local = _FakeLocalProvider()
    cloud = _FakeCloudProvider(api_key="real-key")
    router = SecurityRouter(ollama=local, routerai=cloud)

    res = await router.execute(
        mode=SecurityMode.LOCAL,
        system_prompt="Системный промпт",
        user_prompt="Проверь документ",
        context_text="Секретные данные",
    )
    assert local.called is True
    assert cloud.called is False
    assert res.effective_route == "local"


@pytest.mark.asyncio
async def test_auto_mode_forces_local_on_critical_data():
    local = _FakeLocalProvider()
    cloud = _FakeCloudProvider(api_key="real-key")
    router = SecurityRouter(ollama=local, routerai=cloud)

    res = await router.execute(
        mode=SecurityMode.AUTO,
        system_prompt="Системный промпт",
        user_prompt="Проверь реквизиты",
        context_text="ДСП. Паспорт 45 11 654321, р/с 40702810100000099999",
    )
    assert local.called is True
    assert cloud.called is False
    assert res.effective_route == "local"
    assert res.scan_result.level == "red"


@pytest.mark.asyncio
async def test_cloud_masked_masks_before_send_and_unmasks_response():
    local = _FakeLocalProvider()
    cloud = _FakeCloudProvider(api_key="real-key")
    router = SecurityRouter(ollama=local, routerai=cloud)

    res = await router.execute(
        mode=SecurityMode.CLOUD_MASKED,
        system_prompt="Аналитик",
        user_prompt="Проверь контрагента",
        context_text="ООО «Вектор», ИНН 7709876543, Иванов Иван Иванович, +7 916 555-44-33",
    )
    assert local.called is False
    assert cloud.called is True
    sent_payload = "\n".join(m["content"] for m in cloud.last_messages)
    assert "7709876543" not in sent_payload
    assert "Иванов Иван Иванович" not in sent_payload
    assert "555-44-33" not in sent_payload
    assert "ООО «Вектор»" not in sent_payload

    # На выходе значения восстановлены локально
    assert "ООО «Вектор»" in res.response.text
    assert "7709876543" in res.response.text
    assert "Иванов Иван Иванович" in res.response.text


def test_parse_csv_and_exports():
    csv_bytes = "Товар;Цена;Количество\nКонтроллер;15000;2\n".encode("utf-8")
    doc = parse_uploaded_file("price.csv", csv_bytes)
    assert "Контроллер" in doc.text
    assert "| Товар | Цена | Количество |" in doc.text

    docx_bytes = export_to_docx("# Заголовок\n- Пункт 1", title="Тест")
    assert len(docx_bytes) > 500

    xlsx_bytes = export_to_xlsx("| A | B |\n| --- | --- |\n| 1 | 2 |", title="Тест")
    assert len(xlsx_bytes) > 500


class _FailingCloudProvider(_FakeCloudProvider):
    async def chat(self, messages, model=None, temperature=0.2) -> LLMResponse:
        raise RuntimeError("Server error '502 Bad Gateway'")


@pytest.mark.asyncio
async def test_auto_mode_respects_force_local_reasons_after_rag():
    local = _FakeLocalProvider()
    cloud = _FakeCloudProvider(api_key="real-key")
    router = SecurityRouter(ollama=local, routerai=cloud)

    # Даже если в урезанном контексте нет красных токенов, force_local_reasons из полного файла принудительно ведёт в local
    res = await router.execute(
        mode=SecurityMode.AUTO,
        system_prompt="Системный промпт",
        user_prompt="Сделай протокол совещания",
        context_text="Обычный фрагмент без ПДн.",
        force_local_reasons=["паспортные данные"],
    )
    assert local.called is True
    assert cloud.called is False
    assert res.effective_route == "local"
    assert res.scan_result.level == "red"
    assert "паспортные данные" in res.scan_result.reasons


@pytest.mark.asyncio
async def test_cloud_error_falls_back_to_local_ollama():
    local = _FakeLocalProvider()
    cloud = _FailingCloudProvider(api_key="real-key")
    router = SecurityRouter(ollama=local, routerai=cloud)

    res = await router.execute(
        mode=SecurityMode.AUTO,
        system_prompt="Системный промпт",
        user_prompt="Подготовь письмо",
        context_text="Обычный текст без секретов.",
    )
    assert local.called is True
    assert res.effective_route == "local"
    assert res.response.provider == "ollama"
    assert "502 Bad Gateway" in res.route_reason


def test_parse_audio_uses_whisper_transcribe(monkeypatch):
    from types import SimpleNamespace
    import ingestion.file_parser as fp

    class _FakeWhisper:
        def transcribe(self, path, beam_size=5, vad_filter=True):
            segs = [
                SimpleNamespace(start=0.0, end=4.2, text=" Добрый день, начинаем совещание."),
                SimpleNamespace(start=4.2, end=9.5, text=" Обсуждаем план на квартал."),
            ]
            info = SimpleNamespace(language="ru", duration=30.0)
            return segs, info

    monkeypatch.setattr(fp, "_get_whisper_model", lambda force_cpu=False: _FakeWhisper())
    doc = parse_uploaded_file("Meeting 30 sec.MP3", b"fake-mp3-bytes")
    assert doc.extension == ".mp3"
    assert "Аудио (ru, 00:30)" == doc.summary_info
    assert "[00:00 - 00:04] Добрый день, начинаем совещание." in doc.text
    assert "[00:04 - 00:09] Обсуждаем план на квартал." in doc.text


def test_parse_audio_falls_back_to_cpu_on_cuda_transcribe_error(monkeypatch):
    from types import SimpleNamespace
    import ingestion.file_parser as fp

    class _FailingCudaWhisper:
        def transcribe(self, path, beam_size=5, vad_filter=True):
            def _broken_gen():
                raise RuntimeError("Library cublas64_12.dll is not found")
                yield  # pragma: no cover

            return _broken_gen(), SimpleNamespace(language="ru", duration=5.0)

    class _CpuWhisper:
        def transcribe(self, path, beam_size=5, vad_filter=True):
            return [SimpleNamespace(start=0.0, end=2.0, text="Тест на CPU.")], SimpleNamespace(
                language="ru", duration=2.0
            )

    monkeypatch.setattr(fp, "_WHISPER_DEVICE", "cuda")

    def _fake_get_model(force_cpu: bool = False):
        if force_cpu:
            fp._WHISPER_DEVICE = "cpu"
            return _CpuWhisper()
        return _FailingCudaWhisper()

    monkeypatch.setattr(fp, "_get_whisper_model", _fake_get_model)
    doc = parse_uploaded_file("call.mp3", b"fake-mp3-bytes")
    assert doc.summary_info == "Аудио (ru, 00:02)"
    assert "[00:00 - 00:02] Тест на CPU." in doc.text


def test_phoenix_sanitize_for_trace_respects_152fz():
    from core.observability import sanitize_for_trace

    red_text = sanitize_for_trace("ДСП. Паспорт 45 10 123456, Иванов Иван Иванович", scan_level="red")
    assert red_text.startswith("[REDACTED:")
    assert "123456" not in red_text
    assert "Иванов" not in red_text

    yellow_text = sanitize_for_trace(
        "ООО «Вектор», ИНН 7709876543, Иванов Иван Иванович, тел +7 916 555-44-33",
        scan_level="yellow",
    )
    assert "7709876543" not in yellow_text
    assert "Иванов Иван Иванович" not in yellow_text
    assert "555-44-33" not in yellow_text
    assert "[INN_1]" in yellow_text


def test_phoenix_init_observability_disabled(monkeypatch):
    from types import SimpleNamespace
    import core.observability as obs

    monkeypatch.setattr(obs, "_INITIALIZED", False)
    monkeypatch.setattr(
        obs,
        "settings",
        SimpleNamespace(
            phoenix_enabled=False,
            phoenix_collector_endpoint="https://aida-platform.ru:6006/v1/traces",
            phoenix_project_name="company-ai",
            phoenix_api_key="",
            phoenix_mask_pii=True,
        ),
    )
    assert obs.init_observability(force=True) is False
    status = obs.get_observability_status()
    assert status["enabled"] is False
    assert status["initialized"] is False
    assert status["endpoint"] == "https://aida-platform.ru:6006/v1/traces"


def test_phoenix_init_observability_registers_otel(monkeypatch):
    from types import SimpleNamespace
    import phoenix.otel
    import core.observability as obs

    captured = {}

    def _fake_register(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(obs, "_INITIALIZED", False)
    monkeypatch.setattr(phoenix.otel, "register", _fake_register)
    monkeypatch.setattr(
        obs,
        "settings",
        SimpleNamespace(
            phoenix_enabled=True,
            phoenix_collector_endpoint="https://aida-platform.ru:6006",
            phoenix_project_name="project-3",
            phoenix_api_key="secret-token",
            phoenix_mask_pii=True,
        ),
    )
    assert obs.init_observability(force=True) is True
    assert captured["endpoint"] == "https://aida-platform.ru:6006/v1/traces"
    assert captured["project_name"] == "project-3"
    assert captured["protocol"] == "http/protobuf"
    assert captured["batch"] is True
    assert captured["api_key"] == "secret-token"
