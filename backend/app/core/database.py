"""异步数据库引擎 / Session 管理。"""
from __future__ import annotations

import json

from typing import AsyncGenerator

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    pass


_is_sqlite = settings.is_sqlite

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    future=True,
    # 中文不转义保存：既省空间，也让 JSON 字段的 contains 关键词检索可命中
    json_serializer=lambda obj: json.dumps(obj, ensure_ascii=False, default=str),
    **({"connect_args": {"check_same_thread": False}} if _is_sqlite else {}),
)

SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


_EXTRA_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "workflows": [
        ("mode", "VARCHAR(24) DEFAULT 'workflow'"),
        ("icon", "VARCHAR(32) DEFAULT '🤖'"),
        ("icon_bg", "VARCHAR(16) DEFAULT '#EEF4FF'"),
        ("features", "JSON"),
        ("environment_variables", "JSON"),
        ("conversation_variables", "JSON"),
        ("published_at", "DATETIME"),
        ("published_graph", "JSON"),
        ("published_features", "JSON"),
        ("site_enabled", "BOOLEAN DEFAULT 1"),
        ("api_enabled", "BOOLEAN DEFAULT 1"),
        ("site_token", "VARCHAR(64)"),
        ("site_config", "JSON"),
    ],
    "workflow_runs": [
        ("conversation_id", "VARCHAR(64)"),
        ("end_user_id", "VARCHAR(64)"),
        ("prompt_tokens", "INTEGER DEFAULT 0"),
        ("completion_tokens", "INTEGER DEFAULT 0"),
        ("workflow_version", "INTEGER"),
    ],
    "datasets": [
        ("icon", "VARCHAR(32) DEFAULT '📙'"),
        ("icon_bg", "VARCHAR(16) DEFAULT '#FFF4ED'"),
        ("indexing_technique", "VARCHAR(24) DEFAULT 'high_quality'"),
        ("doc_form", "VARCHAR(24) DEFAULT 'text_model'"),
        ("retrieval_model", "JSON"),
    ],
    "documents": [
        ("enabled", "BOOLEAN DEFAULT 1"),
        ("archived", "BOOLEAN DEFAULT 0"),
        ("hit_count", "INTEGER DEFAULT 0"),
        ("doc_form", "VARCHAR(24) DEFAULT 'text_model'"),
    ],
    "document_segments": [
        ("keywords", "JSON"),
        ("enabled", "BOOLEAN DEFAULT 1"),
        ("hit_count", "INTEGER DEFAULT 0"),
        ("answer", "TEXT DEFAULT ''"),
    ],
    "model_providers": [
        ("description", "TEXT DEFAULT ''"),
        ("credential_status", "VARCHAR(24) DEFAULT 'unverified'"),
        ("last_error", "TEXT DEFAULT ''"),
    ],
    "model_configs": [
        ("mode", "VARCHAR(24) DEFAULT 'chat'"),
        ("features", "JSON"),
    ],
}


def _ensure_schema_columns(sync_conn) -> None:
    """幂等补充新增列，保证已有 SQLite/PostgreSQL 数据库平滑升级。"""
    inspector = inspect(sync_conn)
    existing_tables = set(inspector.get_table_names())
    for table, cols in _EXTRA_COLUMNS.items():
        if table not in existing_tables:
            continue
        present = {c["name"] for c in inspector.get_columns(table)}
        for col_name, col_ddl in cols:
            if col_name not in present:
                sync_conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))


async def init_db() -> None:
    """开发环境自动建表（生产使用 alembic upgrade head）。"""
    from app import models  # noqa: F401  确保模型注册到 metadata

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_schema_columns)
