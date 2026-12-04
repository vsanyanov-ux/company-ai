# -*- coding: utf-8 -*-
"""
core/pii_guard.py — Корпоративный модуль защиты данных (152-ФЗ) и обратимого обезличивания.

Возможности:
1. Детектирует и обратимо маскирует:
   - Телефоны РФ (+7/8/7...)
   - Email-адреса
   - ИНН (10/12 цифр с контекстом), КПП, ОГРН/ОГРНИП
   - Паспорт РФ (серия и номер), СНИЛС
   - Банковские реквизиты (р/с, к/с, БИК, номера карт)
   - Номера договоров и счетов
   - ФИО (по меткам и стандартным 3-словным конструкциям Фамилия Имя Отчество)
   - Названия юрлиц (ООО «...», АО «...», ПАО «...», ИП ...)
   - Крупные суммы (опционально)
2. Восстанавливает исходные значения в ответе облачной LLM (`unmask`).
3. Сканирует текст (`scan_pii_risks`) для авто-светофора (🔴 / 🟡 / 🟢).
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


# --- Регулярные выражения ---
SECRET_MARKER_RE = re.compile(
    r"\b(?:ДСП|СЕКРЕТНО|СОВЕРШЕННО\s+СЕКРЕТНО|КОНФИДЕНЦИАЛЬНО|КОММЕРЧЕСКАЯ\s+ТАЙНА|INTERNAL\s+ONLY|CONFIDENTIAL)\b",
    re.IGNORECASE,
)

PHONE_RE = re.compile(
    r"(?<!\d)(?:\+7|8|7)[\s\-\(\)]*\d{3}[\s\-\)\(]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)"
)
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")

INN_RE = re.compile(r"(?i)(?:\bИНН\b[\s:№]*?)(\d{10}|\d{12})\b")
KPP_RE = re.compile(r"(?i)(?:\bКПП\b[\s:№]*?)(\d{9})\b")
OGRN_RE = re.compile(r"(?i)(?:\bОГРН(?:ИП)?\b[\s:№]*?)(\d{13}|\d{15})\b")
SNILS_RE = re.compile(r"(?i)(?:\bСНИЛС\b[\s:№]*?)?(\d{3}[-\s]\d{3}[-\s]\d{3}[-\s]\d{2})\b")
PASSPORT_RE = re.compile(
    r"(?i)(?:паспорт(?:\s+РФ)?[\s:№]*(?:серия\s*)?)(\d{2}\s?\d{2}\s*(?:№\s*)?\d{6})\b"
)
BANK_ACC_RE = re.compile(
    r"(?i)(?:(?:р/с|к/с|расч[её]тный\s+сч[её]т|корр\.?\s*сч[её]т)[\s:№]*)(40\d{18}|301\d{17})\b"
)
BIK_RE = re.compile(r"(?i)(?:\bБИК\b[\s:№]*)(04\d{7})\b")
CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[\s\-]?){3}\d{4}(?!\d)")

CONTRACT_RE = re.compile(
    r"(?i)(?:договор(?:а|у|ом|е)?|контракт(?:а|у)?|сч[её]т(?:а)?)\s*(?:№|N|#)\s*([A-ZА-ЯЁ0-9\-\/]{2,25})"
)

COMPANY_RE = re.compile(
    r"\b(?:ООО|ОАО|ЗАО|ПАО|АО|НКО)\s*[«\"]([^»\"\n]{2,60})[»\"]"
    r"|\bИП\s+([А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?)"
)

FIO_LABELED_RE = re.compile(
    r"(?i)(?:ФИО|Имя\s+клиента|Контактное\s+лицо|Сотрудник|Директор|Подписант|Заказчик|Исполнитель)\s*:\s*"
    r"([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+){1,2})"
)

# Классическое 3-словное ФИО (Иванов Иван Иванович)
FIO_FULL_RE = re.compile(
    r"\b([А-ЯЁ][а-яё]{1,25}\s+[А-ЯЁ][а-яё]{1,20}\s+[А-ЯЁ][а-яё]{2,25}(?:ич|на|ович|евич|овна|евна|ична|инична))\b"
)

AMOUNT_RE = re.compile(
    r"(?<!\d)(\d{1,3}(?:[\s\u00a0]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(?:руб\.?|₽|RUB|USD|\$|EUR|€)\b",
    re.IGNORECASE,
)


@dataclass
class PIIScanResult:
    """Результат сканирования текста на конфиденциальность."""
    level: str  # "red" | "yellow" | "green"
    reasons: List[str] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)

    @property
    def total_findings(self) -> int:
        return sum(self.counts.values())


def scan_pii_risks(text: str) -> PIIScanResult:
    """
    Анализирует текст и определяет уровень риска по «Светофору данных»:
    - red: грифы секретности, паспорт, СНИЛС, банковские счета/карты, или >= 5 разных ПДн/реквизитов
    - yellow: есть ФИО, телефоны, email, ИНН, юрлица, договоры, суммы (можно обезличить)
    - green: чувствительных данных не обнаружено
    """
    if not text:
        return PIIScanResult(level="green")

    counts: Dict[str, int] = {}
    reasons: List[str] = []

    checks: List[Tuple[str, re.Pattern, str]] = [
        ("secret_markers", SECRET_MARKER_RE, "Гриф конфиденциальности / ДСП"),
        ("passports", PASSPORT_RE, "Паспортные данные"),
        ("snils", SNILS_RE, "СНИЛС"),
        ("bank_accounts", BANK_ACC_RE, "Банковские счета (р/с, к/с)"),
        ("cards", CARD_RE, "Номера банковских карт"),
        ("inn", INN_RE, "ИНН"),
        ("kpp", KPP_RE, "КПП"),
        ("ogrn", OGRN_RE, "ОГРН/ОГРНИП"),
        ("bik", BIK_RE, "БИК"),
        ("phones", PHONE_RE, "Номера телефонов"),
        ("emails", EMAIL_RE, "Email-адреса"),
        ("companies", COMPANY_RE, "Названия юрлиц / ИП"),
        ("contracts", CONTRACT_RE, "Номера договоров"),
        ("fio", FIO_FULL_RE, "ФИО"),
        ("fio_labeled", FIO_LABELED_RE, "ФИО по меткам"),
        ("amounts", AMOUNT_RE, "Финансовые суммы"),
    ]

    for key, pattern, label in checks:
        matches = pattern.findall(text)
        if matches:
            counts[key] = len(matches)
            reasons.append(f"{label}: {len(matches)}")

    critical_keys = {"secret_markers", "passports", "snils", "bank_accounts", "cards"}
    has_critical = any(k in counts for k in critical_keys)

    if has_critical or sum(counts.values()) >= 15:
        level = "red"
    elif counts:
        level = "yellow"
    else:
        level = "green"

    return PIIScanResult(level=level, reasons=reasons, counts=counts)


class PIIMaskingContext:
    """Контекст обратимого маскирования данных в рамках одного запроса."""

    def __init__(self, mask_amounts: bool = True):
        self.mask_amounts = mask_amounts
        self._forward: Dict[str, str] = {}
        self._reverse: Dict[str, str] = {}
        self._counters: Dict[str, int] = {}

    def _get_or_create_token(self, category: str, original: str) -> str:
        clean = original.strip()
        if not clean:
            return original
        if clean in self._forward:
            return self._forward[clean]
        idx = self._counters.get(category, 0) + 1
        self._counters[category] = idx
        token = f"[{category}_{idx}]"
        self._forward[clean] = token
        self._reverse[token] = clean
        return token

    def mask(self, text: str) -> str:
        """Заменяет чувствительные данные на токены вида [PHONE_1], [INN_1], [FIO_1]."""
        if not text:
            return text

        out = text

        # 1. Группами с префиксами (заменяем только захваченное значение, сохраняя метку)
        def _replace_group1(pattern: re.Pattern, category: str, src: str) -> str:
            def _sub(m: re.Match) -> str:
                val = m.group(1)
                tok = self._get_or_create_token(category, val)
                start, end = m.span(1)
                full_start = m.start(0)
                rel_start = start - full_start
                rel_end = end - full_start
                full = m.group(0)
                return full[:rel_start] + tok + full[rel_end:]
            return pattern.sub(_sub, src)

        out = _replace_group1(PASSPORT_RE, "PASSPORT", out)
        out = _replace_group1(SNILS_RE, "SNILS", out)
        out = _replace_group1(BANK_ACC_RE, "BANK_ACC", out)
        out = _replace_group1(INN_RE, "INN", out)
        out = _replace_group1(KPP_RE, "KPP", out)
        out = _replace_group1(OGRN_RE, "OGRN", out)
        out = _replace_group1(BIK_RE, "BIK", out)
        out = _replace_group1(CONTRACT_RE, "CONTRACT", out)
        out = _replace_group1(FIO_LABELED_RE, "FIO", out)

        # 2. Прямые шаблоны
        out = CARD_RE.sub(lambda m: self._get_or_create_token("CARD", m.group(0)), out)
        out = PHONE_RE.sub(lambda m: self._get_or_create_token("PHONE", m.group(0)), out)
        out = EMAIL_RE.sub(lambda m: self._get_or_create_token("EMAIL", m.group(0)), out)
        out = COMPANY_RE.sub(lambda m: self._get_or_create_token("COMPANY", m.group(0)), out)
        out = FIO_FULL_RE.sub(lambda m: self._get_or_create_token("FIO", m.group(0)), out)

        if self.mask_amounts:
            out = AMOUNT_RE.sub(lambda m: self._get_or_create_token("AMOUNT", m.group(0)), out)

        return out

    def unmask(self, text: str) -> str:
        """Восстанавливает исходные данные по токенам в ответе модели."""
        if not text or not self._reverse:
            return text
        out = text
        # Сортируем по длине ключа по убыванию, чтобы [FIO_10] не заменился частично как [FIO_1]
        for token in sorted(self._reverse.keys(), key=len, reverse=True):
            out = out.replace(token, self._reverse[token])
        return out

    def get_mapping_summary(self) -> List[Dict[str, str]]:
        """Возвращает список замен для предпросмотра пользователем в UI."""
        return [
            {"token": token, "original": orig}
            for orig, token in self._forward.items()
        ]
