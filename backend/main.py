# -*- coding: utf-8 -*-
"""
backend/main.py — FastAPI-сервер Company AI («Одно окно»).
"""

import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Dict, List, Optional
from urllib.parse import quote

logger = logging.getLogger("company_ai")

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from openinference.semconv.trace import OpenInferenceSpanKindValues, SpanAttributes
from pydantic import BaseModel, Field

from core.config import settings
from core.doctor import run_diagnostics
from core.observability import (
    get_tracer,
    init_observability,
    mark_span_error,
    sanitize_for_trace,
    shutdown_observability,
)
from core.pii_guard import PIIMaskingContext, scan_pii_risks
from core.security_router import SecurityMode, SecurityRouter
from core.skills_loader import (
    SkillDefinition,
    delete_skill,
    get_skill_by_id,
    load_skills,
    save_skill,
    slugify_skill_id,
)
from export.doc_exporter import export_to_docx, export_to_markdown, export_to_xlsx
from ingestion.file_parser import ParsedDocument, parse_uploaded_file
from ingestion.rag_engine import retrieve_relevant_chunks


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_observability()
    try:
        yield
    finally:
        shutdown_observability()


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Временное хранилище распарсенных файлов в памяти текущей сессии
_FILE_STORE: Dict[str, ParsedDocument] = {}
_ROUTER = SecurityRouter()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    mode: SecurityMode = SecurityMode.AUTO
    skill_id: Optional[str] = None
    file_ids: List[str] = Field(default_factory=list)
    history: List[ChatMessage] = Field(default_factory=list)
    mask_amounts: bool = True
    model_override: Optional[str] = None


class PreviewMaskRequest(BaseModel):
    prompt: str = ""
    file_ids: List[str] = Field(default_factory=list)
    mask_amounts: bool = True


class ExportRequest(BaseModel):
    content: str
    format: str = "docx"  # docx | md | xlsx
    title: str = "Company AI — Результат"


class SkillPayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    security_level: str = "auto"
    recommended_mode: str = "auto"
    system_prompt: str = Field(..., min_length=1)
    default_user_prompt: str = ""


class SkillDraftRequest(BaseModel):
    prompt: str = ""
    history: List[ChatMessage] = Field(default_factory=list)
    mode: SecurityMode = SecurityMode.AUTO
    mask_amounts: bool = True


def _collect_files_text(file_ids: List[str]) -> str:
    parts: List[str] = []
    for fid in file_ids:
        doc = _FILE_STORE.get(fid)
        if not doc:
            continue
        parts.append(f"### Файл: {doc.filename} ({doc.summary_info})\n{doc.text}")
    return "\n\n".join(parts)


@app.get("/api/health")
async def health():
    diag = await run_diagnostics()
    return {
        "app": settings.app_name,
        "version": settings.version,
        "diagnostics": diag,
    }


@app.get("/api/skills")
async def get_skills():
    skills = load_skills()
    return {"skills": [asdict(s) for s in skills]}


def _ensure_unique_skill_id(base_slug: str) -> str:
    existing_ids = {s.id for s in load_skills()}
    if base_slug not in existing_ids:
        return base_slug
    idx = 2
    while f"{base_slug}_{idx}" in existing_ids:
        idx += 1
    return f"{base_slug}_{idx}"


def _extract_json_object(raw_text: str) -> Optional[dict]:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


@app.post("/api/skills")
async def create_skill(req: SkillPayload):
    skill_id = req.id.strip() if req.id and req.id.strip() else _ensure_unique_skill_id(slugify_skill_id(req.name))
    skill = SkillDefinition(
        id=skill_id,
        name=req.name,
        description=req.description,
        security_level=req.security_level,
        recommended_mode=req.recommended_mode,
        system_prompt=req.system_prompt,
        default_user_prompt=req.default_user_prompt,
    )
    try:
        saved = save_skill(skill, overwrite=False)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"skill": asdict(saved)}


@app.put("/api/skills/{skill_id}")
async def update_skill(skill_id: str, req: SkillPayload):
    skill = SkillDefinition(
        id=skill_id,
        name=req.name,
        description=req.description,
        security_level=req.security_level,
        recommended_mode=req.recommended_mode,
        system_prompt=req.system_prompt,
        default_user_prompt=req.default_user_prompt,
    )
    try:
        updated = save_skill(skill, overwrite=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"skill": asdict(updated)}


@app.delete("/api/skills/{skill_id}")
async def remove_skill(skill_id: str):
    try:
        delete_skill(skill_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"deleted": skill_id}


_SKILL_ARCHITECT_PROMPT = (
    "Ты — архитектор корпоративных ИИ-скилов в Company AI. "
    "На основе описания пользователя и/или истории диалога спроектируй универсальный переиспользуемый скил. "
    "Верни ТОЛЬКО валидный JSON-объект без пояснений и markdown-обёртки со следующими полями:\n"
    "- \"id\": короткий латинский идентификатор в snake_case (например, \"check_invoice\")\n"
    "- \"name\": краткое понятное название на русском (до 50 символов)\n"
    "- \"description\": 1 предложение, что делает скил\n"
    "- \"security_level\": \"red\" (если бывают ПДн/договоры/финансы), \"yellow\" (умеренный риск), \"green\" или \"auto\"\n"
    "- \"recommended_mode\": \"auto\", \"local\" или \"cloud_masked\"\n"
    "- \"default_user_prompt\": готовый шаблон запроса пользователя при выборе скила\n"
    "- \"system_prompt\": подробная, структурированная системная инструкция для ИИ на русском языке (роль, правила, формат вывода)."
)


@app.post("/api/skills/draft")
async def draft_skill_from_chat(req: SkillDraftRequest):
    user_instruction = req.prompt.strip()
    if not user_instruction and not req.history:
        raise HTTPException(status_code=400, detail="Опишите желаемый скил или приведите историю чата.")

    if not user_instruction:
        user_instruction = (
            "Проанализируй историю нашего диалога выше и оформи из этой задачи "
            "универсальный переиспользуемый корпоративный скил."
        )

    try:
        result = await _ROUTER.execute(
            mode=req.mode,
            system_prompt=_SKILL_ARCHITECT_PROMPT,
            user_prompt=user_instruction,
            context_text="",
            history=[m.model_dump() for m in req.history],
            mask_amounts=req.mask_amounts,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    parsed = _extract_json_object(result.response.text)
    if parsed:
        name = str(parsed.get("name") or "Новый скил").strip()
        raw_id = str(parsed.get("id") or "").strip()
        skill_id = _ensure_unique_skill_id(slugify_skill_id(raw_id or name))
        sec = str(parsed.get("security_level") or "auto").strip().lower()
        if sec not in {"red", "yellow", "green", "auto"}:
            sec = "auto"
        rec = str(parsed.get("recommended_mode") or "auto").strip().lower()
        if rec not in {"local", "cloud_masked", "auto"}:
            rec = "auto"
        draft = {
            "id": skill_id,
            "name": name,
            "description": str(parsed.get("description") or "").strip(),
            "security_level": sec,
            "recommended_mode": rec,
            "default_user_prompt": str(parsed.get("default_user_prompt") or "").strip(),
            "system_prompt": str(parsed.get("system_prompt") or result.response.text).strip(),
        }
    else:
        fallback_name = (req.prompt.strip()[:45] or "Новый скил из чата").strip()
        draft = {
            "id": _ensure_unique_skill_id(slugify_skill_id(fallback_name)),
            "name": fallback_name,
            "description": "Скил, созданный на основе диалога в чате.",
            "security_level": "auto",
            "recommended_mode": "auto",
            "default_user_prompt": req.prompt.strip(),
            "system_prompt": result.response.text.strip(),
        }

    return {
        "draft": draft,
        "effective_route": result.effective_route,
        "model": result.response.model,
    }


@app.post("/api/files/parse")
async def parse_files(files: List[UploadFile] = File(...)):
    results = []
    for f in files:
        filename = f.filename or "document.txt"
        raw = await f.read()
        try:
            doc = await run_in_threadpool(parse_uploaded_file, filename, raw)
        except Exception as exc:
            logger.exception("Ошибка при разборе файла %s", filename)
            raise HTTPException(
                status_code=500,
                detail=f"Не удалось обработать файл «{filename}»: {exc}",
            )
        fid = str(uuid.uuid4())
        _FILE_STORE[fid] = doc
        scan = scan_pii_risks(doc.text)
        results.append({
            "file_id": fid,
            "filename": doc.filename,
            "extension": doc.extension,
            "char_count": doc.char_count,
            "summary_info": doc.summary_info,
            "preview": doc.text[:400],
            "security_scan": {
                "level": scan.level,
                "reasons": scan.reasons,
                "total_findings": scan.total_findings,
            },
        })
    return {"files": results}


@app.delete("/api/files/{file_id}")
async def delete_file(file_id: str):
    _FILE_STORE.pop(file_id, None)
    return {"deleted": file_id}


@app.post("/api/preview-mask")
async def preview_mask(req: PreviewMaskRequest):
    files_text = _collect_files_text(req.file_ids)
    combined = "\n\n".join(filter(None, [files_text, req.prompt]))
    scan = scan_pii_risks(combined)
    ctx = PIIMaskingContext(mask_amounts=req.mask_amounts)
    masked_text = ctx.mask(combined)
    return {
        "scan": {
            "level": scan.level,
            "reasons": scan.reasons,
            "total_findings": scan.total_findings,
        },
        "masked_text": masked_text[:8000],
        "replacements": ctx.get_mapping_summary(),
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    tracer = get_tracer("company_ai.chat")
    with tracer.start_as_current_span("company_ai.chat") as root_span:
        root_span.set_attribute(
            SpanAttributes.OPENINFERENCE_SPAN_KIND,
            OpenInferenceSpanKindValues.CHAIN.value,
        )
        root_span.set_attribute("company_ai.mode", req.mode.value)
        root_span.set_attribute("company_ai.skill_id", req.skill_id or "default")
        root_span.set_attribute("company_ai.file_count", len(req.file_ids))

        skill = get_skill_by_id(req.skill_id) if req.skill_id else None
        system_prompt = (
            skill.system_prompt
            if skill
            else (
                "Ты — универсальный корпоративный ИИ-ассистент Company AI. "
                "Отвечай точно, структурированно и на русском языке, опираясь на переданные документы."
            )
        )

        files_text = _collect_files_text(req.file_ids)
        full_files_scan = scan_pii_risks(files_text) if files_text else None
        force_local_reasons = (
            full_files_scan.reasons
            if full_files_scan and full_files_scan.level == "red"
            else None
        )

        prompt_scan = scan_pii_risks(req.prompt)
        input_scan_level = (
            "red"
            if (full_files_scan and full_files_scan.level == "red") or prompt_scan.level == "red"
            else prompt_scan.level
        )
        root_span.set_attribute(
            SpanAttributes.INPUT_VALUE,
            sanitize_for_trace(req.prompt, scan_level=input_scan_level, mask_amounts=req.mask_amounts),
        )

        rag_used = False
        rag_info = ""

        if files_text and len(files_text) > settings.max_direct_context_chars:
            with tracer.start_as_current_span("company_ai.rag_retrieve") as rag_span:
                rag_span.set_attribute(
                    SpanAttributes.OPENINFERENCE_SPAN_KIND,
                    OpenInferenceSpanKindValues.RETRIEVER.value,
                )
                rag_span.set_attribute(
                    SpanAttributes.INPUT_VALUE,
                    sanitize_for_trace(req.prompt, scan_level=input_scan_level, mask_amounts=req.mask_amounts),
                )
                files_text, total_chunks, used_chunks = await retrieve_relevant_chunks(
                    query=req.prompt,
                    full_text=files_text,
                    top_k=10,
                    use_embeddings=True,
                )
                rag_used = True
                rag_info = f"Использован гибридный RAG: отобрано {used_chunks} из {total_chunks} фрагментов."
                rag_span.set_attribute("company_ai.rag_total_chunks", total_chunks)
                rag_span.set_attribute("company_ai.rag_used_chunks", used_chunks)
                rag_span.set_attribute("company_ai.rag_context_chars", len(files_text))

        root_span.set_attribute("company_ai.rag_used", rag_used)

        try:
            result = await _ROUTER.execute(
                mode=req.mode,
                system_prompt=system_prompt,
                user_prompt=req.prompt,
                context_text=files_text,
                history=[m.model_dump() for m in req.history],
                model_override=req.model_override,
                mask_amounts=req.mask_amounts,
                force_local_reasons=force_local_reasons,
            )
        except Exception as exc:
            mark_span_error(root_span, exc)
            raise HTTPException(status_code=502, detail=str(exc))

        root_span.set_attribute("company_ai.effective_route", result.effective_route)
        root_span.set_attribute("company_ai.provider", result.response.provider)
        root_span.set_attribute("company_ai.model", result.response.model)
        root_span.set_attribute("company_ai.pii_level", result.scan_result.level)
        root_span.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            sanitize_for_trace(
                result.response.text,
                scan_level=result.scan_result.level,
                mask_amounts=req.mask_amounts,
            ),
        )

        return {
            "answer": result.response.text,
            "provider": result.response.provider,
            "model": result.response.model,
            "effective_route": result.effective_route,
            "requested_mode": result.requested_mode,
            "route_reason": result.route_reason,
            "scan": {
                "level": result.scan_result.level,
                "reasons": result.scan_result.reasons,
                "total_findings": result.scan_result.total_findings,
            },
            "masked_count": len(result.masked_items),
            "masked_items": result.masked_items,
            "rag_used": rag_used,
            "rag_info": rag_info,
            "metrics": {
                "input_tokens": result.response.input_tokens,
                "output_tokens": result.response.output_tokens,
                "latency_ms": result.response.latency_ms,
                "cost_rub": result.response.cost_rub,
            },
        }


@app.post("/api/export")
async def export_result(req: ExportRequest):
    fmt = req.format.lower().strip()
    if fmt == "docx":
        data = export_to_docx(req.content, title=req.title)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = "company_ai_report.docx"
    elif fmt == "xlsx":
        data = export_to_xlsx(req.content, title=req.title)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "company_ai_report.xlsx"
    else:
        data = export_to_markdown(req.content, title=req.title)
        media = "text/markdown; charset=utf-8"
        filename = "company_ai_report.md"

    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
