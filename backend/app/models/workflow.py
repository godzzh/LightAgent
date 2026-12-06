"""工作流、运行与节点运行记录。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Workflow(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflows"

    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String(24), default="workflow", index=True)  # workflow | chatflow
    icon: Mapped[str] = mapped_column(String(32), default="🤖")
    icon_bg: Mapped[str] = mapped_column(String(16), default="#EEF4FF")
    graph: Mapped[dict[str, Any]] = mapped_column(JSON, default=lambda: {"nodes": [], "edges": []})
    features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    environment_variables: Mapped[list[Any]] = mapped_column(JSON, default=list)
    conversation_variables: Mapped[list[Any]] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    published_graph: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    published_features: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    site_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    api_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    site_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True, nullable=True)
    site_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    run_count: Mapped[int] = mapped_column(Integer, default=0)

    runs: Mapped[list["WorkflowRun"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan"
    )
    api_keys: Mapped[list["WorkflowApiKey"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["WorkflowConversation"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan"
    )


class WorkflowVersion(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_versions"

    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    graph: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    note: Mapped[Optional[str]] = mapped_column(Text, default="")


class WorkflowRun(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_runs"

    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.id", ondelete="CASCADE"), index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    end_user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[Optional[str]] = mapped_column(Text, default="")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    workflow_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="debug")

    workflow: Mapped[Workflow] = relationship(back_populates="runs")
    node_runs: Mapped[list["WorkflowNodeRun"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class WorkflowNodeRun(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_node_runs"

    run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[str] = mapped_column(String(64), index=True)
    node_type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[Optional[str]] = mapped_column(Text, default="")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    logs: Mapped[list[Any]] = mapped_column(JSON, default=list)

    run: Mapped[WorkflowRun] = relationship(back_populates="node_runs")


class WorkflowApiKey(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_api_keys"

    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(64), default="default")
    key_prefix: Mapped[str] = mapped_column(String(16), index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    workflow: Mapped[Workflow] = relationship(back_populates="api_keys")


class WorkflowConversation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_conversations"

    workflow_id: Mapped[str] = mapped_column(
        ForeignKey("workflows.id", ondelete="CASCADE"), index=True
    )
    end_user_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255), default="新对话")
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    conversation_variables: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(16), default="webapp")

    workflow: Mapped[Workflow] = relationship(back_populates="conversations")
    messages: Mapped[list["WorkflowMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class WorkflowMessage(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "workflow_messages"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_conversations.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    conversation: Mapped[WorkflowConversation] = relationship(back_populates="messages")
