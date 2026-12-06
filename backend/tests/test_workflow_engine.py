"""工作流引擎测试：DAG 校验、变量解析、条件分支、节点失败。"""
from __future__ import annotations

import pytest

from app.engines.nodes import NodeContext
from app.engines.variable_resolver import render_template, resolve_path
from app.engines.workflow_engine import WorkflowEngine
from app.core.exceptions import ValidationFailedError


def graph(nodes, edges):
    return {"nodes": nodes, "edges": edges}


def node(nid, ntype, data=None):
    return {"id": nid, "type": ntype, "data": data or {}, "position": {"x": 0, "y": 0}}


BRANCH_GRAPH = graph(
    [
        node("start_1", "start", {"params": [{"name": "score", "type": "number", "required": True}]}),
        node("cond_1", "condition", {"left": "{{start_1.score}}", "operator": "gt", "right": "60"}),
        node("answer_yes", "answer", {"answer": "及格：{{start_1.score}}"}),
        node("answer_no", "answer", {"answer": "不及格"}),
        node("end_1", "end", {}),
    ],
    [
        {"id": "e1", "source": "start_1", "target": "cond_1"},
        {"id": "e2", "source": "cond_1", "target": "answer_yes", "sourceHandle": "true"},
        {"id": "e3", "source": "cond_1", "target": "answer_no", "sourceHandle": "false"},
        {"id": "e4", "source": "answer_yes", "target": "end_1"},
        {"id": "e5", "source": "answer_no", "target": "end_1"},
    ],
)


async def run_graph(g, inputs):
    ctx = NodeContext(db=None, run_inputs=inputs)
    engine = WorkflowEngine(g)
    return [e async for e in engine.stream(inputs, ctx)]


def test_validate_ok():
    check = WorkflowEngine(BRANCH_GRAPH).validate()
    assert check.ok, check.errors


def test_detect_cycle():
    g = graph(
        [node("start_1", "start"), node("end_1", "end")],
        [
            {"id": "e1", "source": "start_1", "target": "end_1"},
            {"id": "e2", "source": "end_1", "target": "start_1"},
        ],
    )
    check = WorkflowEngine(g).validate()
    assert not check.ok
    assert any("环" in e for e in check.errors)


def test_missing_start_reported():
    g = graph([node("end_1", "end")], [])
    check = WorkflowEngine(g).validate()
    assert not check.ok


async def test_true_branch_only():
    events = await run_graph(BRANCH_GRAPH, {"score": 88})
    completed = [e for e in events if e["event"] == "node_completed"]
    executed = [e["data"]["node_id"] for e in completed]
    assert "answer_yes" in executed
    assert "answer_no" not in executed
    final = next(e for e in events if e["event"] == "run_completed")
    assert final["data"]["outputs"]["answer"] == "及格：88"


async def test_false_branch_only():
    events = await run_graph(BRANCH_GRAPH, {"score": 40})
    executed = [e["data"]["node_id"] for e in events if e["event"] == "node_completed"]
    assert "answer_no" in executed and "answer_yes" not in executed


async def test_missing_required_input_fails():
    events = await run_graph(BRANCH_GRAPH, {})
    assert any(e["event"] == "run_error" for e in events)


def test_variable_resolution():
    ctx = {"start": {"query": "你好"}, "llm_1": {"text": "回答"}, "http_1": {"body": {"items": [{"name": "a"}]}}}
    assert render_template("{{start.query}} -> {{llm_1.text}}", ctx) == "你好 -> 回答"
    assert resolve_path(ctx, "http_1.body.items.0.name") == "a"
    with pytest.raises(KeyError):
        resolve_path(ctx, "nope.value")
    with pytest.raises(ValidationFailedError):
        render_template("{{nope.value}}", ctx, strict=True)


async def test_code_node_expression():
    g = graph(
        [
            node("start_1", "start", {"params": [{"name": "n", "type": "number", "required": True}]}),
            node("code_1", "code", {"expression": "n * 2", "output_key": "doubled"}),
            node("answer_1", "answer", {"answer": "结果 {{code_1.doubled}}"}),
            node("end_1", "end", {}),
        ],
        [
            {"id": "e1", "source": "start_1", "target": "code_1"},
            {"id": "e2", "source": "code_1", "target": "answer_1"},
            {"id": "e3", "source": "answer_1", "target": "end_1"},
        ],
    )
    events = await run_graph(g, {"n": 21})
    final = next(e for e in events if e["event"] == "run_completed")
    assert final["data"]["outputs"]["answer"] == "结果 42"


async def test_llm_node_context_variable_and_none_params():
    from types import SimpleNamespace
    from app.engines.nodes import run_llm

    captured: dict = {}

    class _MockProvider:
        async def chat_stream(self, model, messages, *, temperature=0.7, top_p=1.0, max_tokens=2048, tools=None):
            captured["model"] = model
            captured["messages"] = messages
            captured["temperature"] = temperature
            captured["top_p"] = top_p
            captured["max_tokens"] = max_tokens
            yield {"type": "token", "content": "测试回复"}
            yield {"type": "usage", "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}

    async def get_provider(_model_config_id):
        cfg = SimpleNamespace(model_name="mock-model", temperature=0.5, top_p=0.9, max_tokens=1024)
        return _MockProvider(), cfg

    ctx = NodeContext(
        db=None,
        variables={"sys": {"query": "你好", "conversation_id": "conv-123"}},
        get_provider=get_provider,
        mode="chatflow",
    )
    out = await run_llm(
        node(
            "llm_1",
            "llm",
            {
                "system_prompt": "你是助手",
                "user_prompt": "{{sys.query}}",
                "context_variable": "sys.conversation_id",
                "temperature": None,
            },
        ),
        ctx,
    )
    assert out["text"] == "测试回复"
    assert captured["temperature"] == 0.5
    assert "[参考知识上下文]\nconv-123" in captured["messages"][0].content

    # 缺失的 context_variable 不应抛出 KeyError 或 AttributeError
    captured.clear()
    out2 = await run_llm(
        node(
            "llm_1",
            "llm",
            {
                "system_prompt": "你是助手",
                "user_prompt": "{{sys.query}}",
                "context_variable": "kb_1.text",
            },
        ),
        ctx,
    )
    assert out2["text"] == "测试回复"
    assert "[参考知识上下文]" not in captured["messages"][0].content


async def test_condition_cases_bare_variable_and_missing():
    from app.engines.nodes import run_condition

    ctx = NodeContext(db=None, variables={"start": {"score": 90}})
    res_hit = await run_condition(
        node(
            "cond_1",
            "condition",
            {
                "cases": [
                    {
                        "id": "case_high",
                        "logical_operator": "and",
                        "conditions": [{"variable": "start.score", "operator": "gt", "value": "80"}],
                    }
                ]
            },
        ),
        ctx,
    )
    assert res_hit == {"result": True, "branch": "case_high"}

    res_missing = await run_condition(
        node(
            "cond_2",
            "condition",
            {
                "cases": [
                    {
                        "id": "case_empty",
                        "logical_operator": "and",
                        "conditions": [{"variable": "missing_node.val", "operator": "empty", "value": ""}],
                    }
                ]
            },
        ),
        ctx,
    )
    assert res_missing == {"result": True, "branch": "case_empty"}


async def test_variable_aggregator_skips_missing_branch():
    from app.engines.nodes import run_variable_aggregator

    ctx = NodeContext(db=None, variables={"branch_b": {"text": "来自B分支"}})
    res = await run_variable_aggregator(
        node("agg_1", "variable_aggregator", {"variables": ["{{branch_a.text}}", "branch_b.text"]}),
        ctx,
    )
    assert res == {"output": "来自B分支"}


async def test_end_node_value_selector():
    from app.engines.nodes import run_end

    ctx = NodeContext(db=None, variables={"llm_1": {"text": "最终结果"}})
    res = await run_end(
        node(
            "end_1",
            "end",
            {
                "outputs": [
                    {"name": "answer", "value_selector": "llm_1.text"},
                    {"name": "missing", "value_selector": "none_node.field"},
                ]
            },
        ),
        ctx,
    )
    assert res == {"answer": "最终结果", "missing": ""}


async def test_llm_node_streams_reasoning_and_tokens():
    from types import SimpleNamespace
    from app.engines.nodes import run_llm

    class FakeProvider:
        async def chat_stream(self, model, messages, **kwargs):
            yield {"type": "reasoning", "content": "先思考"}
            yield {"type": "reasoning", "content": "再作答"}
            yield {"type": "token", "content": "你好"}
            yield {"type": "token", "content": "世界"}
            yield {"type": "usage", "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}}

    async def fake_get_provider(_cfg_id):
        cfg = SimpleNamespace(model_name="fake-model", temperature=0.7, top_p=1.0, max_tokens=256)
        return FakeProvider(), cfg

    emitted = []

    async def fake_emit(event, data):
        emitted.append((event, data))

    ctx = NodeContext(db=None, get_provider=fake_get_provider, emit=fake_emit)
    out = await run_llm(node("llm_1", "llm", {"user_prompt": "hi"}), ctx)
    assert out["text"] == "你好世界"
    assert ctx.has_streamed_text is True
    assert [e for e in emitted if e[0] == "node_reasoning"] == [
        ("node_reasoning", {"node_id": "llm_1", "node_type": "llm", "content": "先思考"}),
        ("node_reasoning", {"node_id": "llm_1", "node_type": "llm", "content": "再作答"}),
    ]
    assert [e for e in emitted if e[0] == "node_token"] == [
        ("node_token", {"node_id": "llm_1", "node_type": "llm", "content": "你好"}),
        ("node_token", {"node_id": "llm_1", "node_type": "llm", "content": "世界"}),
    ]


async def test_answer_node_streams_chunks_when_no_prior_llm_tokens():
    from app.engines.nodes import run_answer

    emitted = []

    async def fake_emit(event, data):
        emitted.append((event, data))

    long_text = "这是一段由纯模板或知识检索直接生成的较长回复内容，用于验证自动分片流式推送。"
    ctx = NodeContext(db=None, emit=fake_emit, variables={"start": {"q": "test"}})
    res = await run_answer(node("ans_1", "answer", {"answer": long_text}), ctx)
    assert res == {"answer": long_text}
    assert ctx.has_streamed_text is True
    token_events = [e for e in emitted if e[0] == "node_token"]
    assert len(token_events) > 1
    assert all(e[1]["node_type"] == "answer" for e in token_events)
    assert "".join(e[1]["content"] for e in token_events) == long_text
