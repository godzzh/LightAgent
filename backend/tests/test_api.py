"""API 集成测试：登录、健康检查、应用 CRUD、统一响应结构。"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tempfile.gettempdir()}/lightagent_api_test.db"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def token(client):
    res = client.post("/api/v1/auth/login", json={"account": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["code"] == 0
    return body["data"]["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_login_wrong_password(client):
    res = client.post("/api/v1/auth/login", json={"account": "admin", "password": "bad"})
    assert res.status_code == 401
    assert res.json()["code"] == 40100


def test_requires_auth(client):
    res = client.get("/api/v1/applications")
    assert res.status_code == 401


def test_application_crud(client, token):
    created = client.post(
        "/api/v1/applications",
        json={"name": "接口测试应用", "app_type": "chat_agent", "template": "blank"},
        headers=auth(token),
    )
    assert created.status_code == 200, created.text
    app_id = created.json()["data"]["id"]

    listed = client.get("/api/v1/applications", headers=auth(token))
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] >= 1

    updated = client.patch(
        f"/api/v1/applications/{app_id}",
        json={"description": "已更新"},
        headers=auth(token),
    )
    assert updated.json()["data"]["description"] == "已更新"

    deleted = client.delete(f"/api/v1/applications/{app_id}", headers=auth(token))
    assert deleted.json()["data"]["ok"] is True


def test_workflow_create_and_validate(client, token):
    wf = client.post("/api/v1/workflows", json={"name": "接口测试流程"}, headers=auth(token))
    assert wf.status_code == 200
    wf_id = wf.json()["data"]["id"]

    check = client.post(f"/api/v1/workflows/{wf_id}/validate", headers=auth(token))
    assert check.json()["data"]["ok"] is True


def test_knowledge_retrieve_without_embedding_returns_fallback(client, token):
    ds = client.post(
        "/api/v1/knowledge/datasets",
        json={"name": "接口测试知识库", "chunk_size": 200, "chunk_overlap": 20},
        headers=auth(token),
    )
    assert ds.status_code == 200
    ds_id = ds.json()["data"]["id"]
    res = client.post(
        "/api/v1/knowledge/retrieve",
        json={"query": "测试", "dataset_ids": [ds_id], "top_k": 3, "threshold": 0.1},
        headers=auth(token),
    )
    assert res.status_code == 200
    assert "results" in res.json()["data"]


def test_dashboard_endpoints_return_data(client, token):
    """回归测试：select(Model.id).scalars() 返回主键值本身，接口不能再取 .id。"""
    for ep in ("overview", "recent", "trend"):
        res = client.get(f"/api/v1/dashboard/{ep}", headers=auth(token))
        assert res.status_code == 200, f"{ep}: {res.text}"

    overview = client.get("/api/v1/dashboard/overview", headers=auth(token)).json()["data"]
    assert {"applications", "published", "datasets", "workflows", "runs", "tokens"} <= set(overview["stats"])

    trend = client.get("/api/v1/dashboard/trend", headers=auth(token)).json()["data"]
    assert len(trend["trend"]) == 7
    assert all("date" in p and "count" in p for p in trend["trend"])


def test_logs_runs_all_types(client, token):
    """回归测试：日志列表三种类型都必须可用（Agent 分支曾误取主键 .id 导致 500）。"""
    for run_type in ("agent", "workflow", "llm"):
        res = client.get(
            f"/api/v1/logs/runs?run_type={run_type}&page=1&page_size=20&keyword=&days=7",
            headers=auth(token),
        )
        assert res.status_code == 200, f"{run_type}: {res.text}"
        data = res.json()["data"]
        assert {"items", "total", "page", "page_size"} <= set(data)

    # 带应用过滤与状态过滤也不能报错
    res = client.get(
        "/api/v1/logs/runs?run_type=workflow&page=1&page_size=20&status=succeeded&days=30",
        headers=auth(token),
    )
    assert res.status_code == 200, res.text


def test_logs_stats(client, token):
    res = client.get("/api/v1/logs/stats?days=7", headers=auth(token))
    assert res.status_code == 200, res.text
    assert {"calls", "failed", "prompt_tokens", "completion_tokens", "avg_latency_ms"} <= set(
        res.json()["data"]
    )


def test_workflow_dual_mode_publish_and_versions(client, token):
    chatflow = client.post(
        "/api/v1/workflows",
        json={"name": "客服对话流", "mode": "chatflow", "icon": "💬", "icon_bg": "#E0F2FE"},
        headers=auth(token),
    )
    assert chatflow.status_code == 200
    cf_data = chatflow.json()["data"]
    assert cf_data["mode"] == "chatflow"
    node_types = [n["type"] for n in cf_data["graph"]["nodes"]]
    assert "start" in node_types and "answer" in node_types

    pub = client.post(f"/api/v1/workflows/{cf_data['id']}/publish", headers=auth(token))
    assert pub.status_code == 200
    assert pub.json()["data"]["status"] == "published"

    vers = client.get(f"/api/v1/workflows/{cf_data['id']}/versions", headers=auth(token))
    assert vers.status_code == 200
    assert len(vers.json()["data"]) >= 1


def test_knowledge_dify_workflow_economy_and_hit_testing(client, token):
    est = client.post(
        "/api/v1/knowledge/estimate-chunks",
        data={
            "text": "第一段：LightAgent 支持对话工作流与编排工作流。\n\n第二段：支持高质量向量索引和经济型关键词索引。",
            "split_strategy": "paragraph",
            "chunk_size": 100,
            "chunk_overlap": 10,
        },
        headers=auth(token),
    )
    assert est.status_code == 200
    assert est.json()["data"]["total"] >= 1

    ds = client.post(
        "/api/v1/knowledge/datasets",
        json={"name": "经济型测试库", "indexing_technique": "economy", "chunk_size": 200},
        headers=auth(token),
    )
    assert ds.status_code == 200
    ds_id = ds.json()["data"]["id"]

    doc_res = client.post(
        f"/api/v1/knowledge/datasets/{ds_id}/documents/text",
        json={"name": "退换货政策", "text": "自签收之日起 7 天内支持无理由退换货服务。"},
        headers=auth(token),
    )
    assert doc_res.status_code == 200
    doc_id = doc_res.json()["data"]["document"]["id"]

    seg_res = client.post(
        f"/api/v1/knowledge/documents/{doc_id}/segments",
        json={"content": "订单退款将在 1-3 个工作日原路退回。", "keywords": ["退款", "工作日"]},
        headers=auth(token),
    )
    assert seg_res.status_code == 200

    hit = client.post(
        "/api/v1/knowledge/retrieve",
        json={
            "query": "退款多久到账",
            "dataset_ids": [ds_id],
            "top_k": 4,
            "threshold": 0.1,
            "search_method": "full_text_search",
            "record_query": True,
        },
        headers=auth(token),
    )
    assert hit.status_code == 200
    assert len(hit.json()["data"]["results"]) >= 1

    qh = client.get(f"/api/v1/knowledge/datasets/{ds_id}/queries", headers=auth(token))
    assert qh.status_code == 200
    assert qh.json()["data"]["total"] >= 1


def test_model_providers_dify_workflow(client, token):
    """测试 Dify 风格模型管理：富预设、免 Key 本地厂商、按类型独立默认模型、批量导入与可用列表。"""
    # 1. 预设元数据
    pr = client.get("/api/v1/models/presets", headers=auth(token))
    assert pr.status_code == 200
    preset_list = pr.json()["data"]
    preset_map = {p["type"]: p for p in preset_list}
    assert {"deepseek", "openai", "ollama", "siliconflow", "openai_compatible"} <= set(preset_map)
    assert len(preset_map["deepseek"]["recommended_models"]) >= 2
    assert preset_map["ollama"]["api_key_required"] is False

    # 2. 创建 DeepSeek 并自动导入推荐模型
    ds = client.post(
        "/api/v1/models/providers",
        json={
            "name": "DeepSeek",
            "provider_type": "deepseek",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "sk-test-deepseek-123456",
            "auto_add_recommended": True,
        },
        headers=auth(token),
    )
    assert ds.status_code == 200
    ds_data = ds.json()["data"]
    ds_id = ds_data["id"]
    assert ds_data["organization"] == "deepseek"
    assert ds_data["credential_status"] == "unverified"
    ds_models = {m["model_name"]: m for m in ds_data["configs"]}
    assert "deepseek-chat" in ds_models
    assert "deepseek-reasoner" in ds_models

    # 将 deepseek-chat 设为默认 LLM
    r_set_llm = client.patch(
        f"/api/v1/models/configs/{ds_models['deepseek-chat']['id']}",
        json={"is_default": True},
        headers=auth(token),
    )
    assert r_set_llm.status_code == 200
    assert r_set_llm.json()["data"]["is_default"] is True

    # 3. 创建免 Key Ollama 并自动导入推荐模型，并设置 embedding 默认不覆盖 llm 默认
    ol = client.post(
        "/api/v1/models/providers",
        json={
            "name": "Ollama 本地",
            "provider_type": "ollama",
            "base_url": "http://localhost:11434/v1",
            "api_key": "",
            "auto_add_recommended": True,
        },
        headers=auth(token),
    )
    assert ol.status_code == 200
    ol_data = ol.json()["data"]
    ol_id = ol_data["id"]
    assert ol_data["api_key_required"] is False
    ol_models = {m["model_name"]: m for m in ol_data["configs"]}
    r_set_emb = client.patch(
        f"/api/v1/models/configs/{ol_models['nomic-embed-text']['id']}",
        json={"is_default": True},
        headers=auth(token),
    )
    assert r_set_emb.status_code == 200
    assert r_set_emb.json()["data"]["is_default"] is True

    # 4. 系统默认模型独立性校验与批量更新
    dm1 = client.get("/api/v1/models/default-models", headers=auth(token))
    assert dm1.status_code == 200
    dm1_data = dm1.json()["data"]
    assert dm1_data["llm"]["model_name"] == "deepseek-chat"
    assert dm1_data["embedding"]["model_name"] == "nomic-embed-text"

    dm2 = client.post(
        "/api/v1/models/default-models",
        json={
            "model_settings": [
                {"model_type": "llm", "model_config_id": ds_models["deepseek-reasoner"]["id"]},
                {"model_type": "embedding", "model_config_id": None},
            ]
        },
        headers=auth(token),
    )
    assert dm2.status_code == 200
    dm2_data = dm2.json()["data"]
    assert dm2_data["llm"]["model_name"] == "deepseek-reasoner"
    assert dm2_data["embedding"] is None

    # 5. 批量导入去重校验（1 个重复 + 1 个新增）
    batch = client.post(
        "/api/v1/models/configs/batch",
        json={
            "provider_id": ds_id,
            "models": [
                {"model_name": "deepseek-chat", "display_name": "DeepSeek-V3", "model_type": "llm"},
                {
                    "model_name": "deepseek-coder",
                    "display_name": "DeepSeek Coder",
                    "model_type": "llm",
                    "mode": "chat",
                    "context_window": 131072,
                    "max_tokens": 16384,
                    "features": ["tool-call"],
                },
            ],
        },
        headers=auth(token),
    )
    assert batch.status_code == 200
    batch_data = batch.json()["data"]
    assert len(batch_data["created"]) == 1
    assert batch_data["created"][0]["model_name"] == "deepseek-coder"
    assert batch_data["skipped"] == ["deepseek-chat"]

    # 6. 编辑模型长输出与能力标签，校验 /available 向下兼容
    coder_id = batch_data["created"][0]["id"]
    upd = client.patch(
        f"/api/v1/models/configs/{coder_id}",
        json={"max_tokens": 65536, "mode": "chat", "features": ["tool-call", "structured-output"]},
        headers=auth(token),
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["max_tokens"] == 65536
    assert upd.json()["data"]["features"] == ["tool-call", "structured-output"]

    av = client.get("/api/v1/models/available", headers=auth(token))
    assert av.status_code == 200
    av_names = {m["model_name"]: m for m in av.json()["data"]}
    assert av_names["deepseek-coder"]["provider_name"] == "DeepSeek"
    assert av_names["deepseek-coder"]["provider_type"] == "deepseek"

    # 清理测试创建的供应商，保持测试数据库可重复运行
    assert client.delete(f"/api/v1/models/providers/{ds_id}", headers=auth(token)).status_code == 200
    assert client.delete(f"/api/v1/models/providers/{ol_id}", headers=auth(token)).status_code == 200

