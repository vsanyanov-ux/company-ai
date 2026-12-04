# -*- coding: utf-8 -*-
"""Загрузка YAML-скилов из папки skills/."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import yaml

from core.config import settings


@dataclass
class SkillDefinition:
    id: str
    name: str
    description: str
    security_level: str  # "red" | "yellow" | "green" | "auto"
    recommended_mode: str  # "local" | "cloud_masked" | "auto"
    system_prompt: str
    default_user_prompt: str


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
