"""已发布工作流独立 Web 应用接口（无需后台管理员登录）。"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.response import EnvelopeRoute
from app.models.base import utcnow
from app.models.workflow import Workflow, WorkflowConversation, WorkflowMessage
from app.schemas.knowledge import WebAppConversationUpdateRequest, WebAppRunRequest
from app.services.workflow.service import run_workflow, stream_workflow
from app.utils.sse import sse_response

router = APIRouter(route_class=EnvelopeRoute, prefix="/webapp", tags=["Web 应用"])


def _extract_start_params(graph: Optional[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes = (graph or {}).get("nodes") or []
    start_node = next((n for n in nodes if n.get("type") == "start"), None)
    if not start_node:
        return []
    params = (start_node.get("data") or {}).get("params") or []
    return [p for p in params if isinstance(p, dict) and p.get("name")]


async def _get_published_webapp(site_token: str, db: AsyncSession) -> Workflow:
    wf = (
        await db.execute(select(Workflow).where(Workflow.site_token == site_token))
    ).scalar_one_or_none()
    if not wf:
        raise NotFoundError("Web 应用不存在或链接已失效")
    if wf.status != "published":
        raise ForbiddenError("该工作流尚未发布")
    if wf.site_enabled is False:
        raise ForbiddenError("该 Web 应用入口已停用")
    return wf


def _extract_answer_text(outputs: dict[str, Any], fallback_text: str = "") -> str:
    if fallback_text:
        return fallback_text
    if not isinstance(outputs, dict):
        return str(outputs or "")
    for key in ("answer", "text", "output", "result"):
        val = outputs.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


@router.get("/{site_token}/meta", summary="获取已发布 Web 应用元信息")
async def webapp_meta(site_token: str, db: AsyncSession = Depends(get_db)):
    wf = await _get_published_webapp(site_token, db)
    active_graph = wf.published_graph if wf.published_graph else (wf.graph or {})
    active_features = wf.published_features if wf.published_features is not None else (wf.features or {})
    mode = wf.mode or "workflow"
    return {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description or "",
        "mode": mode,
        "icon": wf.icon or ("💬" if mode == "chatflow" else "⚡"),
        "icon_bg": wf.icon_bg or ("#E0F2FE" if mode == "chatflow" else "#EEF2FF"),
        "version": wf.version,
        "published_at": wf.published_at,
        "site_config": wf.site_config or {},
        "features": active_features,
        "start_params": _extract_start_params(active_graph),
    }


@router.post("/{site_token}/run", summary="运行已发布 Web 应用（支持 SSE 流式与 Chatflow 会话持久化）")
async def webapp_run(
    site_token: str,
    payload: WebAppRunRequest,
    db: AsyncSession = Depends(get_db),
):
    wf = await _get_published_webapp(site_token, db)
    end_user_id = (payload.end_user_id or "guest").strip()[:64] or "guest"
    mode = wf.mode or "workflow"

    if mode != "chatflow":
        if payload.stream:
            return sse_response(
                stream_workflow(
                    workflow_id=wf.id,
                    inputs=payload.inputs,
                    query=payload.query,
                    history=payload.history,
                    conversation_id=payload.conversation_id,
                    conversation_variables=payload.conversation_variables,
                    end_user_id=end_user_id,
                    use_published=True,
                    source="webapp",
                )
            )
        return await run_workflow(
            workflow_id=wf.id,
            inputs=payload.inputs,
            query=payload.query,
            history=payload.history,
            conversation_id=payload.conversation_id,
            conversation_variables=payload.conversation_variables,
            end_user_id=end_user_id,
            use_published=True,
            source="webapp",
        )

    # Chatflow 模式：维护会话与消息持久化
    effective_query = (
        payload.query
        if payload.query is not None
        else str((payload.inputs or {}).get("query") or "")
    ).strip()

    conv: Optional[WorkflowConversation] = None
    if payload.conversation_id:
        conv = await db.get(WorkflowConversation, payload.conversation_id)
        if not conv or conv.workflow_id != wf.id or conv.end_user_id != end_user_id:
            conv = None

    if conv is None:
        title = (effective_query[:32] if effective_query else "新对话") or "新对话"
        conv = WorkflowConversation(
            workflow_id=wf.id,
            end_user_id=end_user_id,
            title=title,
            inputs=dict(payload.inputs or {}),
            conversation_variables=dict(payload.conversation_variables or {}),
            source="webapp",
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

    history = list(payload.history or [])
    if not history:
        prev_msgs = (
            await db.execute(
                select(WorkflowMessage)
                .where(WorkflowMessage.conversation_id == conv.id)
                .order_by(WorkflowMessage.created_at.asc())
            )
        ).scalars().all()
        history = [{"role": m.role, "content": m.content} for m in prev_msgs[-20:] if m.content]

    merged_conv_vars = dict(conv.conversation_variables or {})
    if payload.conversation_variables:
        merged_conv_vars.update(payload.conversation_variables)

    if effective_query:
        db.add(
            WorkflowMessage(
                conversation_id=conv.id,
                role="user",
                content=effective_query,
                meta={"inputs": payload.inputs or {}},
            )
        )
        await db.commit()

    conv_id = conv.id
    conv_title = conv.title

    if payload.stream:
        async def _chat_stream() -> AsyncIterator[dict[str, Any]]:
            streamed_text = ""
            reasoning_text = ""
            answer_node_text = ""
            steps_summary: list[dict[str, Any]] = []
            final_run_id: Optional[str] = None
            final_duration = 0
            final_outputs: dict[str, Any] = {}
            final_usage: dict[str, Any] = {}
            final_conv_vars = dict(merged_conv_vars)
            run_error_msg = ""
            interrupted = False

            try:
                async for ev in stream_workflow(
                    workflow_id=wf.id,
                    inputs=payload.inputs,
                    query=effective_query,
                    history=history,
                    conversation_id=conv_id,
                    conversation_variables=merged_conv_vars,
                    end_user_id=end_user_id,
                    use_published=True,
                    source="webapp",
                ):
                    etype = ev["event"]
                    data = ev["data"] or {}
                    if etype == "run_started":
                        final_run_id = data.get("run_id")
                        yield {
                            "event": "run_started",
                            "data": {**data, "conversation_id": conv_id, "conversation_title": conv_title},
                        }
                        continue
                    if etype == "node_started":
                        steps_summary.append(
                            {
                                "node_id": data.get("node_id"),
                                "node_type": data.get("node_type", ""),
                                "title": data.get("title", ""),
                                "status": "running",
                            }
                        )
                    elif etype == "node_reasoning":
                        reasoning_text += data.get("content") or ""
                    elif etype == "node_token":
                        streamed_text += data.get("content") or ""
                    elif etype == "node_completed":
                        for st in steps_summary:
                            if st["node_id"] == data.get("node_id"):
                                st["status"] = "succeeded"
                                st["duration_ms"] = data.get("duration_ms")
                        if data.get("node_type") == "answer":
                            ans = (data.get("outputs") or {}).get("answer")
                            if isinstance(ans, str) and ans.strip():
                                answer_node_text = ans
                    elif etype == "node_failed":
                        for st in steps_summary:
                            if st["node_id"] == data.get("node_id"):
                                st["status"] = "failed"
                                st["error"] = data.get("error")
                    elif etype == "run_completed":
                        final_run_id = data.get("run_id") or final_run_id
                        final_duration = int(data.get("duration_ms") or 0)
                        final_outputs = data.get("outputs") or {}
                        final_usage = data.get("usage") or {}
                        if isinstance(data.get("conversation_variables"), dict):
                            final_conv_vars = data["conversation_variables"]
                        yield {
                            "event": "run_completed",
                            "data": {
                                **data,
                                "conversation_id": conv_id,
                                "conversation_title": conv_title,
                            },
                        }
                        continue
                    elif etype in ("run_error", "run_failed"):
                        run_error_msg = data.get("message") or "执行失败"
                    yield ev
            except (asyncio.CancelledError, GeneratorExit):
                interrupted = True
                raise
            finally:
                if interrupted and not streamed_text and not reasoning_text:
                    pass
                else:
                    answer_content = answer_node_text or _extract_answer_text(final_outputs, streamed_text)
                    if not answer_content and run_error_msg:
                        answer_content = f"执行出错：{run_error_msg}"

                    msg_meta: dict[str, Any] = {
                        "steps": steps_summary,
                        "duration_ms": final_duration,
                        "usage": final_usage,
                        "error": run_error_msg,
                    }
                    if reasoning_text:
                        msg_meta["reasoning"] = reasoning_text
                    if interrupted:
                        msg_meta["interrupted"] = True

                    try:
                        async with SessionLocal() as save_db:
                            c_row = await save_db.get(WorkflowConversation, conv_id)
                            if c_row:
                                c_row.conversation_variables = final_conv_vars
                                c_row.updated_at = utcnow()
                                save_db.add(
                                    WorkflowMessage(
                                        conversation_id=conv_id,
                                        run_id=final_run_id,
                                        role="assistant",
                                        content=answer_content,
                                        meta=msg_meta,
                                    )
                                )
                                await save_db.commit()
                    except Exception:  # noqa: BLE001
                        pass

        return sse_response(_chat_stream())

    result = await run_workflow(
        workflow_id=wf.id,
        inputs=payload.inputs,
        query=effective_query,
        history=history,
        conversation_id=conv_id,
        conversation_variables=merged_conv_vars,
        end_user_id=end_user_id,
        use_published=True,
        source="webapp",
    )
    answer_content = _extract_answer_text(result.get("outputs") or {}, str(result.get("answer") or ""))
    conv.conversation_variables = result.get("conversation_variables") or merged_conv_vars
    conv.updated_at = utcnow()
    db.add(
        WorkflowMessage(
            conversation_id=conv.id,
            run_id=result.get("run_id"),
            role="assistant",
            content=answer_content,
            meta={"duration_ms": int(result.get("duration_ms") or 0)},
        )
    )
    await db.commit()
    return {**result, "conversation_id": conv.id, "conversation_title": conv.title}


@router.get("/{site_token}/conversations", summary="获取 Web 应用会话列表")
async def list_webapp_conversations(
    site_token: str,
    end_user_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    wf = await _get_published_webapp(site_token, db)
    uid = (end_user_id or "guest").strip()[:64] or "guest"
    rows = (
        await db.execute(
            select(WorkflowConversation)
            .where(
                WorkflowConversation.workflow_id == wf.id,
                WorkflowConversation.end_user_id == uid,
            )
            .order_by(WorkflowConversation.updated_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "inputs": c.inputs or {},
            "conversation_variables": c.conversation_variables or {},
            "created_at": c.created_at,
            "updated_at": c.updated_at,
        }
        for c in rows
    ]


@router.get("/{site_token}/conversations/{conversation_id}/messages", summary="获取会话消息列表")
async def list_webapp_messages(
    site_token: str,
    conversation_id: str,
    end_user_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    wf = await _get_published_webapp(site_token, db)
    uid = (end_user_id or "guest").strip()[:64] or "guest"
    conv = await db.get(WorkflowConversation, conversation_id)
    if not conv or conv.workflow_id != wf.id or conv.end_user_id != uid:
        raise NotFoundError("会话不存在")
    msgs = (
        await db.execute(
            select(WorkflowMessage)
            .where(WorkflowMessage.conversation_id == conv.id)
            .order_by(WorkflowMessage.created_at.asc())
        )
    ).scalars().all()
    return {
        "conversation": {
            "id": conv.id,
            "title": conv.title,
            "inputs": conv.inputs or {},
            "conversation_variables": conv.conversation_variables or {},
        },
        "messages": [
            {
                "id": m.id,
                "run_id": m.run_id,
                "role": m.role,
                "content": m.content,
                "meta": m.meta or {},
                "created_at": m.created_at,
            }
            for m in msgs
        ],
    }


@router.patch("/{site_token}/conversations/{conversation_id}", summary="重命名会话")
async def rename_webapp_conversation(
    site_token: str,
    conversation_id: str,
    payload: WebAppConversationUpdateRequest,
    end_user_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    wf = await _get_published_webapp(site_token, db)
    uid = (end_user_id or "guest").strip()[:64] or "guest"
    conv = await db.get(WorkflowConversation, conversation_id)
    if not conv or conv.workflow_id != wf.id or conv.end_user_id != uid:
        raise NotFoundError("会话不存在")
    conv.title = payload.title.strip()
    await db.commit()
    return {"id": conv.id, "title": conv.title}


@router.delete("/{site_token}/conversations/{conversation_id}", summary="删除会话")
async def delete_webapp_conversation(
    site_token: str,
    conversation_id: str,
    end_user_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    wf = await _get_published_webapp(site_token, db)
    uid = (end_user_id or "guest").strip()[:64] or "guest"
    conv = await db.get(WorkflowConversation, conversation_id)
    if not conv or conv.workflow_id != wf.id or conv.end_user_id != uid:
        raise NotFoundError("会话不存在")
    await db.delete(conv)
    await db.commit()
    return {"ok": True}
