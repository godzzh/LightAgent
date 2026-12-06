"""模型管理接口：供应商 CRUD、模型配置 CRUD、系统默认模型、批量导入与连接测试。"""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.core.response import EnvelopeRoute
from app.models.model_provider import ModelConfig, ModelProvider
from app.models.user import User
from app.providers.registry import (
    PROVIDER_CLASSES,
    PROVIDER_PRESETS,
    get_provider_preset,
)
from app.schemas.model import (
    DefaultModelsUpdateRequest,
    ModelConfigBatchCreate,
    ModelConfigCreate,
    ModelConfigUpdate,
    ProviderCreate,
    ProviderUpdate,
    TestConnectionRequest,
)

router = APIRouter(route_class=EnvelopeRoute, prefix="/models", tags=["模型管理"])

SYSTEM_MODEL_TYPES: tuple[str, ...] = ("llm", "embedding", "rerank", "speech2text", "tts")
_TYPE_ORDER = {t: idx for idx, t in enumerate(SYSTEM_MODEL_TYPES)}


def _default_features_for(c: ModelConfig) -> list[str]:
    if c.features is not None:
        return list(c.features)
    if c.model_type == "llm" and c.supports_tool_call:
        return ["tool-call"]
    return []


def _config_out(c: ModelConfig, provider: Optional[ModelProvider] = None) -> dict:
    data = {
        "id": c.id,
        "provider_id": c.provider_id,
        "display_name": c.display_name,
        "model_name": c.model_name,
        "model_type": c.model_type,
        "mode": c.mode if c.mode is not None else ("chat" if c.model_type == "llm" else ""),
        "features": _default_features_for(c),
        "temperature": c.temperature,
        "top_p": c.top_p,
        "max_tokens": c.max_tokens,
        "context_window": c.context_window,
        "supports_streaming": c.supports_streaming,
        "supports_tool_call": c.supports_tool_call,
        "is_default": c.is_default,
        "enabled": c.enabled,
        "remark": c.remark,
        "created_at": c.created_at,
    }
    if provider is not None:
        data["provider_name"] = provider.name
        data["provider_type"] = provider.provider_type
    return data


def _provider_out(p: ModelProvider, with_configs: bool = False) -> dict:
    preset = get_provider_preset(p.provider_type)
    configs = list(p.configs or [])
    configs.sort(key=lambda c: (_TYPE_ORDER.get(c.model_type, 99), (c.display_name or "").lower()))

    supported_types: list[str] = []
    for t in [*(preset.get("supported_model_types") or ["llm"]), *(c.model_type for c in configs)]:
        if t and t not in supported_types:
            supported_types.append(t)

    data = {
        "id": p.id,
        "name": p.name,
        "provider_type": p.provider_type,
        "base_url": p.base_url,
        "api_key_masked": mask_secret(p.api_key_encrypted),
        "has_api_key": bool(p.api_key_encrypted),
        "enabled": p.enabled,
        "is_default": p.is_default,
        "remark": p.remark,
        "description": p.description or preset.get("description", ""),
        "credential_status": p.credential_status or "unverified",
        "last_error": p.last_error or "",
        "organization": preset.get("organization", "custom"),
        "api_key_required": bool(preset.get("api_key_required", True)),
        "supported_model_types": supported_types,
        "help_url": preset.get("help_url", ""),
        "created_at": p.created_at,
    }
    if with_configs:
        data["configs"] = [_config_out(c, p) for c in configs]
    return data


async def _load_provider_with_configs(db: AsyncSession, provider_id: str) -> ModelProvider:
    stmt = (
        select(ModelProvider)
        .options(selectinload(ModelProvider.configs))
        .where(ModelProvider.id == provider_id)
    )
    provider = (await db.execute(stmt)).scalar_one_or_none()
    if not provider:
        raise NotFoundError("供应商不存在")
    return provider


async def _has_default_for_type(db: AsyncSession, model_type: str) -> bool:
    stmt = (
        select(ModelConfig.id)
        .where(ModelConfig.model_type == model_type, ModelConfig.is_default.is_(True))
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none() is not None


async def _clear_default_for_type(db: AsyncSession, model_type: str, exclude_id: Optional[str] = None) -> None:
    rows = (
        await db.execute(select(ModelConfig).where(ModelConfig.model_type == model_type))
    ).scalars().all()
    for row in rows:
        row.is_default = row.id == exclude_id if exclude_id else False


async def _collect_default_models(db: AsyncSession) -> dict[str, Optional[dict]]:
    rows = (
        await db.execute(
            select(ModelConfig, ModelProvider)
            .join(ModelProvider, ModelProvider.id == ModelConfig.provider_id)
            .where(
                ModelConfig.is_default.is_(True),
                ModelConfig.enabled.is_(True),
                ModelProvider.enabled.is_(True),
            )
            .order_by(ModelConfig.created_at.asc())
        )
    ).all()
    result: dict[str, Optional[dict]] = {t: None for t in SYSTEM_MODEL_TYPES}
    for cfg, provider in rows:
        if cfg.model_type in result and result[cfg.model_type] is None:
            result[cfg.model_type] = {
                "id": cfg.id,
                "provider_id": cfg.provider_id,
                "provider_name": provider.name,
                "provider_type": provider.provider_type,
                "display_name": cfg.display_name,
                "model_name": cfg.model_name,
                "model_type": cfg.model_type,
                "context_window": cfg.context_window,
                "mode": cfg.mode or ("chat" if cfg.model_type == "llm" else ""),
                "features": _default_features_for(cfg),
            }
    return result


# ------------------------------------------------------------------ presets
@router.get("/presets", summary="供应商预设")
async def presets(user: User = Depends(get_current_user)):
    return PROVIDER_PRESETS


# ---------------------------------------------------------------- providers
@router.get("/providers", summary="供应商列表")
async def list_providers(
    with_configs: bool = True,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ModelProvider)
        .options(selectinload(ModelProvider.configs))
        .order_by(ModelProvider.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [_provider_out(p, with_configs) for p in rows]


@router.post("/providers", summary="新增供应商")
async def create_provider(
    payload: ProviderCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    if payload.provider_type not in PROVIDER_CLASSES:
        raise ValidationFailedError(f"不支持的供应商类型: {payload.provider_type}")
    preset = get_provider_preset(payload.provider_type)
    provider = ModelProvider(
        name=payload.name,
        provider_type=payload.provider_type,
        base_url=payload.base_url or preset.get("base_url", ""),
        api_key_encrypted=encrypt_secret(payload.api_key),
        description=payload.description or preset.get("description", ""),
        credential_status="unverified",
        last_error="",
        enabled=payload.enabled,
        is_default=payload.is_default,
        remark=payload.remark,
    )
    if payload.is_default:
        for p in (await db.execute(select(ModelProvider))).scalars().all():
            p.is_default = False
    db.add(provider)
    await db.flush()

    if payload.auto_add_recommended:
        type_has_default: dict[str, bool] = {}
        for item in preset.get("recommended_models") or []:
            m_type = item.get("model_type", "llm")
            if m_type not in type_has_default:
                type_has_default[m_type] = await _has_default_for_type(db, m_type)
            make_default = not type_has_default[m_type]
            if make_default:
                type_has_default[m_type] = True
            features = list(item.get("features") or [])
            supports_tool_call = bool(item.get("supports_tool_call", "tool-call" in features))
            db.add(
                ModelConfig(
                    provider_id=provider.id,
                    display_name=item["display_name"],
                    model_name=item["model_name"],
                    model_type=m_type,
                    mode=item.get("mode", "chat" if m_type == "llm" else ""),
                    features=features,
                    context_window=item.get("context_window", 32768),
                    max_tokens=item.get("max_tokens", 4096),
                    supports_streaming=item.get("supports_streaming", m_type == "llm"),
                    supports_tool_call=supports_tool_call,
                    is_default=make_default,
                    enabled=True,
                )
            )

    await db.commit()
    reloaded = await _load_provider_with_configs(db, provider.id)
    return _provider_out(reloaded, with_configs=True)


@router.patch("/providers/{provider_id}", summary="更新供应商")
async def update_provider(
    provider_id: str,
    payload: ProviderUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    provider = await db.get(ModelProvider, provider_id)
    if not provider:
        raise NotFoundError("供应商不存在")
    credentials_changed = False
    if payload.name is not None:
        provider.name = payload.name
    if payload.base_url is not None and payload.base_url != provider.base_url:
        provider.base_url = payload.base_url
        credentials_changed = True
    if payload.api_key:
        provider.api_key_encrypted = encrypt_secret(payload.api_key)
        credentials_changed = True
    if payload.description is not None:
        provider.description = payload.description
    if payload.enabled is not None:
        provider.enabled = payload.enabled
    if payload.remark is not None:
        provider.remark = payload.remark
    if credentials_changed:
        provider.credential_status = "unverified"
        provider.last_error = ""
    if payload.is_default:
        for p in (await db.execute(select(ModelProvider))).scalars().all():
            p.is_default = p.id == provider.id
    await db.commit()
    reloaded = await _load_provider_with_configs(db, provider.id)
    return _provider_out(reloaded, with_configs=True)


@router.delete("/providers/{provider_id}", summary="删除供应商")
async def delete_provider(
    provider_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    provider = await db.get(ModelProvider, provider_id)
    if not provider:
        raise NotFoundError("供应商不存在")
    await db.delete(provider)
    await db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ configs
@router.get("/configs", summary="模型配置列表")
async def list_configs(
    model_type: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ModelConfig, ModelProvider)
        .join(ModelProvider, ModelProvider.id == ModelConfig.provider_id)
        .order_by(ModelConfig.created_at.asc())
    )
    if model_type:
        stmt = stmt.where(ModelConfig.model_type == model_type)
    rows = (await db.execute(stmt)).all()
    return [_config_out(c, p) for c, p in rows]


@router.post("/configs", summary="新增模型配置")
async def create_config(
    payload: ModelConfigCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    provider = await db.get(ModelProvider, payload.provider_id)
    if not provider:
        raise NotFoundError("供应商不存在")
    dup = (
        await db.execute(
            select(ModelConfig).where(
                ModelConfig.provider_id == payload.provider_id,
                ModelConfig.model_name == payload.model_name,
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise ConflictError("该供应商下已存在同名模型")

    data = payload.model_dump()
    if payload.model_type != "llm" and data.get("mode") == "chat":
        data["mode"] = ""
    if "tool-call" in (data.get("features") or []):
        data["supports_tool_call"] = True

    cfg = ModelConfig(**data)
    if payload.is_default:
        await _clear_default_for_type(db, payload.model_type)
    db.add(cfg)
    await db.commit()
    await db.refresh(cfg)
    return _config_out(cfg, provider)


@router.post("/configs/batch", summary="批量导入模型配置")
async def batch_create_configs(
    payload: ModelConfigBatchCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    provider = await db.get(ModelProvider, payload.provider_id)
    if not provider:
        raise NotFoundError("供应商不存在")

    existing_names = {
        name
        for name in (
            await db.execute(
                select(ModelConfig.model_name).where(ModelConfig.provider_id == payload.provider_id)
            )
        )
        .scalars()
        .all()
    }

    created_models: list[ModelConfig] = []
    skipped: list[str] = []
    type_has_default: dict[str, bool] = {}

    for item in payload.models:
        model_name = item.model_name.strip()
        if not model_name or model_name in existing_names:
            skipped.append(model_name or item.model_name)
            continue
        existing_names.add(model_name)
        m_type = item.model_type
        if m_type not in type_has_default:
            type_has_default[m_type] = await _has_default_for_type(db, m_type)
        make_default = not type_has_default[m_type]
        if make_default:
            type_has_default[m_type] = True

        features = list(item.features or [])
        supports_tool_call = item.supports_tool_call or ("tool-call" in features)
        cfg = ModelConfig(
            provider_id=provider.id,
            display_name=(item.display_name or model_name).strip(),
            model_name=model_name,
            model_type=m_type,
            mode=item.mode if m_type == "llm" else "",
            features=features,
            temperature=item.temperature,
            top_p=item.top_p,
            max_tokens=item.max_tokens,
            context_window=item.context_window,
            supports_streaming=item.supports_streaming if m_type == "llm" else False,
            supports_tool_call=supports_tool_call if m_type == "llm" else False,
            is_default=make_default,
            enabled=True,
        )
        db.add(cfg)
        created_models.append(cfg)

    await db.commit()
    for cfg in created_models:
        await db.refresh(cfg)

    return {
        "created": [_config_out(c, provider) for c in created_models],
        "skipped": skipped,
    }


@router.patch("/configs/{config_id}", summary="更新模型配置")
async def update_config(
    config_id: str,
    payload: ModelConfigUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg = await db.get(ModelConfig, config_id)
    if not cfg:
        raise NotFoundError("模型配置不存在")
    data = payload.model_dump(exclude_unset=True)
    target_type = data.get("model_type") or cfg.model_type
    if data.get("is_default") is True:
        await _clear_default_for_type(db, target_type, exclude_id=cfg.id)
        cfg.is_default = True
    elif data.get("is_default") is False:
        cfg.is_default = False
    data.pop("is_default", None)

    for k, v in data.items():
        if v is not None:
            setattr(cfg, k, v)
    if "features" in data and "supports_tool_call" not in data:
        cfg.supports_tool_call = "tool-call" in (cfg.features or [])

    await db.commit()
    await db.refresh(cfg)
    provider = await db.get(ModelProvider, cfg.provider_id)
    return _config_out(cfg, provider)


@router.delete("/configs/{config_id}", summary="删除模型配置")
async def delete_config(
    config_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    cfg = await db.get(ModelConfig, config_id)
    if not cfg:
        raise NotFoundError("模型配置不存在")
    await db.delete(cfg)
    await db.commit()
    return {"ok": True}


# ----------------------------------------------------------- default models
@router.get("/default-models", summary="获取各类系统默认模型")
async def get_default_models(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    return await _collect_default_models(db)


@router.post("/default-models", summary="批量更新各类系统默认模型")
async def save_default_models(
    payload: DefaultModelsUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    for item in payload.model_settings:
        if not item.model_config_id:
            await _clear_default_for_type(db, item.model_type)
            continue
        cfg = await db.get(ModelConfig, item.model_config_id)
        if not cfg:
            raise NotFoundError(f"模型配置不存在: {item.model_config_id}")
        if cfg.model_type != item.model_type:
            raise ValidationFailedError(
                f"模型「{cfg.display_name}」类型为 {cfg.model_type}，不能设为 {item.model_type} 默认模型"
            )
        if not cfg.enabled:
            raise ValidationFailedError(f"模型「{cfg.display_name}」已禁用，请先启用后再设为默认")
        await _clear_default_for_type(db, item.model_type, exclude_id=cfg.id)
        cfg.is_default = True

    await db.commit()
    return await _collect_default_models(db)


# --------------------------------------------------------------- test / list
@router.post("/test", summary="测试模型连接")
async def test_connection(
    payload: TestConnectionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    provider_row = await db.get(ModelProvider, payload.provider_id) if payload.provider_id else None
    provider_type = payload.provider_type or (provider_row.provider_type if provider_row else "deepseek")
    preset = get_provider_preset(provider_type)
    base_url = (
        payload.base_url
        if payload.base_url is not None
        else (provider_row.base_url if provider_row else preset.get("base_url", ""))
    )
    api_key = (
        payload.api_key
        if payload.api_key
        else (decrypt_secret(provider_row.api_key_encrypted) if provider_row else "")
    )

    if preset.get("api_key_required", True) and not api_key:
        raise ValidationFailedError("请提供 API Key")

    cls = PROVIDER_CLASSES.get(provider_type)
    if not cls:
        raise ValidationFailedError(f"不支持的供应商类型: {provider_type}")
    provider = cls(
        base_url=base_url or preset.get("base_url") or getattr(cls, "default_base_url", ""),
        api_key=api_key,
    )

    t0 = time.perf_counter()
    ok_flag, message = await provider.validate_connection()
    latency_ms = int((time.perf_counter() - t0) * 1000)
    models = await provider.get_models() if ok_flag else []

    if provider_row is not None:
        provider_row.credential_status = "valid" if ok_flag else "invalid"
        provider_row.last_error = "" if ok_flag else message
        await db.commit()

    return {"ok": ok_flag, "message": message, "models": models, "latency_ms": latency_ms}


@router.get("/available", summary="可用模型（供应用绑定）")
async def available_models(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.execute(
            select(ModelConfig, ModelProvider)
            .join(ModelProvider, ModelProvider.id == ModelConfig.provider_id)
            .where(ModelConfig.enabled.is_(True), ModelProvider.enabled.is_(True))
            .order_by(ModelConfig.model_type.asc(), ModelConfig.is_default.desc(), ModelConfig.created_at.asc())
        )
    ).all()
    return [_config_out(cfg, provider) for cfg, provider in rows]
