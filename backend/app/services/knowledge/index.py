"""向量化与检索。

说明：向量统一持久化在 document_segments.embedding（JSON 浮点数组），
保证 SQLite / PostgreSQL 行为一致；PostgreSQL 部署（docker-compose 已启用 pgvector）
可直接在迁移后用 pgvector 的 `<=>` 运算符替换 `_cosine` 全表计算以获得 HNSW 加速，
接口保持不变，业务层无需改动。
"""
from __future__ import annotations

import math
import re
from typing import Any, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.knowledge import Dataset, Document, DocumentSegment
from app.models.model_provider import ModelConfig
from app.providers.registry import build_provider_for_config, get_model_config


async def resolve_embedding_model(db: AsyncSession, dataset: Dataset) -> ModelConfig:
    if dataset.embedding_model_id:
        cfg = await db.get(ModelConfig, dataset.embedding_model_id)
        if cfg:
            return cfg
    # 回退：任意可用的 embedding 模型
    stmt = (
        select(ModelConfig)
        .where(ModelConfig.model_type == "embedding", ModelConfig.enabled.is_(True))
        .order_by(ModelConfig.is_default.desc())
        .limit(1)
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        raise AppError("尚未配置 Embedding 模型，请先到「模型管理」添加 embedding 类型模型")
    return cfg


async def embed_texts(db: AsyncSession, dataset: Dataset, texts: Sequence[str]) -> list[list[float]]:
    cfg = await resolve_embedding_model(db, dataset)
    provider = await build_provider_for_config(db, cfg)
    vectors: list[list[float]] = []
    batch = 16
    for i in range(0, len(texts), batch):
        vectors.extend(await provider.embed(cfg.model_name, list(texts[i : i + batch])))
    return vectors


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _tokenize_query(query: str) -> list[str]:
    q = (query or "").strip().lower()
    if not q:
        return []
    terms: list[str] = []
    for w in re.findall(r"[a-z0-9_+-]{2,}", q):
        terms.append(w)
    for cjk in re.findall(r"[\u4e00-\u9fff]+", q):
        if len(cjk) <= 2:
            terms.append(cjk)
        else:
            terms.append(cjk)
            for i in range(len(cjk) - 1):
                terms.append(cjk[i : i + 2])
    # 去重保序
    seen: set[str] = set()
    out: list[str] = []
    for t in terms:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _keyword_score(query: str, content: str, keywords: Sequence[str] | None = None) -> float:
    q = (query or "").strip().lower()
    text = (content or "").lower()
    if not q or not text:
        return 0.0
    if q in text:
        return 0.95
    terms = _tokenize_query(q)
    if not terms:
        return 0.0
    kw_text = " ".join(str(k).lower() for k in (keywords or []))
    hits = 0.0
    for t in terms:
        if t in text:
            hits += 1.0
        elif kw_text and t in kw_text:
            hits += 0.85
    return min(0.92, round(hits / len(terms), 4))


async def retrieve_segments(
    db: AsyncSession,
    dataset_ids: list[str],
    query: str,
    top_k: int = 4,
    threshold: float = 0.3,
    *,
    keyword: Optional[str] = None,
    search_method: Optional[str] = None,
    weights: Optional[float] = None,
    score_threshold_enabled: bool = True,
) -> list[dict[str, Any]]:
    """统一检索入口：支持向量检索 / 全文检索 / 混合检索，兼容经济型知识库。"""
    if not dataset_ids or not query.strip():
        return []

    datasets = (await db.execute(select(Dataset).where(Dataset.id.in_(dataset_ids)))).scalars().all()
    if not datasets:
        return []

    ds0 = datasets[0]
    rm = ds0.retrieval_model or {}
    method = search_method or rm.get("search_method") or "hybrid_search"
    alpha = float(weights if weights is not None else rm.get("weights", 0.7))
    eff_threshold = threshold if score_threshold_enabled else 0.0

    # 经济型知识库无向量，自动走全文关键词检索
    all_economy = all((d.indexing_technique or "high_quality") == "economy" for d in datasets)
    if all_economy:
        method = "full_text_search"

    stmt = (
        select(DocumentSegment, Document)
        .join(Document, Document.id == DocumentSegment.document_id, isouter=True)
        .where(DocumentSegment.dataset_id.in_(dataset_ids))
        .limit(5000)
    )
    rows = (await db.execute(stmt)).all()

    # 过滤已禁用/已归档文档与已禁用分段
    active_rows = [
        (seg, doc)
        for seg, doc in rows
        if (seg.enabled is not False) and (doc is None or (doc.enabled is not False and doc.archived is not True))
    ]
    if not active_rows:
        return []

    query_vec: Optional[list[float]] = None
    if method in ("semantic_search", "hybrid_search"):
        query_vec = (await embed_texts(db, ds0, [query]))[0]

    kw_query = (keyword or query).strip()
    scored: list[tuple[float, DocumentSegment, Optional[Document]]] = []
    for seg, doc in active_rows:
        emb = seg.embedding or []
        sem_score = _cosine(query_vec, emb) if (query_vec and emb) else 0.0
        ft_score = _keyword_score(kw_query, seg.content, seg.keywords)

        if method == "full_text_search":
            score = ft_score
        elif method == "semantic_search":
            if not emb:
                continue
            score = sem_score
        else:  # hybrid_search
            score = (alpha * sem_score + (1.0 - alpha) * ft_score) if emb else ft_score

        score = round(float(score), 4)
        if score <= 0 or score < eff_threshold:
            continue
        scored.append((score, seg, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_items = scored[: max(1, top_k)]

    # 更新命中次数
    touched_docs: set[str] = set()
    results: list[dict[str, Any]] = []
    for score, seg, doc in top_items:
        seg.hit_count = (seg.hit_count or 0) + 1
        if doc and doc.id not in touched_docs:
            doc.hit_count = (doc.hit_count or 0) + 1
            touched_docs.add(doc.id)
        results.append(
            {
                "segment_id": seg.id,
                "document_id": seg.document_id,
                "document_name": doc.name if doc else "",
                "content": seg.content,
                "answer": seg.answer or "",
                "keywords": seg.keywords or [],
                "score": score,
                "position": seg.position,
                "tokens": seg.tokens,
                "heading": seg.heading or "",
            }
        )
    if top_items:
        await db.commit()
    return results


async def keyword_search(
    db: AsyncSession, dataset_ids: list[str], query: str, top_k: int = 5
) -> list[dict[str, Any]]:
    """关键词检索（全文/经济型及无 Embedding 模型时的降级能力）。"""
    return await retrieve_segments(
        db,
        dataset_ids,
        query,
        top_k=top_k,
        threshold=0.0,
        search_method="full_text_search",
        score_threshold_enabled=False,
    )
