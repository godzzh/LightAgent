"""工作流接口：图管理、校验、发布、访问入口、运行记录、监测统计。"""
from __future__ import annotations

import copy
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import Pagination, get_current_user, paginate
from app.core.exceptions import AppError, NotFoundError, ValidationFailedError
from app.core.response import EnvelopeRoute
from app.core.security import generate_api_key
from app.engines.nodes import NODE_DEFINITIONS, NODE_EXECUTORS, NodeContext, NodeExecutionError
from app.engines.workflow_engine import WorkflowEngine
from app.models.base import utcnow
from app.models.user import User
from app.models.workflow import Workflow, WorkflowApiKey, WorkflowNodeRun, WorkflowRun, WorkflowVersion
from app.providers.base import ProviderError
from app.providers.registry import build_provider_for_config, get_model_config
from app.schemas.knowledge import (
    WorkflowApiKeyCreateRequest,
    WorkflowApiToggleRequest,
    WorkflowCreate,
    WorkflowPublishRequest,
    WorkflowRunRequest,
    WorkflowSingleNodeRunRequest,
    WorkflowSiteUpdateRequest,
    WorkflowUpdate,
)
from app.services.knowledge.index import retrieve_segments
from app.services.workflow.service import run_workflow, stream_workflow
from app.utils.sse import sse_response

router = APIRouter(route_class=EnvelopeRoute, prefix="/workflows", tags=["工作流"])


def _gen_site_token() -> str:
    return secrets.token_urlsafe(12)


async def _ensure_site_token(wf: Workflow, db: AsyncSession) -> None:
    if wf.status == "published" and not wf.site_token:
        wf.site_token = _gen_site_token()
        if wf.site_enabled is None:
            wf.site_enabled = True
        if wf.api_enabled is None:
            wf.api_enabled = True
        await db.commit()
        await db.refresh(wf)


def _parse_dt(val: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not val:
        return None
    raw = val.strip()
    if not raw:
        return None
    try:
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            dt = datetime.strptime(raw, "%Y-%m-%d")
            return dt + timedelta(days=1) - timedelta(microseconds=1) if end_of_day else dt
        normalized = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        return None


def default_graph(mode: str = "workflow") -> dict[str, Any]:
    if mode == "chatflow":
        return {
            "nodes": [
                {
                    "id": "start_1",
                    "type": "start",
                    "position": {"x": 80, "y": 220},
                    "data": {
                        "title": "开始",
                        "desc": "对话入口，内置 sys.query 等系统变量",
                        "params": [],
                    },
                },
                {
                    "id": "llm_1",
                    "type": "llm",
                    "position": {"x": 380, "y": 220},
                    "data": {
                        "title": "LLM",
                        "desc": "结合对话记忆回复用户问题",
                        "system_prompt": "你是一个专业、友好的 AI 助手，请清晰简洁地回答用户问题。",
                        "user_prompt": "{{sys.query}}",
                        "memory_enabled": True,
                        "memory_window": 10,
                        "temperature": 0.7,
                        "max_tokens": 2048,
                    },
                },
                {
                    "id": "answer_1",
                    "type": "answer",
                    "position": {"x": 700, "y": 220},
                    "data": {
                        "title": "直接回复",
                        "desc": "向对话窗口流式输出回复",
                        "answer": "{{llm_1.text}}",
                    },
                },
            ],
            "edges": [
                {"id": "e_start_llm", "source": "start_1", "target": "llm_1"},
                {"id": "e_llm_answer", "source": "llm_1", "target": "answer_1"},
            ],
        }
    return {
        "nodes": [
            {
                "id": "start_1",
                "type": "start",
                "position": {"x": 80, "y": 220},
                "data": {
                    "title": "开始",
                    "desc": "定义工作流输入参数",
                    "params": [
                        {"name": "query", "type": "string", "required": True, "default": "", "description": "输入内容"}
                    ],
                },
            },
            {
                "id": "llm_1",
                "type": "llm",
                "position": {"x": 380, "y": 220},
                "data": {
                    "title": "LLM",
                    "desc": "处理输入并生成结果",
                    "system_prompt": "你是一个高效的数据处理与内容生成助手。",
                    "user_prompt": "{{start.query}}",
                    "memory_enabled": False,
                    "temperature": 0.7,
                    "max_tokens": 2048,
                },
            },
            {
                "id": "end_1",
                "type": "end",
                "position": {"x": 700, "y": 220},
                "data": {
                    "title": "结束",
                    "desc": "输出最终结构化变量",
                    "outputs": [{"name": "text", "value_selector": "llm_1.text"}],
                },
            },
        ],
        "edges": [
            {"id": "e_start_llm", "source": "start_1", "target": "llm_1"},
            {"id": "e_llm_end", "source": "llm_1", "target": "end_1"},
        ],
    }


def _wf_out(w: Workflow) -> dict:
    mode = w.mode or "workflow"
    token = w.site_token or ""
    webapp_prefix = "chat" if mode == "chatflow" else "workflow"
    return {
        "id": w.id,
        "name": w.name,
        "description": w.description,
        "mode": mode,
        "icon": w.icon or ("💬" if mode == "chatflow" else "⚡"),
        "icon_bg": w.icon_bg or ("#E0F2FE" if mode == "chatflow" else "#EEF2FF"),
        "graph": w.graph or {},
        "features": w.features or {},
        "environment_variables": w.environment_variables or [],
        "conversation_variables": w.conversation_variables or [],
        "version": w.version,
        "status": w.status,
        "published_at": w.published_at,
        "has_published_version": bool(w.status == "published" and (w.published_graph or w.published_at)),
        "site_enabled": bool(True if w.site_enabled is None else w.site_enabled),
        "api_enabled": bool(True if w.api_enabled is None else w.api_enabled),
        "site_token": token,
        "site_config": w.site_config or {},
        "webapp_path": f"/app/{webapp_prefix}/{token}" if token else "",
        "run_count": w.run_count,
        "created_at": w.created_at,
        "updated_at": w.updated_at,
    }


@router.get("/node-definitions", summary="可用节点类型")
async def node_definitions(user: User = Depends(get_current_user)):
    return NODE_DEFINITIONS


@router.get("", summary="工作流列表")
async def list_workflows(
    keyword: str = "",
    mode: Optional[str] = None,
    p: Pagination = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Workflow)
    count_stmt = select(func.count(Workflow.id))
    if keyword:
        stmt = stmt.where(Workflow.name.contains(keyword))
        count_stmt = count_stmt.where(Workflow.name.contains(keyword))
    if mode in ("workflow", "chatflow"):
        stmt = stmt.where(Workflow.mode == mode)
        count_stmt = count_stmt.where(Workflow.mode == mode)
    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(Workflow.updated_at.desc()).offset(p.offset).limit(p.page_size))
    ).scalars().all()
    return paginate(
        [
            {
                **_wf_out(w),
                "graph": {
                    "nodes": (w.graph or {}).get("nodes", []),
                    "node_count": len([n for n in (w.graph or {}).get("nodes", []) if n.get("type") != "note"]),
                },
            }
            for w in rows
        ],
        int(total),
        p,
    )


@router.post("", summary="创建工作流")
async def create_workflow(
    payload: WorkflowCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.workspace_service import get_user_workspace

    ws = await get_user_workspace(db, user)
    wf = Workflow(
        workspace_id=ws.id,
        name=payload.name,
        description=payload.description,
        mode=payload.mode,
        icon=payload.icon or ("💬" if payload.mode == "chatflow" else "⚡"),
        icon_bg=payload.icon_bg or ("#E0F2FE" if payload.mode == "chatflow" else "#EEF2FF"),
        graph=payload.graph or default_graph(payload.mode),
        features=payload.features or (
            {"welcome_message": "你好！请问有什么我可以帮你的？", "opening_questions": []}
            if payload.mode == "chatflow"
            else {}
        ),
        environment_variables=payload.environment_variables or [],
        conversation_variables=payload.conversation_variables or [],
    )
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.get("/{workflow_id}", summary="工作流详情")
async def get_workflow(
    workflow_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    await _ensure_site_token(wf, db)
    return _wf_out(wf)


@router.patch("/{workflow_id}", summary="保存工作流（自动生成版本快照）")
async def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    if payload.name is not None:
        wf.name = payload.name
    if payload.description is not None:
        wf.description = payload.description
    if payload.mode is not None:
        wf.mode = payload.mode
    if payload.icon is not None:
        wf.icon = payload.icon
    if payload.icon_bg is not None:
        wf.icon_bg = payload.icon_bg
    if payload.status is not None:
        wf.status = payload.status
    if payload.features is not None:
        wf.features = payload.features
    if payload.environment_variables is not None:
        wf.environment_variables = payload.environment_variables
    if payload.conversation_variables is not None:
        wf.conversation_variables = payload.conversation_variables
    if payload.graph is not None:
        wf.graph = payload.graph
        wf.version = (wf.version or 1) + 1
        db.add(
            WorkflowVersion(
                workflow_id=wf.id, version=wf.version, graph=payload.graph, note="草稿保存"
            )
        )
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.post("/{workflow_id}/publish", summary="发布工作流")
async def publish_workflow(
    workflow_id: str,
    note: Optional[str] = None,
    payload: Optional[WorkflowPublishRequest] = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    check = WorkflowEngine(wf.graph or {}).validate()
    if not check.ok:
        raise ValidationFailedError("；".join(check.errors))
    effective_note = (payload.note if payload and payload.note else None) or note or "发布更新"
    wf.status = "published"
    wf.published_at = utcnow()
    wf.published_graph = copy.deepcopy(wf.graph or {})
    wf.published_features = copy.deepcopy(wf.features or {})
    if not wf.site_token:
        wf.site_token = _gen_site_token()
    if wf.site_enabled is None:
        wf.site_enabled = True
    if wf.api_enabled is None:
        wf.api_enabled = True
    wf.version = (wf.version or 1) + 1
    db.add(WorkflowVersion(workflow_id=wf.id, version=wf.version, graph=wf.graph or {}, note=effective_note))
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.patch("/{workflow_id}/site", summary="更新 Web 应用访问设置")
async def update_workflow_site(
    workflow_id: str,
    payload: WorkflowSiteUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    if payload.site_enabled is not None:
        wf.site_enabled = payload.site_enabled
    if payload.site_config is not None:
        merged = dict(wf.site_config or {})
        merged.update(payload.site_config)
        wf.site_config = merged
    await _ensure_site_token(wf, db)
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.post("/{workflow_id}/site/reset-token", summary="重置 Web 应用访问链接 Token")
async def reset_workflow_site_token(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    wf.site_token = _gen_site_token()
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.patch("/{workflow_id}/api-enable", summary="开关工作流对外 API")
async def toggle_workflow_api(
    workflow_id: str,
    payload: WorkflowApiToggleRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    wf.api_enabled = payload.api_enabled
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.get("/{workflow_id}/api-keys", summary="列出工作流 API 密钥")
async def list_workflow_api_keys(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    rows = (
        await db.execute(
            select(WorkflowApiKey)
            .where(WorkflowApiKey.workflow_id == workflow_id)
            .order_by(WorkflowApiKey.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "enabled": k.enabled,
            "last_used_at": k.last_used_at,
            "created_at": k.created_at,
        }
        for k in rows
    ]


@router.post("/{workflow_id}/api-keys", summary="生成工作流 API 密钥")
async def create_workflow_api_key(
    workflow_id: str,
    payload: Optional[WorkflowApiKeyCreateRequest] = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    raw, prefix, digest = generate_api_key()
    key = WorkflowApiKey(
        workflow_id=workflow_id,
        name=(payload.name if payload else "default") or "default",
        key_prefix=prefix,
        key_hash=digest,
        enabled=True,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return {
        "id": key.id,
        "name": key.name,
        "key_prefix": key.key_prefix,
        "api_key": raw,
        "created_at": key.created_at,
    }


@router.delete("/{workflow_id}/api-keys/{key_id}", summary="删除工作流 API 密钥")
async def delete_workflow_api_key(
    workflow_id: str,
    key_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    key = await db.get(WorkflowApiKey, key_id)
    if not key or key.workflow_id != workflow_id:
        raise NotFoundError("API 密钥不存在")
    await db.delete(key)
    await db.commit()
    return {"ok": True}


@router.post("/{workflow_id}/duplicate", summary="复制工作流")
async def duplicate_workflow(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    copy_wf = Workflow(
        workspace_id=wf.workspace_id,
        name=f"{wf.name} (副本)",
        description=wf.description,
        mode=wf.mode or "workflow",
        icon=wf.icon or "🤖",
        icon_bg=wf.icon_bg or "#EEF4FF",
        graph=wf.graph or {},
        features=wf.features or {},
        environment_variables=wf.environment_variables or [],
        conversation_variables=wf.conversation_variables or [],
        status="draft",
    )
    db.add(copy_wf)
    await db.commit()
    await db.refresh(copy_wf)
    return _wf_out(copy_wf)


@router.get("/{workflow_id}/versions", summary="版本历史")
async def list_versions(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_id == workflow_id)
            .order_by(WorkflowVersion.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    return [
        {
            "id": v.id,
            "version": v.version,
            "note": v.note,
            "node_count": len((v.graph or {}).get("nodes", [])),
            "created_at": v.created_at,
        }
        for v in rows
    ]


@router.post("/{workflow_id}/versions/{version_id}/restore", summary="恢复历史版本")
async def restore_version(
    workflow_id: str,
    version_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    ver = await db.get(WorkflowVersion, version_id)
    if not wf or not ver or ver.workflow_id != workflow_id:
        raise NotFoundError("版本记录不存在")
    wf.graph = ver.graph or {}
    wf.version = (wf.version or 1) + 1
    db.add(WorkflowVersion(workflow_id=wf.id, version=wf.version, graph=wf.graph, note=f"恢复自 v{ver.version}"))
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


@router.post("/{workflow_id}/nodes/{node_id}/run", summary="单节点调试运行")
async def run_single_node(
    workflow_id: str,
    node_id: str,
    payload: WorkflowSingleNodeRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    nodes = (wf.graph or {}).get("nodes") or []
    target = next((n for n in nodes if n.get("id") == node_id), None)
    if not target:
        raise NotFoundError("节点不存在")
    ntype = target.get("type", "")
    if ntype not in NODE_EXECUTORS:
        raise ValidationFailedError(f"节点类型 {ntype} 不支持单步运行")

    async def get_provider(model_config_id: Optional[str]):
        cfg = await get_model_config(db, model_config_id)
        provider = await build_provider_for_config(db, cfg)
        return provider, cfg

    async def retrieve(dataset_ids: list[str], q: str, top_k: int, threshold: float):
        return await retrieve_segments(db, dataset_ids, q, top_k, threshold)

    env_map = {item["name"]: item.get("value", "") for item in (wf.environment_variables or []) if isinstance(item, dict) and item.get("name")}
    conv_map = {item["name"]: item.get("value", "") for item in (wf.conversation_variables or []) if isinstance(item, dict) and item.get("name")}
    variables: dict[str, Any] = {
        "sys": {"query": str(payload.inputs.get("query") or ""), "dialogue_count": 1, "conversation_id": "single_run"},
        "env": env_map,
        "conv": conv_map,
        "start": dict(payload.inputs or {}),
    }
    variables.update(payload.variables or {})
    ctx = NodeContext(
        db=db,
        variables=variables,
        get_provider=get_provider,
        retrieve=retrieve,
        run_inputs=dict(payload.inputs or {}),
        mode=wf.mode or "workflow",
    )
    t0 = time.perf_counter()
    try:
        outputs = await NODE_EXECUTORS[ntype](target, ctx)
    except NodeExecutionError as exc:
        raise ValidationFailedError(exc.message) from None
    except ProviderError as exc:
        raise AppError(exc.message, code=50200) from None
    return {
        "node_id": node_id,
        "node_type": ntype,
        "inputs": payload.inputs,
        "outputs": outputs,
        "usage": ctx.usage.__dict__,
        "duration_ms": int((time.perf_counter() - t0) * 1000),
    }


@router.delete("/{workflow_id}", summary="删除工作流")
async def delete_workflow(
    workflow_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    await db.delete(wf)
    await db.commit()
    return {"ok": True}


@router.post("/{workflow_id}/validate", summary="校验工作流图")
async def validate_workflow(
    workflow_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    check = WorkflowEngine(wf.graph or {}).validate()
    return {"ok": check.ok, "errors": check.errors}


@router.post("/{workflow_id}/run", summary="运行工作流（stream=true 返回 SSE）")
async def run(
    workflow_id: str,
    payload: WorkflowRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")

    if payload.stream:
        return sse_response(
            stream_workflow(
                workflow_id=workflow_id,
                inputs=payload.inputs,
                query=payload.query,
                history=payload.history,
                conversation_id=payload.conversation_id,
                conversation_variables=payload.conversation_variables,
                source="debug",
            )
        )
    return await run_workflow(
        workflow_id=workflow_id,
        inputs=payload.inputs,
        query=payload.query,
        history=payload.history,
        conversation_id=payload.conversation_id,
        conversation_variables=payload.conversation_variables,
        source="debug",
    )


@router.get("/{workflow_id}/runs", summary="运行记录")
async def list_runs(
    workflow_id: str,
    status: Optional[str] = None,
    source: Optional[str] = None,
    keyword: Optional[str] = None,
    start_at: Optional[str] = None,
    end_at: Optional[str] = None,
    p: Pagination = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filters = [WorkflowRun.workflow_id == workflow_id]
    if status and status != "all":
        filters.append(WorkflowRun.status == status)
    if source and source != "all":
        filters.append(WorkflowRun.source == source)
    dt_start = _parse_dt(start_at, end_of_day=False)
    dt_end = _parse_dt(end_at, end_of_day=True)
    if dt_start:
        filters.append(WorkflowRun.created_at >= dt_start)
    if dt_end:
        filters.append(WorkflowRun.created_at <= dt_end)
    if keyword and keyword.strip():
        kw = keyword.strip()
        filters.append(
            or_(
                WorkflowRun.id.contains(kw),
                WorkflowRun.error.contains(kw),
                WorkflowRun.end_user_id.contains(kw),
                cast(WorkflowRun.inputs, String).contains(kw),
                cast(WorkflowRun.outputs, String).contains(kw),
            )
        )

    total = (await db.execute(select(func.count(WorkflowRun.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(WorkflowRun)
            .where(*filters)
            .order_by(WorkflowRun.created_at.desc())
            .offset(p.offset)
            .limit(p.page_size)
        )
    ).scalars().all()
    return paginate(
        [
            {
                "id": r.id,
                "workflow_id": r.workflow_id,
                "conversation_id": r.conversation_id,
                "end_user_id": r.end_user_id or "anonymous",
                "workflow_version": r.workflow_version,
                "status": r.status,
                "inputs": r.inputs,
                "outputs": r.outputs,
                "error": r.error,
                "duration_ms": r.duration_ms,
                "prompt_tokens": r.prompt_tokens or 0,
                "completion_tokens": r.completion_tokens or 0,
                "total_tokens": r.total_tokens,
                "source": r.source,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
                "created_at": r.created_at,
            }
            for r in rows
        ],
        int(total),
        p,
    )


@router.get("/{workflow_id}/statistics", summary="工作流监测统计")
async def workflow_statistics(
    workflow_id: str,
    days: int = 7,
    start: Optional[str] = None,
    end: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    end_dt = _parse_dt(end, end_of_day=True) or now.replace(hour=23, minute=59, second=59, microsecond=999999)
    if start:
        start_dt = _parse_dt(start, end_of_day=False) or (end_dt - timedelta(days=max(days, 0))).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    else:
        span = max(min(days, 365), 0)
        start_dt = (end_dt - timedelta(days=span)).replace(hour=0, minute=0, second=0, microsecond=0)

    if start_dt > end_dt:
        start_dt, end_dt = end_dt.replace(hour=0, minute=0, second=0, microsecond=0), end_dt

    rows = (
        await db.execute(
            select(WorkflowRun)
            .where(
                WorkflowRun.workflow_id == workflow_id,
                WorkflowRun.created_at >= start_dt,
                WorkflowRun.created_at <= end_dt,
            )
            .order_by(WorkflowRun.created_at.asc())
        )
    ).scalars().all()

    date_keys: list[str] = []
    cur = start_dt.date()
    end_date = end_dt.date()
    while cur <= end_date:
        date_keys.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)

    buckets: dict[str, dict[str, Any]] = {
        d: {
            "runs": 0,
            "succeeded": 0,
            "failed": 0,
            "users": set(),
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "duration_sum": 0,
        }
        for d in date_keys
    }

    total_runs = 0
    succeeded_runs = 0
    failed_runs = 0
    total_tokens = 0
    prompt_tokens = 0
    completion_tokens = 0
    duration_sum = 0
    all_users: set[str] = set()
    source_counts: dict[str, int] = {"webapp": 0, "api": 0, "debug": 0}

    for r in rows:
        total_runs += 1
        if r.status == "succeeded":
            succeeded_runs += 1
        elif r.status == "failed":
            failed_runs += 1
        r_tokens = int(r.total_tokens or 0)
        r_prompt = int(r.prompt_tokens or 0)
        r_comp = int(r.completion_tokens or 0)
        r_dur = int(r.duration_ms or 0)
        total_tokens += r_tokens
        prompt_tokens += r_prompt
        completion_tokens += r_comp
        duration_sum += r_dur

        uid = (r.end_user_id or "anonymous").strip() or "anonymous"
        all_users.add(uid)
        src = r.source or "debug"
        source_counts[src] = source_counts.get(src, 0) + 1

        d_key = r.created_at.strftime("%Y-%m-%d")
        if d_key in buckets:
            b = buckets[d_key]
            b["runs"] += 1
            if r.status == "succeeded":
                b["succeeded"] += 1
            elif r.status == "failed":
                b["failed"] += 1
            b["users"].add(uid)
            b["total_tokens"] += r_tokens
            b["prompt_tokens"] += r_prompt
            b["completion_tokens"] += r_comp
            b["duration_sum"] += r_dur

    active_users = len(all_users)
    success_rate = round((succeeded_runs / total_runs) * 100, 1) if total_runs else 0.0
    avg_duration_ms = round(duration_sum / total_runs) if total_runs else 0
    avg_interactions = round(total_runs / active_users, 2) if active_users else 0.0

    return {
        "summary": {
            "total_runs": total_runs,
            "succeeded_runs": succeeded_runs,
            "failed_runs": failed_runs,
            "success_rate": success_rate,
            "active_users": active_users,
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "avg_duration_ms": avg_duration_ms,
            "avg_interactions": avg_interactions,
        },
        "daily_runs": [
            {
                "date": d,
                "runs": buckets[d]["runs"],
                "succeeded": buckets[d]["succeeded"],
                "failed": buckets[d]["failed"],
            }
            for d in date_keys
        ],
        "daily_users": [{"date": d, "terminal_count": len(buckets[d]["users"])} for d in date_keys],
        "daily_tokens": [
            {
                "date": d,
                "token_count": buckets[d]["total_tokens"],
                "prompt_tokens": buckets[d]["prompt_tokens"],
                "completion_tokens": buckets[d]["completion_tokens"],
            }
            for d in date_keys
        ],
        "daily_avg_interactions": [
            {
                "date": d,
                "interactions": (
                    round(buckets[d]["runs"] / len(buckets[d]["users"]), 2)
                    if buckets[d]["users"]
                    else 0.0
                ),
            }
            for d in date_keys
        ],
        "daily_avg_latency": [
            {
                "date": d,
                "latency_ms": (
                    round(buckets[d]["duration_sum"] / buckets[d]["runs"])
                    if buckets[d]["runs"]
                    else 0
                ),
            }
            for d in date_keys
        ],
        "source_breakdown": [
            {"source": src, "count": cnt}
            for src, cnt in source_counts.items()
            if cnt > 0 or src in ("webapp", "api", "debug")
        ],
    }


@router.get("/runs/{run_id}", summary="运行详情（节点轨迹）")
async def run_detail(
    run_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    run_row = await db.get(WorkflowRun, run_id)
    if not run_row:
        raise NotFoundError("运行记录不存在")
    nodes = (
        await db.execute(
            select(WorkflowNodeRun)
            .where(WorkflowNodeRun.run_id == run_id)
            .order_by(WorkflowNodeRun.order_index.asc())
        )
    ).scalars().all()
    return {
        "run": {
            "id": run_row.id,
            "workflow_id": run_row.workflow_id,
            "conversation_id": run_row.conversation_id,
            "end_user_id": run_row.end_user_id or "anonymous",
            "workflow_version": run_row.workflow_version,
            "source": run_row.source,
            "status": run_row.status,
            "inputs": run_row.inputs,
            "outputs": run_row.outputs,
            "error": run_row.error,
            "duration_ms": run_row.duration_ms,
            "prompt_tokens": run_row.prompt_tokens or 0,
            "completion_tokens": run_row.completion_tokens or 0,
            "total_tokens": run_row.total_tokens,
            "started_at": run_row.started_at,
            "finished_at": run_row.finished_at,
            "created_at": run_row.created_at,
        },
        "nodes": [
            {
                "node_id": n.node_id,
                "node_type": n.node_type,
                "title": n.title,
                "status": n.status,
                "inputs": n.inputs,
                "outputs": n.outputs,
                "error": n.error,
                "duration_ms": n.duration_ms,
            }
            for n in nodes
        ],
    }
