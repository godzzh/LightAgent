"""工作流服务：执行、事件持久化。"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, AsyncIterator, Optional

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.engines.nodes import NodeContext
from app.engines.workflow_engine import WorkflowEngine
from app.models.base import utcnow
from app.models.workflow import Workflow, WorkflowNodeRun, WorkflowRun
from app.providers.registry import build_provider_for_config, get_model_config
from app.services.knowledge.index import retrieve_segments


async def stream_workflow(
    *,
    workflow_id: str,
    inputs: dict[str, Any],
    query: Optional[str] = None,
    history: Optional[list[dict[str, str]]] = None,
    conversation_id: Optional[str] = None,
    conversation_variables: Optional[dict[str, Any]] = None,
    application_id: Optional[str] = None,
    end_user_id: Optional[str] = None,
    use_published: bool = False,
    source: str = "debug",
    total_timeout: float = 300.0,
) -> AsyncIterator[dict[str, Any]]:
    started = time.perf_counter()
    async with SessionLocal() as db:
        wf = await db.get(Workflow, workflow_id)
        if not wf:
            raise NotFoundError("工作流不存在")
        if use_published and wf.status != "published":
            raise ForbiddenError("工作流尚未发布")

        active_graph = (wf.published_graph if wf.published_graph else (wf.graph or {})) if use_published else (wf.graph or {})
        engine = WorkflowEngine(active_graph)
        merged_inputs = dict(inputs or {})
        effective_query = query if query is not None else str(merged_inputs.get("query") or "")
        if effective_query and "query" not in merged_inputs:
            merged_inputs["query"] = effective_query

        resolved_end_user = (end_user_id or "").strip() or "anonymous"
        run = WorkflowRun(
            workflow_id=wf.id,
            application_id=application_id,
            conversation_id=conversation_id,
            end_user_id=resolved_end_user,
            workflow_version=wf.version,
            status="running",
            inputs=merged_inputs,
            started_at=utcnow(),
            source=source,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)

        yield {"event": "run_started", "data": {"run_id": run.id, "workflow_id": wf.id, "mode": wf.mode}}
        yield {"event": "graph_loaded", "data": {"node_count": len(engine.nodes)}}

        async def get_provider(model_config_id: Optional[str]):
            async with SessionLocal() as node_db:
                cfg = await get_model_config(node_db, model_config_id)
                provider = await build_provider_for_config(node_db, cfg)
                return provider, cfg

        async def retrieve(dataset_ids: list[str], q: str, top_k: int, threshold: float):
            async with SessionLocal() as node_db:
                return await retrieve_segments(node_db, dataset_ids, q, top_k, threshold)

        env_map: dict[str, Any] = {}
        for item in wf.environment_variables or []:
            if isinstance(item, dict) and item.get("name"):
                env_map[item["name"]] = item.get("value", "")

        conv_map: dict[str, Any] = {}
        for item in wf.conversation_variables or []:
            if isinstance(item, dict) and item.get("name"):
                conv_map[item["name"]] = item.get("value", "")
        if conversation_variables:
            conv_map.update(conversation_variables)

        sys_map: dict[str, Any] = {
            "query": effective_query,
            "conversation_id": conversation_id or uuid.uuid4().hex,
            "dialogue_count": (len(history or []) // 2) + 1,
            "user_id": resolved_end_user if end_user_id else "current_user",
        }

        ctx = NodeContext(
            db=None,
            variables={"sys": sys_map, "env": env_map, "conv": conv_map},
            get_provider=get_provider,
            retrieve=retrieve,
            run_inputs=merged_inputs,
            history=list(history or []),
            mode=wf.mode or "workflow",
        )

        # 使用事件队列实时转发 node_token 与引擎主事件
        queue: asyncio.Queue[Optional[dict[str, Any]]] = asyncio.Queue()

        async def emit(event: str, data: dict) -> None:
            await queue.put({"event": event, "data": data})

        ctx.emit = emit

        async def producer() -> None:
            try:
                async for ev in engine.stream(merged_inputs, ctx, total_timeout=total_timeout):
                    await queue.put(ev)
            except Exception as exc:  # noqa: BLE001
                logger.exception("workflow run failed")
                await queue.put({"event": "run_error", "data": {"message": str(exc)}})
            finally:
                await queue.put(None)

        task = asyncio.create_task(producer())

        node_row_map: dict[str, WorkflowNodeRun] = {}
        error_msg = ""
        outputs: dict[str, Any] = {}
        usage: dict[str, Any] = {}
        try:
            while True:
                ev = await queue.get()
                if ev is None:
                    break
                etype = ev["event"]
                data = ev["data"]

                if etype == "run_started":
                    yield {"event": "run_planned", "data": {**data, "run_id": run.id}}
                    continue

                if etype == "node_started":
                    node_inputs = data.get("inputs")
                    if node_inputs is None and data.get("node_type") == "start":
                        node_inputs = merged_inputs
                    row = WorkflowNodeRun(
                        run_id=run.id,
                        node_id=data["node_id"],
                        node_type=data.get("node_type", ""),
                        title=data.get("title", ""),
                        status="running",
                        inputs=node_inputs or {},
                        order_index=len(node_row_map),
                    )
                    db.add(row)
                    await db.commit()
                    node_row_map[data["node_id"]] = row
                elif etype in ("node_completed", "node_failed"):
                    row = node_row_map.get(data.get("node_id", ""))
                    if row:
                        row.status = "succeeded" if etype == "node_completed" else "failed"
                        row.outputs = data.get("outputs") or {}
                        row.error = data.get("error") or ""
                        row.duration_ms = int(data.get("duration_ms") or 0)
                        row.logs = [{"event": etype, "at": utcnow().isoformat()}]
                        await db.commit()
                elif etype == "run_completed":
                    outputs = data.get("outputs") or {}
                    usage = data.get("usage") or {}
                    yield {
                        "event": "run_completed",
                        "data": {**data, "run_id": run.id, "conversation_variables": ctx.variables.get("conv", {})},
                    }
                    continue
                elif etype == "run_error":
                    error_msg = data.get("message", "执行失败")

                yield ev
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        duration_ms = int((time.perf_counter() - started) * 1000)
        run.status = "failed" if error_msg else "succeeded"
        run.outputs = outputs
        run.error = error_msg[:2000]
        run.finished_at = utcnow()
        run.duration_ms = duration_ms
        run.prompt_tokens = int((usage or {}).get("prompt_tokens") or 0)
        run.completion_tokens = int((usage or {}).get("completion_tokens") or 0)
        run.total_tokens = int((usage or {}).get("total_tokens") or 0)
        wf.run_count = (wf.run_count or 0) + 1
        await db.commit()

        if error_msg:
            yield {"event": "run_failed", "data": {"run_id": run.id, "message": error_msg}}


async def run_workflow(
    *,
    workflow_id: str,
    inputs: dict[str, Any],
    query: Optional[str] = None,
    history: Optional[list[dict[str, str]]] = None,
    conversation_id: Optional[str] = None,
    conversation_variables: Optional[dict[str, Any]] = None,
    application_id: Optional[str] = None,
    end_user_id: Optional[str] = None,
    use_published: bool = False,
    source: str = "api",
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    async for ev in stream_workflow(
        workflow_id=workflow_id,
        inputs=inputs,
        query=query,
        history=history,
        conversation_id=conversation_id,
        conversation_variables=conversation_variables,
        application_id=application_id,
        end_user_id=end_user_id,
        use_published=use_published,
        source=source,
    ):
        if ev["event"] == "run_completed":
            result = ev["data"]
        elif ev["event"] == "run_error":
            raise AppError(ev["data"].get("message", "工作流执行失败"))
    if not result:
        raise AppError("工作流未产生输出")
    return result
