# -*- coding: utf-8 -*-
"""Загрузка, создание, редактирование и удаление YAML-скилов из папки skills/."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import List, Optional
import yaml

from core.config import settings

_VALID_SECURITY_LEVELS = {"red", "yellow", "green", "auto"}
_VALID_RECOMMENDED_MODES = {"local", "cloud_masked", "auto"}
_SKILL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")

_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


@dataclass
class SkillDefinition:
    id: str
    name: str
    description: str
    security_level: str  # "red" | "yellow" | "green" | "auto"
    recommended_mode: str  # "local" | "cloud_masked" | "auto"
    system_prompt: str
    default_user_prompt: str


def slugify_skill_id(text: str, fallback: str = "custom_skill") -> str:
    """Преобразует произвольное название или ID в безопасный slug."""
    raw = (text or "").strip().lower()
    translit = "".join(_CYR_TO_LAT.get(ch, ch) for ch in raw)
    slug = re.sub(r"[^a-z0-9_-]+", "_", translit)
    slug = re.sub(r"_+", "_", slug).strip("_-")
    if not slug or not slug[0].isalnum():
        slug = fallback
    return slug[:63]


def validate_skill_id(skill_id: str) -> str:
    """Проверяет идентификатор скила на допустимые символы и отсутствие path traversal."""
    cleaned = (skill_id or "").strip()
    if not _SKILL_ID_RE.match(cleaned):
        raise ValueError(
            "Некорректный ID скила: допустимы только латинские буквы (a-z), цифры, '_' и '-' (от 1 до 63 символов)."
        )
    return cleaned


def _find_skill_path(skill_id: str, target: Path) -> Optional[Path]:
    if not target.exists():
        return None
    for path in sorted(target.glob("*.yaml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if data.get("id", path.stem) == skill_id:
            return path
    return None


def load_skills(skills_dir: Optional[Path] = None) -> List[SkillDefinition]:
    target = skills_dir or settings.skills_dir
    if not target.exists():
        return []

    items: List[SkillDefinition] = []
    for path in sorted(target.glob("*.yaml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        items.append(
            SkillDefinition(
                id=data.get("id", path.stem),
                name=data.get("name", path.stem),
                description=data.get("description", ""),
                security_level=data.get("security_level", "auto"),
                recommended_mode=data.get("recommended_mode", "auto"),
                system_prompt=data.get("system_prompt", "").strip(),
                default_user_prompt=data.get("default_user_prompt", "").strip(),
            )
        )
    return items


def get_skill_by_id(skill_id: str, skills_dir: Optional[Path] = None) -> Optional[SkillDefinition]:
    for s in load_skills(skills_dir):
        if s.id == skill_id:
            return s
    return None


def save_skill(
    skill: SkillDefinition,
    skills_dir: Optional[Path] = None,
    overwrite: bool = False,
) -> SkillDefinition:
    """Сохраняет новый или обновляет существующий YAML-скил."""
    target = skills_dir or settings.skills_dir
    target.mkdir(parents=True, exist_ok=True)

    skill_id = validate_skill_id(skill.id)
    name = (skill.name or "").strip()
    if not name:
        raise ValueError("Название скила не может быть пустым.")

    system_prompt = (skill.system_prompt or "").strip()
    if not system_prompt:
        raise ValueError("Системный промпт скила не может быть пустым.")

    security_level = (skill.security_level or "auto").strip().lower()
    if security_level not in _VALID_SECURITY_LEVELS:
        raise ValueError(f"Недопустимый security_level: {security_level}")

    recommended_mode = (skill.recommended_mode or "auto").strip().lower()
    if recommended_mode not in _VALID_RECOMMENDED_MODES:
        raise ValueError(f"Недопустимый recommended_mode: {recommended_mode}")

    existing_path = _find_skill_path(skill_id, target)
    if overwrite:
        if existing_path is None:
            raise FileNotFoundError(f"Скил «{skill_id}» не найден.")
        file_path = existing_path
    else:
        default_path = target / f"{skill_id}.yaml"
        if existing_path is not None or default_path.exists():
            raise FileExistsError(f"Скил с ID «{skill_id}» уже существует.")
        file_path = default_path

    normalized = SkillDefinition(
        id=skill_id,
        name=name,
        description=(skill.description or "").strip(),
        security_level=security_level,
        recommended_mode=recommended_mode,
        system_prompt=system_prompt,
        default_user_prompt=(skill.default_user_prompt or "").strip(),
    )

    payload = {
        "id": normalized.id,
        "name": normalized.name,
        "description": normalized.description,
        "security_level": normalized.security_level,
        "recommended_mode": normalized.recommended_mode,
        "default_user_prompt": normalized.default_user_prompt,
        "system_prompt": normalized.system_prompt,
    }
    with open(file_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(payload, f, allow_unicode=True, sort_keys=False)

    return normalized


def delete_skill(skill_id: str, skills_dir: Optional[Path] = None) -> bool:
    """Удаляет YAML-файл скила по его ID."""
    target = skills_dir or settings.skills_dir
    cleaned_id = validate_skill_id(skill_id)
    existing_path = _find_skill_path(cleaned_id, target)
    if existing_path is None or not existing_path.exists():
        raise FileNotFoundError(f"Скил «{cleaned_id}» не найден.")
    existing_path.unlink()
    return True
