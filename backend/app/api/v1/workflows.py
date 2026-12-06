"""工作流接口：图管理、校验、运行（SSE）、运行记录。"""
from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import Pagination, get_current_user, paginate
from app.core.exceptions import AppError, NotFoundError, ValidationFailedError
from app.core.response import EnvelopeRoute
from app.engines.nodes import NODE_DEFINITIONS, NODE_EXECUTORS, NodeContext
from app.engines.workflow_engine import WorkflowEngine
from app.models.base import utcnow
from app.models.user import User
from app.models.workflow import Workflow, WorkflowNodeRun, WorkflowRun, WorkflowVersion
from app.providers.registry import build_provider_for_config, get_model_config
from app.schemas.knowledge import (
    WorkflowCreate,
    WorkflowRunRequest,
    WorkflowSingleNodeRunRequest,
    WorkflowUpdate,
)
from app.services.knowledge.index import retrieve_segments
from app.services.workflow.service import run_workflow, stream_workflow
from app.utils.sse import sse_response

router = APIRouter(route_class=EnvelopeRoute, prefix="/workflows", tags=["工作流"])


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
    return {
        "id": w.id,
        "name": w.name,
        "description": w.description,
        "mode": w.mode or "workflow",
        "icon": w.icon or ("💬" if w.mode == "chatflow" else "⚡"),
        "icon_bg": w.icon_bg or ("#E0F2FE" if w.mode == "chatflow" else "#EEF2FF"),
        "graph": w.graph or {},
        "features": w.features or {},
        "environment_variables": w.environment_variables or [],
        "conversation_variables": w.conversation_variables or [],
        "version": w.version,
        "status": w.status,
        "published_at": w.published_at,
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
    note: str = "发布更新",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    wf = await db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("工作流不存在")
    check = WorkflowEngine(wf.graph or {}).validate()
    if not check.ok:
        raise ValidationFailedError("；".join(check.errors))
    wf.status = "published"
    wf.published_at = utcnow()
    wf.version = (wf.version or 1) + 1
    db.add(WorkflowVersion(workflow_id=wf.id, version=wf.version, graph=wf.graph or {}, note=note or "发布更新"))
    await db.commit()
    await db.refresh(wf)
    return _wf_out(wf)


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
    outputs = await NODE_EXECUTORS[ntype](target, ctx)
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
    p: Pagination = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    total = (
        await db.execute(select(func.count(WorkflowRun.id)).where(WorkflowRun.workflow_id == workflow_id))
    ).scalar_one()
    rows = (
        await db.execute(
            select(WorkflowRun)
            .where(WorkflowRun.workflow_id == workflow_id)
            .order_by(WorkflowRun.created_at.desc())
            .offset(p.offset)
            .limit(p.page_size)
        )
    ).scalars().all()
    return paginate(
        [
            {
                "id": r.id,
                "status": r.status,
                "inputs": r.inputs,
                "outputs": r.outputs,
                "error": r.error,
                "duration_ms": r.duration_ms,
                "total_tokens": r.total_tokens,
                "source": r.source,
                "created_at": r.created_at,
            }
            for r in rows
        ],
        int(total),
        p,
    )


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
            "status": run_row.status,
            "inputs": run_row.inputs,
            "outputs": run_row.outputs,
            "error": run_row.error,
            "duration_ms": run_row.duration_ms,
            "total_tokens": run_row.total_tokens,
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
