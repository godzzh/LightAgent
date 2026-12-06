"""工作流节点实现。

每个节点遵循统一接口：validate_config / validate_input / execute / validate_output。
节点通过 NodeContext 访问模型、知识库、工具与事件通道，保持与 API 层解耦。
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationFailedError
from app.engines.safe_eval import safe_eval
from app.engines.variable_resolver import deep_render, render_template, resolve_path
from app.models.model_provider import ModelConfig
from app.providers.base import BaseLLMProvider, ChatMessage, Usage
from app.utils.net import validate_public_url

# 前端节点面板元数据（参考 Dify 节点目录与分类）
NODE_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "start",
        "label": "开始",
        "description": "定义工作流启动时的输入参数与系统变量",
        "icon": "play",
        "color": "#2970FF",
        "category": "core",
        "modes": ["workflow", "chatflow"],
        "outputs": [],
    },
    {
        "type": "llm",
        "label": "LLM",
        "description": "调用大语言模型回答问题或处理自然语言任务",
        "icon": "sparkles",
        "color": "#6172F3",
        "category": "core",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "text", "type": "string"}, {"name": "usage", "type": "object"}],
    },
    {
        "type": "knowledge",
        "label": "知识检索",
        "description": "允许从知识库中查询与用户问题相关的文本内容",
        "icon": "book",
        "color": "#F79009",
        "category": "core",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "documents", "type": "array"}, {"name": "text", "type": "string"}],
    },
    {
        "type": "answer",
        "label": "直接回复",
        "description": "定义一个聊天对话的直接回复内容（支持流式输出）",
        "icon": "message",
        "color": "#F79009",
        "category": "core",
        "modes": ["chatflow", "workflow"],
        "outputs": [{"name": "answer", "type": "string"}],
    },
    {
        "type": "end",
        "label": "结束",
        "description": "定义一个编排工作流的结束类型及结构化输出变量",
        "icon": "flag",
        "color": "#F79009",
        "category": "core",
        "modes": ["workflow"],
        "outputs": [],
    },
    {
        "type": "question_classifier",
        "label": "问题分类器",
        "description": "使用大模型定义问题的分类条件，路由至不同下游分支",
        "icon": "route",
        "color": "#16B364",
        "category": "logic",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "class_name", "type": "string"}, {"name": "class_id", "type": "string"}],
        "branches": ["class_1", "class_2"],
    },
    {
        "type": "condition",
        "label": "条件分支",
        "description": "允许根据 IF / ELIF / ELSE 条件将工作流拆分为多个分支",
        "icon": "git-branch",
        "color": "#06AED4",
        "category": "logic",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "result", "type": "boolean"}, {"name": "branch", "type": "string"}],
        "branches": ["true", "false"],
    },
    {
        "type": "code",
        "label": "代码执行",
        "description": "执行受限表达式转换和计算上游数据（安全沙箱）",
        "icon": "code",
        "color": "#2E90FA",
        "category": "transform",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "result", "type": "any"}],
    },
    {
        "type": "template",
        "label": "模板转换",
        "description": "使用变量模板将多个上游字段拼装为目标文本格式",
        "icon": "fileText",
        "color": "#2E90FA",
        "category": "transform",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "output", "type": "string"}],
    },
    {
        "type": "variable_aggregator",
        "label": "变量聚合器",
        "description": "将多路分支的变量聚合为一个变量，供下游节点统一引用",
        "icon": "gitMerge",
        "color": "#2E90FA",
        "category": "transform",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "output", "type": "any"}],
    },
    {
        "type": "variable",
        "label": "变量赋值",
        "description": "向会话变量或上下文变量写入计算结果",
        "icon": "variable",
        "color": "#2E90FA",
        "category": "transform",
        "modes": ["workflow", "chatflow"],
        "outputs": [{"name": "value", "type": "any"}],
    },
    {
        "type": "http",
        "label": "HTTP 请求",
        "description": "允许通过 HTTP 协议发送服务器请求获取外部数据",
        "icon": "globe",
        "color": "#875BF7",
        "category": "utilities",
        "modes": ["workflow", "chatflow"],
        "outputs": [
            {"name": "status_code", "type": "number"},
            {"name": "body", "type": "object"},
            {"name": "text", "type": "string"},
        ],
    },
]


class NodeExecutionError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass
class NodeContext:
    db: Optional[AsyncSession] = None
    variables: dict[str, Any] = field(default_factory=dict)  # node_id -> outputs
    get_provider: Optional[Callable[[Optional[str]], Awaitable[tuple[BaseLLMProvider, ModelConfig]]]] = None
    retrieve: Optional[Callable[..., Awaitable[list[dict]]]] = None
    emit: Optional[Callable[[str, dict], Awaitable[None]]] = None
    usage: Usage = field(default_factory=Usage)
    run_inputs: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, str]] = field(default_factory=list)
    mode: str = "workflow"
    answer: Optional[str] = None
    end_outputs: Optional[dict[str, Any]] = None
    has_streamed_text: bool = False

    async def send(self, event: str, data: dict) -> None:
        if self.emit:
            await self.emit(event, data)

    def resolve(self, value: Any, *, strict: bool = False) -> Any:
        return deep_render(value, self.variables, strict=strict)


def _require(data: dict, key: str, label: str) -> Any:
    val = data.get(key)
    if val in (None, "", [], {}):
        raise ValidationFailedError(f"{label} 未配置")
    return val


def _safe_resolve_path(context: dict[str, Any], path: str, default: Any = None) -> Any:
    """安全解析变量路径：自动剥离大括号，变量缺失时返回默认值而非抛 KeyError。"""
    cleaned = str(path or "").strip().strip("{}").strip()
    if not cleaned:
        return default
    try:
        return resolve_path(context, cleaned)
    except KeyError:
        return default


# --------------------------------------------------------------------- start
async def run_start(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    params: list[dict] = data.get("params") or []
    outputs: dict[str, Any] = {}
    for p in params:
        name = p.get("name")
        if not name:
            continue
        if name in ctx.run_inputs:
            outputs[name] = ctx.run_inputs[name]
        elif p.get("required") and p.get("default") in (None, ""):
            raise NodeExecutionError(f"缺少必填输入参数: {name}")
        else:
            outputs[name] = p.get("default")
    # 透传未声明的输入（宽松模式，方便调试）
    for k, v in ctx.run_inputs.items():
        outputs.setdefault(k, v)
    # 同步暴露 start 别名，方便 {{start.xxx}} 与 {{start_1.xxx}} 两种引用方式
    ctx.variables["start"] = outputs
    return outputs


# ----------------------------------------------------------------------- llm
async def run_llm(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    if not ctx.get_provider:
        raise NodeExecutionError("模型服务不可用")
    provider, cfg = await ctx.get_provider(data.get("model_config_id"))
    system_prompt = str(ctx.resolve(data.get("system_prompt") or "") or "")
    user_prompt = str(ctx.resolve(data.get("user_prompt") or "") or "")
    context_var = data.get("context_variable") or ""
    if context_var:
        ctx_val = _safe_resolve_path(ctx.variables, str(context_var))
        if ctx_val not in (None, "", [], {}):
            if isinstance(ctx_val, str):
                ctx_text = ctx_val
            elif isinstance(ctx_val, (int, float, bool)):
                ctx_text = str(ctx_val)
            else:
                ctx_text = json.dumps(ctx_val, ensure_ascii=False, default=str)
            system_prompt = f"{system_prompt}\n\n[参考知识上下文]\n{ctx_text}".strip()
    if not user_prompt:
        if ctx.mode == "chatflow" and (ctx.variables.get("sys") or {}).get("query"):
            user_prompt = str(ctx.variables["sys"]["query"])
        else:
            raise ValidationFailedError("大模型节点缺少用户提示词")

    messages: list[ChatMessage] = []
    if system_prompt:
        messages.append(ChatMessage(role="system", content=render_template(system_prompt, ctx.variables)))

    # Chatflow 多轮对话记忆注入
    memory_enabled = data.get("memory_enabled")
    if memory_enabled is None:
        memory_enabled = ctx.mode == "chatflow"
    if memory_enabled and ctx.history:
        window = int(data.get("memory_window") or 10)
        for msg in ctx.history[-window * 2 :]:
            role = msg.get("role")
            content = msg.get("content") or ""
            if role in ("user", "assistant") and content:
                messages.append(ChatMessage(role=role, content=content))

    messages.append(ChatMessage(role="user", content=render_template(user_prompt, ctx.variables)))

    text_parts: list[str] = []
    usage = Usage()
    async for ev in provider.chat_stream(
        cfg.model_name,
        messages,
        temperature=float(data["temperature"] if data.get("temperature") is not None else cfg.temperature),
        top_p=float(data["top_p"] if data.get("top_p") is not None else cfg.top_p),
        max_tokens=int(data["max_tokens"] if data.get("max_tokens") is not None else cfg.max_tokens),
    ):
        if ev["type"] == "token":
            text_parts.append(ev["content"])
            ctx.has_streamed_text = True
            await ctx.send("node_token", {"node_id": node["id"], "node_type": "llm", "content": ev["content"]})
        elif ev["type"] == "reasoning":
            await ctx.send("node_reasoning", {"node_id": node["id"], "node_type": "llm", "content": ev["content"]})
        elif ev["type"] == "usage":
            usage = Usage(**ev["usage"])
    ctx.usage.add(usage)
    text = "".join(text_parts)
    return {
        "text": text,
        "usage": {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        },
    }


# ----------------------------------------------------------------- knowledge
async def run_knowledge(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    dataset_ids: list[str] = data.get("dataset_ids") or []
    if not dataset_ids:
        raise ValidationFailedError("知识检索节点未选择知识库")
    query = ctx.resolve(data.get("query") or "")
    if not query:
        raise ValidationFailedError("知识检索节点缺少检索问题")
    if not ctx.retrieve:
        raise NodeExecutionError("检索服务不可用")
    top_k = int(data.get("top_k", 4))
    threshold = float(data.get("threshold", 0.3))
    docs = await ctx.retrieve(dataset_ids, str(query), top_k, threshold)
    context_text = "\n\n".join(
        f"[{i + 1}] (来源: {d.get('document_name')}) {d.get('content')}" for i, d in enumerate(docs)
    )
    return {"documents": docs, "text": context_text}


# ---------------------------------------------------------------------- http
async def run_http(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    url = ctx.resolve(data.get("url") or "")
    if not url:
        raise ValidationFailedError("HTTP 节点缺少 URL")
    url = validate_public_url(str(url))
    method = str(data.get("method") or "GET").upper()
    headers = ctx.resolve(data.get("headers") or {})
    params = ctx.resolve(data.get("params_obj") or data.get("params") or {})
    body = ctx.resolve(data.get("body"))
    timeout = float(data.get("timeout") or 20)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            resp = await client.request(
                method,
                url,
                params=params or None,
                headers={k: str(v) for k, v in (headers or {}).items()},
                json=body if isinstance(body, (dict, list)) else None,
                content=body if isinstance(body, str) else None,
            )
    except httpx.TimeoutException as exc:
        raise NodeExecutionError(f"HTTP 请求超时({timeout}s)") from exc
    except httpx.HTTPError as exc:
        raise NodeExecutionError(f"HTTP 请求失败: {exc}") from exc

    try:
        parsed = resp.json()
    except Exception:  # noqa: BLE001
        parsed = None
    return {
        "status_code": resp.status_code,
        "body": parsed if parsed is not None else resp.text[:8000],
        "text": resp.text[:8000],
    }


# ---------------------------------------------------------------------- code
async def run_code(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    expression = data.get("expression") or ""
    if not expression:
        raise ValidationFailedError("代码节点缺少表达式")
    # 作用域：开始节点的输入参数以裸变量名暴露（query / n …），
    # 上游节点输出以节点 ID 暴露（llm_1.text / code_1.result）。
    scope: dict[str, Any] = dict(ctx.run_inputs or {})
    for k, v in ctx.variables.items():
        scope[k] = v
    result = safe_eval(expression, scope)
    outputs_key = data.get("output_key") or "result"
    return {outputs_key: result, "result": result}


# ----------------------------------------------------------------- condition
def _compare(left: Any, op: str, right: Any) -> bool:
    def num(v: Any) -> float:
        try:
            return float(v)
        except (TypeError, ValueError):
            raise ValidationFailedError(f"无法将 {v!r} 转换为数字比较") from None

    if op == "eq":
        return str(left) == str(right) if not isinstance(left, (int, float)) else left == right
    if op == "ne":
        return not _compare(left, "eq", right)
    if op == "gt":
        return num(left) > num(right)
    if op == "lt":
        return num(left) < num(right)
    if op == "gte":
        return num(left) >= num(right)
    if op == "lte":
        return num(left) <= num(right)
    if op == "contains":
        return str(right) in str(left)
    if op == "not_contains":
        return str(right) not in str(left)
    if op == "empty":
        return left in (None, "", [], {})
    if op == "not_empty":
        return left not in (None, "", [], {})
    if op == "in":
        return str(left) in str(right)
    raise ValidationFailedError(f"不支持的条件运算符: {op}")


async def run_condition(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    cases = data.get("cases")
    if isinstance(cases, list) and cases:
        for idx, case in enumerate(cases):
            case_id = str(case.get("id") or ("true" if idx == 0 else f"case_{idx + 1}"))
            logical_op = str(case.get("logical_operator") or "and").lower()
            conds = case.get("conditions") or []
            if not conds:
                continue
            results = []
            for cond in conds:
                raw_var = cond.get("variable") or cond.get("left") or ""
                if isinstance(raw_var, str) and raw_var and "{{" not in raw_var:
                    left_val = _safe_resolve_path(ctx.variables, raw_var)
                else:
                    left_val = ctx.resolve(raw_var)
                right_val = ctx.resolve(cond.get("value") if "value" in cond else cond.get("right"))
                op = cond.get("operator") or "eq"
                results.append(_compare(left_val, op, right_val))
            matched = all(results) if logical_op == "and" else any(results)
            if matched:
                return {"result": True, "branch": case_id}
        return {"result": False, "branch": "false"}

    left = ctx.resolve(data.get("left"))
    right = ctx.resolve(data.get("right"))
    op = data.get("operator") or "eq"
    result = _compare(left, op, right)
    return {"result": result, "branch": "true" if result else "false"}


# ------------------------------------------------------- question_classifier
async def run_question_classifier(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    classes: list[dict[str, Any]] = data.get("classes") or []
    if not classes:
        raise ValidationFailedError("问题分类器至少需要配置一个分类")
    query_raw = data.get("query") or "{{sys.query}}"
    query = str(ctx.resolve(query_raw) or "").strip()
    if not query:
        raise ValidationFailedError("问题分类器缺少输入问题")

    if not ctx.get_provider:
        raise NodeExecutionError("模型服务不可用")
    provider, cfg = await ctx.get_provider(data.get("model_config_id"))
    instruction = str(data.get("instruction") or "").strip()
    class_lines = "\n".join(
        f"- id: {c.get('id')} | name: {c.get('name')}" for c in classes
    )
    sys_msg = (
        "你是一个精准的意图分类器。请严格从以下分类中选择最匹配的一项，仅返回 JSON："
        '{"class_id": "<id>", "class_name": "<name>"}\n'
        f"可选分类：\n{class_lines}"
    )
    if instruction:
        sys_msg += f"\n附加指令：{instruction}"

    parts: list[str] = []
    usage = Usage()
    async for ev in provider.chat_stream(
        cfg.model_name,
        [ChatMessage(role="system", content=sys_msg), ChatMessage(role="user", content=query)],
        temperature=0.0,
        max_tokens=200,
    ):
        if ev["type"] == "token":
            parts.append(ev["content"])
        elif ev["type"] == "usage":
            usage = Usage(**ev["usage"])
    ctx.usage.add(usage)
    raw_text = "".join(parts).strip()

    chosen = classes[0]
    try:
        start_idx = raw_text.find("{")
        end_idx = raw_text.rfind("}")
        if start_idx != -1 and end_idx != -1:
            parsed = json.loads(raw_text[start_idx : end_idx + 1])
            cid = str(parsed.get("class_id") or "")
            cname = str(parsed.get("class_name") or "")
            for c in classes:
                if str(c.get("id")) == cid or (cname and str(c.get("name")) == cname):
                    chosen = c
                    break
    except Exception:  # noqa: BLE001
        for c in classes:
            if str(c.get("name") or "") and str(c.get("name")) in raw_text:
                chosen = c
                break

    cid = str(chosen.get("id") or "class_1")
    cname = str(chosen.get("name") or cid)
    return {"class_id": cid, "class_name": cname, "branch": cid}


# ------------------------------------------------------------------ template
async def run_template(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    template_str = str(data.get("template") or "")
    rendered = render_template(template_str, ctx.variables, strict=False, keep_unknown=False)
    return {"output": rendered}


# ------------------------------------------------------- variable_aggregator
async def run_variable_aggregator(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    var_paths: list[str] = data.get("variables") or []
    for path in var_paths:
        val = _safe_resolve_path(ctx.variables, str(path))
        if val not in (None, "", [], {}):
            return {"output": val}
    return {"output": ""}


# ------------------------------------------------------------------ variable
async def run_variable(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    name = data.get("name")
    if not name:
        raise ValidationFailedError("变量赋值节点缺少变量名")
    value = ctx.resolve(data.get("value"))
    ctx.variables.setdefault("__vars__", {})[name] = value
    ctx.variables.setdefault("conv", {})[name] = value
    return {"name": name, "value": value}


# -------------------------------------------------------------------- answer
async def run_answer(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    template = data.get("answer") or ""
    text = render_template(str(template), ctx.variables, strict=False, keep_unknown=False)
    if not text and data.get("value"):
        text = str(ctx.resolve(data.get("value")))
    if text and not ctx.has_streamed_text and ctx.emit is not None:
        chunk_size = 16
        for i in range(0, len(text), chunk_size):
            await ctx.send(
                "node_token",
                {"node_id": node["id"], "node_type": "answer", "content": text[i : i + chunk_size]},
            )
            if i + chunk_size < len(text):
                await asyncio.sleep(0.012)
        ctx.has_streamed_text = True
    ctx.answer = text
    return {"answer": text}


async def run_end(node: dict, ctx: NodeContext) -> dict:
    data = node.get("data") or {}
    output_defs: list[dict[str, Any]] = data.get("outputs") or []
    if output_defs:
        result: dict[str, Any] = {}
        for item in output_defs:
            key = str(item.get("name") or "").strip()
            selector = str(item.get("value_selector") or "").strip()
            if not key:
                continue
            if "{{" in selector:
                result[key] = render_template(selector, ctx.variables, strict=False, keep_unknown=False)
            elif selector:
                result[key] = _safe_resolve_path(ctx.variables, selector, default="")
            else:
                result[key] = ""
        ctx.end_outputs = result
        if not ctx.answer and len(result) == 1:
            only_val = next(iter(result.values()))
            ctx.answer = str(only_val) if only_val is not None else ""
        return result
    return {"output": ctx.answer or ""}


NODE_EXECUTORS: dict[str, Callable[[dict, NodeContext], Awaitable[dict]]] = {
    "start": run_start,
    "llm": run_llm,
    "knowledge": run_knowledge,
    "http": run_http,
    "code": run_code,
    "condition": run_condition,
    "question_classifier": run_question_classifier,
    "template": run_template,
    "variable_aggregator": run_variable_aggregator,
    "variable": run_variable,
    "answer": run_answer,
    "end": run_end,
}
