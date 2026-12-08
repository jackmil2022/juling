"""HTTP schemas for custom endpoints."""

from __future__ import annotations

from typing import Any

from juling_market_core.endpoint_definition import SchemaVersionLevel, VersionRelation
from app.integrations.custom_provider.comfyui.import_shapes import ImportShape
from pydantic import BaseModel

from app.schemas._market_installations import EndpointInstallationResponse


class CustomEndpointResponse(BaseModel):
    """一条自定义调用端点。``definition`` 即导出内容，客户端直接存成文件。"""

    id: int
    key: str  # ce-<id>，系统分配、不透明
    display_name: str
    kind: str
    schema_version: str
    media_type: str
    definition: dict[str, Any]
    created_at: str | None = None
    updated_at: str | None = None
    installation: EndpointInstallationResponse | None = None


class CustomEndpointListResponse(BaseModel):
    endpoints: list[CustomEndpointResponse]


class DuplicateDescriptor(BaseModel):
    """与待导入定义同作者同名（``meta.author`` + ``meta.name``）的既有端点。"""

    id: int
    key: str
    display_name: str
    version: str
    # 既有定义相对待导入文件的新旧
    relation: VersionRelation


class SchemaVersionInfo(BaseModel):
    """文件版本与当前版本的比对结果。``level`` 只是提示信号，闸门始终是 schema 校验器。"""

    file: str | None
    current: str
    level: SchemaVersionLevel


class MinAppVersionInfo(BaseModel):
    """``meta.min_app_version`` 与当前应用版本的比对。不满足只是提示，不拦导入。"""

    required: str
    current: str
    satisfied: bool


class ValidateResponse(BaseModel):
    errors: list[dict[str, str]]
    warnings: list[dict[str, str]]
    duplicates: list[DuplicateDescriptor]
    # meta.hints 原样回显（base_url 与建议模型）；只展示，不复合创建供应商。
    hints: dict[str, Any] | None = None
    schema_version: SchemaVersionInfo
    # 定义未声明（或声明值不是 semver）、或应用版本读不出时为 null。
    min_app_version: MinAppVersionInfo | None = None
    # 这份载荷被当成什么收的：端点定义、ComfyUI 的 API workflow，还是提交不了的 UI 格式。
    import_shape: ImportShape
    # 原始 API workflow 的包装结果；另两种形状为 null，客户端继续用自己手上那份。
    wrapped_definition: dict[str, Any] | None = None


class EndpointReferenceDescriptor(BaseModel):
    """引用该端点的模型行。删除被拒时随 409 下发，让用户知道去哪里解除引用。"""

    provider_id: int
    provider_display_name: str
    model_id: str
    model_display_name: str
