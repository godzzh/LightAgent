"""知识库、工具与工作流 Schema。"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str = ""
    icon: str = "📙"
    icon_bg: str = "#FFF4ED"
    embedding_model_id: Optional[str] = None
    indexing_technique: Literal["high_quality", "economy"] = "high_quality"
    doc_form: Literal["text_model", "qa_model"] = "text_model"
    retrieval_model: Optional[dict[str, Any]] = None
    chunk_size: int = Field(500, ge=50, le=4000)
    chunk_overlap: int = Field(50, ge=0, le=1000)
    split_strategy: Literal["fixed", "paragraph", "heading", "separator"] = "fixed"
    separator: str = "\n\n"
    keep_heading: bool = True
    clean_whitespace: bool = True


class DatasetUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    icon_bg: Optional[str] = None
    embedding_model_id: Optional[str] = None
    indexing_technique: Optional[Literal["high_quality", "economy"]] = None
    doc_form: Optional[Literal["text_model", "qa_model"]] = None
    retrieval_model: Optional[dict[str, Any]] = None
    chunk_size: Optional[int] = Field(None, ge=50, le=4000)
    chunk_overlap: Optional[int] = Field(None, ge=0, le=1000)
    split_strategy: Optional[Literal["fixed", "paragraph", "heading", "separator"]] = None
    separator: Optional[str] = None
    keep_heading: Optional[bool] = None
    clean_whitespace: Optional[bool] = None


class DocumentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    enabled: Optional[bool] = None
    archived: Optional[bool] = None


class DocumentTextCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    text: str = Field(..., min_length=1)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    dataset_ids: Optional[list[str]] = None
    top_k: int = Field(4, ge=1, le=20)
    threshold: float = Field(0.3, ge=0, le=1)
    search_method: Optional[Literal["semantic_search", "full_text_search", "hybrid_search"]] = None
    weights: Optional[float] = Field(None, ge=0, le=1)
    score_threshold_enabled: bool = True
    record_query: bool = False


class SegmentCreate(BaseModel):
    content: str = Field(..., min_length=1)
    keywords: list[str] = Field(default_factory=list)
    answer: str = ""


class SegmentUpdate(BaseModel):
    content: Optional[str] = Field(None, min_length=1)
    keywords: Optional[list[str]] = None
    enabled: Optional[bool] = None
    answer: Optional[str] = None


class EstimateChunksRequest(BaseModel):
    text: str = Field(..., min_length=1)
    split_strategy: Literal["fixed", "paragraph", "heading", "separator"] = "paragraph"
    chunk_size: int = Field(500, ge=50, le=4000)
    chunk_overlap: int = Field(50, ge=0, le=1000)
    separator: str = "\n\n"
    keep_heading: bool = True
    clean_whitespace: bool = True
    remove_urls_emails: bool = False


class ToolParam(BaseModel):
    name: str
    type: Literal["string", "number", "integer", "boolean"] = "string"
    description: str = ""
    required: bool = False
    default: Any = None
    location: Literal["query", "body", "path"] = "query"


class ToolCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    tool_key: str = Field(..., min_length=1, max_length=60, pattern="^[a-zA-Z_][a-zA-Z0-9_]*$")
    description: str = ""
    tool_type: Literal["http"] = "http"
    parameters: list[ToolParam] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class ToolUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    parameters: Optional[list[ToolParam]] = None
    config: Optional[dict[str, Any]] = None
    enabled: Optional[bool] = None


class ToolTestRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str = ""
    mode: Literal["workflow", "chatflow"] = "workflow"
    icon: str = "🤖"
    icon_bg: str = "#EEF4FF"
    graph: Optional[dict[str, Any]] = None
    features: dict[str, Any] = Field(default_factory=dict)
    environment_variables: list[dict[str, Any]] = Field(default_factory=list)
    conversation_variables: list[dict[str, Any]] = Field(default_factory=list)


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    mode: Optional[Literal["workflow", "chatflow"]] = None
    icon: Optional[str] = None
    icon_bg: Optional[str] = None
    status: Optional[str] = None
    graph: Optional[dict[str, Any]] = None
    features: Optional[dict[str, Any]] = None
    environment_variables: Optional[list[dict[str, Any]]] = None
    conversation_variables: Optional[list[dict[str, Any]]] = None


class WorkflowRunRequest(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    query: Optional[str] = None
    history: list[dict[str, str]] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    conversation_variables: dict[str, Any] = Field(default_factory=dict)
    stream: bool = True


class WorkflowSingleNodeRunRequest(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    variables: dict[str, Any] = Field(default_factory=dict)


class WorkflowPublishRequest(BaseModel):
    note: str = "发布更新"


class WorkflowSiteUpdateRequest(BaseModel):
    site_enabled: Optional[bool] = None
    site_config: Optional[dict[str, Any]] = None


class WorkflowApiToggleRequest(BaseModel):
    api_enabled: bool


class WorkflowApiKeyCreateRequest(BaseModel):
    name: str = Field("default", min_length=1, max_length=64)


class WebAppRunRequest(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    query: Optional[str] = None
    history: list[dict[str, str]] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    conversation_variables: dict[str, Any] = Field(default_factory=dict)
    end_user_id: Optional[str] = None
    stream: bool = True


class WebAppConversationUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class OpenWorkflowRunRequest(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    query: Optional[str] = None
    conversation_id: Optional[str] = None
    user: Optional[str] = None
    stream: bool = False
