# -*- coding: utf-8 -*-
"""
ingestion/rag_engine.py — Лёгкий гибридный RAG (BM25 + локальные эмбеддинги Ollama nomic-embed-text + RRF).
Используется автоматически, когда суммарный объём загруженных документов превышает лимит прямого контекста.
"""

import math
import re
from collections import Counter
from typing import List, Optional, Tuple

from core.config import settings
from providers.ollama_provider import OllamaProvider

_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]{2,}")


def split_into_chunks(text: str, chunk_size: int | None = None, overlap: int | None = None) -> List[str]:
    size = chunk_size or settings.chunk_size
    ov = overlap or settings.chunk_overlap
    if len(text) <= size:
        return [text] if text.strip() else []

    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(start + 1, end - ov)
    return chunks


def _tokenize(text: str) -> List[str]:
    return _WORD_RE.findall(text.lower())


def _bm25_scores(query: str, docs: List[str], k1: float = 1.5, b: float = 0.75) -> List[float]:
    if not docs:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return [0.0] * len(docs)

    tokenized_docs = [_tokenize(d) for d in docs]
    avg_len = sum(len(d) for d in tokenized_docs) / max(1, len(tokenized_docs))
    n_docs = len(tokenized_docs)

    df: Counter[str] = Counter()
    for d in tokenized_docs:
        for tok in set(d):
            df[tok] += 1

    scores: List[float] = []
    for d in tokenized_docs:
        tf = Counter(d)
        d_len = len(d)
        score = 0.0
        for tok in q_tokens:
            if tok not in tf:
                continue
            idf = math.log((n_docs - df[tok] + 0.5) / (df[tok] + 0.5) + 1.0)
            freq = tf[tok]
            denom = freq + k1 * (1.0 - b + b * (d_len / max(1.0, avg_len)))
            score += idf * (freq * (k1 + 1.0)) / max(1e-9, denom)
        scores.append(score)
    return scores


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


async def retrieve_relevant_chunks(
    query: str,
    full_text: str,
    top_k: int = 8,
    use_embeddings: bool = True,
    ollama: Optional[OllamaProvider] = None,
) -> Tuple[str, int, int]:
    """
    Возвращает (собранный контекст из топ-чанков, всего чанков, использовано чанков).
    Если Ollama embeddings недоступны, мягко деградирует до чистого BM25.
    """
    chunks = split_into_chunks(full_text)
    if len(chunks) <= top_k:
        return full_text, len(chunks), len(chunks)

    bm25 = _bm25_scores(query, chunks)
    bm25_ranked = sorted(range(len(chunks)), key=lambda i: bm25[i], reverse=True)

    rrf_scores = {i: 0.0 for i in range(len(chunks))}
    for rank, idx in enumerate(bm25_ranked):
        rrf_scores[idx] += 1.0 / (60 + rank + 1)

    if use_embeddings:
        try:
            provider = ollama or OllamaProvider()
            q_emb = await provider.embed(query)
            if q_emb:
                # Ограничим векторный расчёт топ-40 кандидатами от BM25 + равномерной выборкой для скорости
                candidate_indices = list(dict.fromkeys(bm25_ranked[:40]))
                vec_pairs = []
                for idx in candidate_indices:
                    c_emb = await provider.embed(chunks[idx][:2000])
                    vec_pairs.append((idx, _cosine(q_emb, c_emb)))
                vec_pairs.sort(key=lambda x: x[1], reverse=True)
                for rank, (idx, _) in enumerate(vec_pairs):
                    rrf_scores[idx] += 1.0 / (60 + rank + 1)
        except Exception:
            pass

    best_indices = sorted(rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True)[:top_k]
    best_indices.sort()  # сохраняем исходный порядок в документе

    selected = "\n\n---\n\n".join(f"[Фрагмент {i + 1}/{len(chunks)}]\n{chunks[i]}" for i in best_indices)
    return selected, len(chunks), len(best_indices)
