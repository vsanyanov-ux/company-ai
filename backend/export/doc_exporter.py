# -*- coding: utf-8 -*-
"""
export/doc_exporter.py — Экспорт ответов Company AI в DOCX, XLSX и Markdown.
"""

import io
import re
from typing import List


def export_to_markdown(content: str, title: str = "Company AI — Результат") -> bytes:
    text = f"# {title}\n\n{content}\n"
    return text.encode("utf-8")


def export_to_docx(content: str, title: str = "Company AI — Отчёт") -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    doc.add_heading(title, level=1)

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            doc.add_heading(stripped[4:], level=3)
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("# "):
            doc.add_heading(stripped[2:], level=1)
        elif stripped.startswith("- ") or stripped.startswith("* "):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        else:
            doc.add_paragraph(stripped)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_to_xlsx(content: str, title: str = "Результат") -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title[:31]

    # Ищем Markdown-таблицы; если их нет — записываем построчно
    table_rows: List[List[str]] = []
    for line in content.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            table_rows.append(cells)

    if table_rows:
        for row in table_rows:
            ws.append(row)
    else:
        ws.append(["Текст ответа"])
        for line in content.splitlines():
            if line.strip():
                ws.append([line.strip()])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
