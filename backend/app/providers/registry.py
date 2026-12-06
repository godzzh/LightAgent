"""Provider 工厂：根据数据库中的模型配置构造统一 Provider 实例。"""
from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.exceptions import AppError, NotFoundError
from app.models.model_provider import ModelConfig, ModelProvider
from app.providers.base import BaseLLMProvider
from app.providers.deepseek import DeepSeekProvider
from app.providers.openai_compatible import OpenAICompatibleProvider

PROVIDER_CLASSES: dict[str, type[BaseLLMProvider]] = {
    "deepseek": DeepSeekProvider,
    "openai": OpenAICompatibleProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "qwen": OpenAICompatibleProvider,
    "moonshot": OpenAICompatibleProvider,
    "zhipu": OpenAICompatibleProvider,
    "siliconflow": OpenAICompatibleProvider,
    "ollama": OpenAICompatibleProvider,
    "openrouter": OpenAICompatibleProvider,
}

# Dify 风格供应商预设与推荐模型目录
PROVIDER_PRESETS: list[dict[str, Any]] = [
    {
        "type": "deepseek",
        "name": "DeepSeek",
        "organization": "deepseek",
        "description": "DeepSeek 大语言模型与推理模型（DeepSeek-V3 / R1），原生 OpenAI 兼容协议。",
        "base_url": "https://api.deepseek.com/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://platform.deepseek.com/api_keys",
        "supported_model_types": ["llm"],
        "recommended_models": [
            {
                "model_name": "deepseek-chat",
                "display_name": "DeepSeek-V3",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 65536,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call", "structured-output"],
            },
            {
                "model_name": "deepseek-reasoner",
                "display_name": "DeepSeek-R1",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 65536,
                "max_tokens": 32768,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["reasoning"],
            },
        ],
    },
    {
        "type": "openai",
        "name": "OpenAI",
        "organization": "openai",
        "description": "OpenAI 全系列模型，覆盖 GPT-4o、o3-mini、Embedding 与语音合成/识别。",
        "base_url": "https://api.openai.com/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://platform.openai.com/api-keys",
        "supported_model_types": ["llm", "embedding", "speech2text", "tts"],
        "recommended_models": [
            {
                "model_name": "gpt-4o",
                "display_name": "GPT-4o",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 16384,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["vision", "tool-call", "structured-output"],
            },
            {
                "model_name": "gpt-4o-mini",
                "display_name": "GPT-4o mini",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 16384,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["vision", "tool-call"],
            },
            {
                "model_name": "o3-mini",
                "display_name": "o3-mini",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 200000,
                "max_tokens": 100000,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["reasoning", "tool-call"],
            },
            {
                "model_name": "text-embedding-3-large",
                "display_name": "text-embedding-3-large",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
            {
                "model_name": "text-embedding-3-small",
                "display_name": "text-embedding-3-small",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
            {
                "model_name": "whisper-1",
                "display_name": "whisper-1",
                "model_type": "speech2text",
                "mode": "",
                "context_window": 4096,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
            {
                "model_name": "tts-1",
                "display_name": "tts-1",
                "model_type": "tts",
                "mode": "",
                "context_window": 4096,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
        ],
    },
    {
        "type": "qwen",
        "name": "通义千问",
        "organization": "aliyun",
        "description": "阿里云百炼 / DashScope OpenAI 兼容接口，支持 Qwen 系列与文本向量模型。",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://bailian.console.aliyun.com/",
        "supported_model_types": ["llm", "embedding", "rerank"],
        "recommended_models": [
            {
                "model_name": "qwen-plus",
                "display_name": "Qwen-Plus",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "qwen-max",
                "display_name": "Qwen-Max",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 32768,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call", "structured-output"],
            },
            {
                "model_name": "qwen-turbo",
                "display_name": "Qwen-Turbo",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "qwq-plus",
                "display_name": "QwQ-Plus",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 16384,
                "supports_tool_call": False,
                "supports_streaming": True,
                "features": ["reasoning"],
            },
            {
                "model_name": "text-embedding-v3",
                "display_name": "text-embedding-v3",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
        ],
    },
    {
        "type": "zhipu",
        "name": "智谱 AI",
        "organization": "zhipuai",
        "description": "智谱开放平台 GLM 系列大模型与 Embedding-3 向量服务。",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "supported_model_types": ["llm", "embedding"],
        "recommended_models": [
            {
                "model_name": "glm-4-plus",
                "display_name": "GLM-4-Plus",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 4096,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "glm-4-flash",
                "display_name": "GLM-4-Flash",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 4096,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "embedding-3",
                "display_name": "Embedding-3",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
        ],
    },
    {
        "type": "moonshot",
        "name": "Moonshot (Kimi)",
        "organization": "moonshot",
        "description": "月之暗面 Kimi 长上下文大语言模型。",
        "base_url": "https://api.moonshot.cn/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://platform.moonshot.cn/console/api-keys",
        "supported_model_types": ["llm"],
        "recommended_models": [
            {
                "model_name": "moonshot-v1-32k",
                "display_name": "Moonshot V1 32K",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 32768,
                "max_tokens": 4096,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "moonshot-v1-128k",
                "display_name": "Moonshot V1 128K",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
        ],
    },
    {
        "type": "siliconflow",
        "name": "硅基流动",
        "organization": "siliconflow",
        "description": "一站式开源大模型推理云，聚合 DeepSeek、Qwen、BGE Embedding 与 Rerank。",
        "base_url": "https://api.siliconflow.cn/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://cloud.siliconflow.cn/account/ak",
        "supported_model_types": ["llm", "embedding", "rerank"],
        "recommended_models": [
            {
                "model_name": "deepseek-ai/DeepSeek-V3",
                "display_name": "DeepSeek-V3 (SiliconFlow)",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 65536,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "deepseek-ai/DeepSeek-R1",
                "display_name": "DeepSeek-R1 (SiliconFlow)",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 65536,
                "max_tokens": 16384,
                "supports_tool_call": False,
                "supports_streaming": True,
                "features": ["reasoning"],
            },
            {
                "model_name": "BAAI/bge-m3",
                "display_name": "BAAI/bge-m3",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
            {
                "model_name": "BAAI/bge-reranker-v2-m3",
                "display_name": "BAAI/bge-reranker-v2-m3",
                "model_type": "rerank",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
        ],
    },
    {
        "type": "ollama",
        "name": "Ollama",
        "organization": "ollama",
        "description": "在本地私有运行 Llama、Qwen、DeepSeek 与 Nomic Embedding 模型，无需 API Key。",
        "base_url": "http://localhost:11434/v1",
        "api_key_required": False,
        "allow_multiple": False,
        "help_url": "https://ollama.com/library",
        "supported_model_types": ["llm", "embedding"],
        "recommended_models": [
            {
                "model_name": "qwen2.5:7b",
                "display_name": "Qwen2.5 7B",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 32768,
                "max_tokens": 4096,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["tool-call"],
            },
            {
                "model_name": "deepseek-r1:8b",
                "display_name": "DeepSeek-R1 8B",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 32768,
                "max_tokens": 8192,
                "supports_tool_call": False,
                "supports_streaming": True,
                "features": ["reasoning"],
            },
            {
                "model_name": "nomic-embed-text",
                "display_name": "nomic-embed-text",
                "model_type": "embedding",
                "mode": "",
                "context_window": 8192,
                "max_tokens": 2048,
                "supports_tool_call": False,
                "supports_streaming": False,
                "features": [],
            },
        ],
    },
    {
        "type": "openrouter",
        "name": "OpenRouter",
        "organization": "openrouter",
        "description": "统一路由 Claude、GPT-4o、Gemini、DeepSeek 等全球顶级模型的聚合网关。",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_required": True,
        "allow_multiple": False,
        "help_url": "https://openrouter.ai/keys",
        "supported_model_types": ["llm"],
        "recommended_models": [
            {
                "model_name": "anthropic/claude-3.7-sonnet",
                "display_name": "Claude 3.7 Sonnet",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 200000,
                "max_tokens": 8192,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["vision", "tool-call", "reasoning"],
            },
            {
                "model_name": "openai/gpt-4o",
                "display_name": "GPT-4o (OpenRouter)",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 131072,
                "max_tokens": 16384,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["vision", "tool-call"],
            },
            {
                "model_name": "google/gemini-2.5-pro",
                "display_name": "Gemini 2.5 Pro",
                "model_type": "llm",
                "mode": "chat",
                "context_window": 1048576,
                "max_tokens": 65536,
                "supports_tool_call": True,
                "supports_streaming": True,
                "features": ["vision", "tool-call", "reasoning"],
            },
        ],
    },
    {
        "type": "openai_compatible",
        "name": "OpenAI 兼容接口",
        "organization": "custom",
        "description": "接入任意遵循 OpenAI Chat/Embeddings 协议的自建网关（vLLM / OneAPI / LiteLLM 等）。",
        "base_url": "",
        "api_key_required": True,
        "allow_multiple": True,
        "help_url": "",
        "supported_model_types": ["llm", "embedding", "rerank", "speech2text", "tts"],
        "recommended_models": [],
    },
]

_PRESET_MAP: dict[str, dict[str, Any]] = {item["type"]: item for item in PROVIDER_PRESETS}


def get_provider_preset(provider_type: str) -> dict[str, Any]:
    return _PRESET_MAP.get(provider_type) or _PRESET_MAP["openai_compatible"]


def build_provider(provider: ModelProvider) -> BaseLLMProvider:
    cls = PROVIDER_CLASSES.get(provider.provider_type, OpenAICompatibleProvider)
    return cls(
        base_url=provider.base_url or getattr(cls, "default_base_url", ""),
        api_key=decrypt_secret(provider.api_key_encrypted),
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=settings.LLM_MAX_RETRIES,
    )


async def get_model_config(
    db: AsyncSession, model_config_id: Optional[str], model_type: str = "llm"
) -> ModelConfig:
    """取模型配置；未指定时按模型类型回退到已启用的默认模型。"""
    if model_config_id:
        cfg = await db.get(ModelConfig, model_config_id)
        if not cfg:
            raise NotFoundError("模型配置不存在")
        return cfg

    stmt = (
        select(ModelConfig)
        .join(ModelProvider, ModelProvider.id == ModelConfig.provider_id)
        .where(
            ModelConfig.enabled.is_(True),
            ModelProvider.enabled.is_(True),
            ModelConfig.model_type == model_type,
        )
        .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at.asc())
        .limit(1)
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        raise AppError(f"尚未配置可用的 {model_type} 模型，请先到「模型管理」添加模型")
    return cfg


async def build_provider_for_config(
    db: AsyncSession, model_config: ModelConfig
) -> BaseLLMProvider:
    provider = await db.get(ModelProvider, model_config.provider_id)
    if not provider:
        raise NotFoundError("模型供应商不存在")
    if not provider.enabled:
        raise AppError("模型供应商已被禁用")
    return build_provider(provider)
