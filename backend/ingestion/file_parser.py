# -*- coding: utf-8 -*-
"""
ingestion/file_parser.py — Универсальный парсер документов, таблиц и аудио.
Поддерживает: PDF, DOCX, XLSX/XLSM, CSV, TXT, MD, JSON, YAML, MP3/WAV/OGG/M4A/FLAC/WEBM.
"""

import csv
import io
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List

from core.config import settings

AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".webm"}
_WHISPER_MODEL = None
_WHISPER_DEVICE = None


@dataclass
class ParsedDocument:
    filename: str
    extension: str
    text: str
    char_count: int
    summary_info: str


def _format_table_as_markdown(rows: List[List[str]], max_rows: int = 250) -> tuple[str, int]:
    total_rows = len(rows)
    if not rows:
        return "_(пустая таблица)_", 0

    sliced = rows[:max_rows]
    col_count = max(len(r) for r in sliced)
    normalized = [
        [str(cell if cell is not None else "").replace("\n", " ").strip() for cell in (r + [""] * (col_count - len(r)))]
        for r in sliced
    ]

    header = normalized[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(row) + " |")

    if total_rows > max_rows:
        lines.append(f"\n_...показано {max_rows} из {total_rows} строк._")

    return "\n".join(lines), total_rows


def _parse_pdf(data: bytes) -> tuple[str, str]:
    import pdfplumber

    pages_text: List[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        total_pages = len(pdf.pages)
        for idx, page in enumerate(pdf.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages_text.append(f"--- Страница {idx} ---\n{txt.strip()}")
    return "\n\n".join(pages_text), f"PDF, страниц: {total_pages}"


def _parse_docx(data: bytes) -> tuple[str, str]:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts: List[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text.strip())

    for t_idx, table in enumerate(doc.tables, start=1):
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        md, _ = _format_table_as_markdown(rows, max_rows=200)
        parts.append(f"\n### Таблица {t_idx}\n{md}")

    return "\n\n".join(parts), f"DOCX, абзацев: {len(doc.paragraphs)}, таблиц: {len(doc.tables)}"


def _parse_xlsx(data: bytes) -> tuple[str, str]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    parts: List[str] = []
    sheet_names = wb.sheetnames

    for name in sheet_names:
        ws = wb[name]
        rows: List[List[str]] = []
        for row in ws.iter_rows(values_only=True):
            if any(c is not None and str(c).strip() != "" for c in row):
                rows.append(["" if c is None else str(c) for c in row])
        md, total_rows = _format_table_as_markdown(rows, max_rows=300)
        parts.append(f"### Лист: {name} (строк: {total_rows})\n{md}")

    wb.close()
    return "\n\n".join(parts), f"Excel, листов: {len(sheet_names)} ({', '.join(sheet_names)})"


def _parse_csv(data: bytes) -> tuple[str, str]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("utf-8", errors="replace")

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if ";" in sample else ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [r for r in reader if any(c.strip() for c in r)]
    md, total_rows = _format_table_as_markdown(rows, max_rows=300)
    return md, f"CSV, строк: {total_rows}, разделитель: '{delimiter}'"


def _parse_text(data: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            decoded = data.decode(enc)
            return decoded, f"Текст ({enc})"
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "Текст (lossy utf-8)"


def _get_whisper_model(force_cpu: bool = False):
    global _WHISPER_MODEL, _WHISPER_DEVICE
    if _WHISPER_MODEL is not None and not (force_cpu and _WHISPER_DEVICE != "cpu"):
        return _WHISPER_MODEL

    from faster_whisper import WhisperModel

    if not force_cpu:
        try:
            _WHISPER_MODEL = WhisperModel(settings.whisper_model, device="cuda", compute_type="float16")
            _WHISPER_DEVICE = "cuda"
            return _WHISPER_MODEL
        except Exception:
            pass

    _WHISPER_MODEL = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
    _WHISPER_DEVICE = "cpu"
    return _WHISPER_MODEL


def _format_ts(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    if hrs:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _transcribe_audio_file(tmp_path: str):
    model = _get_whisper_model()
    try:
        segments, info = model.transcribe(tmp_path, beam_size=5, vad_filter=True)
        return list(segments), info
    except Exception:
        if _WHISPER_DEVICE == "cpu":
            raise
        # Fallback на CPU, если CUDA/cuDNN упали на этапе транскрибации или нехватки VRAM
        model = _get_whisper_model(force_cpu=True)
        segments, info = model.transcribe(tmp_path, beam_size=5, vad_filter=True)
        return list(segments), info


def _parse_audio(data: bytes, ext: str) -> tuple[str, str]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        segments, info = _transcribe_audio_file(tmp_path)
        lines: List[str] = []
        for seg in segments:
            text = seg.text.strip()
            if text:
                lines.append(f"[{_format_ts(seg.start)} - {_format_ts(seg.end)}] {text}")

        transcript = "\n".join(lines) if lines else "_(речь в аудиозаписи не распознана)_"
        lang = getattr(info, "language", "unknown") or "unknown"
        duration = _format_ts(getattr(info, "duration", 0.0) or 0.0)
        return transcript, f"Аудио ({lang}, {duration})"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def parse_uploaded_file(filename: str, data: bytes) -> ParsedDocument:
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        text, info = _parse_pdf(data)
    elif ext == ".docx":
        text, info = _parse_docx(data)
    elif ext in (".xlsx", ".xlsm"):
        text, info = _parse_xlsx(data)
    elif ext == ".csv":
        text, info = _parse_csv(data)
    elif ext in AUDIO_EXTENSIONS:
        text, info = _parse_audio(data, ext)
    else:
        text, info = _parse_text(data)

    return ParsedDocument(
        filename=filename,
        extension=ext,
        text=text.strip(),
        char_count=len(text.strip()),
        summary_info=info,
    )
