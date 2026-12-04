# -*- coding: utf-8 -*-
"""Тесты создания, редактирования, удаления и ИИ-генерации скилов."""

from dataclasses import replace
from pathlib import Path
import sys
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.pii_guard import PIIScanResult
from core.security_router import RoutedExecutionResult
import core.skills_loader as skills_loader
from core.skills_loader import (
    SkillDefinition,
    delete_skill,
    get_skill_by_id,
    load_skills,
    save_skill,
    slugify_skill_id,
    validate_skill_id,
)
import main as backend_main
from providers.base import LLMResponse


def test_slugify_and_validate_skill_id():
    assert slugify_skill_id("Проверка счёта 2026!") == "proverka_schyota_2026"
    assert validate_skill_id("check_invoice_1") == "check_invoice_1"
    with pytest.raises(ValueError):
        validate_skill_id("../evil")
    with pytest.raises(ValueError):
        validate_skill_id("bad id with spaces")


def test_save_edit_delete_skill_in_temp_dir(tmp_path: Path):
    skill = SkillDefinition(
        id="invoice_check",
        name="Проверка счёта",
        description="Поиск ошибок в счетах",
        security_level="yellow",
        recommended_mode="auto",
        system_prompt="Проверяй реквизиты и НДС.",
        default_user_prompt="Проверь счёт",
    )
    saved = save_skill(skill, skills_dir=tmp_path, overwrite=False)
    assert saved.id == "invoice_check"
    assert len(load_skills(tmp_path)) == 1

    # Duplicate create should fail
    with pytest.raises(FileExistsError):
        save_skill(skill, skills_dir=tmp_path, overwrite=False)

    # Update existing
    updated_input = SkillDefinition(
        id="invoice_check",
        name="Проверка счёта v2",
        description="Обновлённое описание",
        security_level="red",
        recommended_mode="local",
        system_prompt="Новая инструкция.",
        default_user_prompt="Проверь счёт заново",
    )
    updated = save_skill(updated_input, skills_dir=tmp_path, overwrite=True)
    assert updated.name == "Проверка счёта v2"
    loaded = get_skill_by_id("invoice_check", skills_dir=tmp_path)
    assert loaded is not None
    assert loaded.security_level == "red"
    assert loaded.recommended_mode == "local"

    # Delete
    assert delete_skill("invoice_check", skills_dir=tmp_path) is True
    assert load_skills(tmp_path) == []


def test_skills_api_crud_and_draft(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(skills_loader, "settings", replace(skills_loader.settings, skills_dir=tmp_path))
    client = TestClient(backend_main.app)

    # Create
    resp = client.post(
        "/api/skills",
        json={
            "name": "Аудит КП",
            "description": "Сравнение коммерческих предложений",
            "security_level": "yellow",
            "recommended_mode": "auto",
            "system_prompt": "Сравни цены и сроки.",
            "default_user_prompt": "Сравни КП",
        },
    )
    assert resp.status_code == 200, resp.text
    created = resp.json()["skill"]
    skill_id = created["id"]
    assert skill_id == "audit_kp"

    # Update
    upd = client.put(
        f"/api/skills/{skill_id}",
        json={
            "name": "Аудит КП (обновлённый)",
            "description": "Сравнение КП и условий оплаты",
            "security_level": "red",
            "recommended_mode": "local",
            "system_prompt": "Сравни цены, сроки и штрафы.",
            "default_user_prompt": "Разбери КП",
        },
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["skill"]["name"] == "Аудит КП (обновлённый)"

    # Draft from chat (mocked router)
    fake_result = RoutedExecutionResult(
        response=LLMResponse(
            text='```json\n{"id": "nda_review", "name": "Проверка NDA", "description": "Анализ соглашения о неразглашении", "security_level": "red", "recommended_mode": "local", "default_user_prompt": "Проверь NDA", "system_prompt": "Ищи односторонние штрафы."}\n```',
            provider="ollama",
            model="qwen3.5:9b",
        ),
        requested_mode="auto",
        effective_route="local",
        scan_result=PIIScanResult(level="green"),
    )
    with patch.object(backend_main._ROUTER, "execute", new=AsyncMock(return_value=fake_result)):
        draft_resp = client.post(
            "/api/skills/draft",
            json={"prompt": "Сделай скил для проверки NDA", "history": [], "mode": "auto"},
        )
    assert draft_resp.status_code == 200, draft_resp.text
    draft = draft_resp.json()["draft"]
    assert draft["id"] == "nda_review"
    assert draft["name"] == "Проверка NDA"
    assert draft["security_level"] == "red"

    # Delete
    del_resp = client.delete(f"/api/skills/{skill_id}")
    assert del_resp.status_code == 200
    assert client.get("/api/skills").json()["skills"] == []
