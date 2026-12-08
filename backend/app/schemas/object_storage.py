"""HTTP schemas for object storage."""

from __future__ import annotations

from typing import Annotated, Literal

from app.services.material.formal_objects import NewContentTarget
from pydantic import AfterValidator, BaseModel, Field, NonNegativeInt


def _strip(value: str | None) -> str | None:
    return value.strip() if isinstance(value, str) else value


_Stripped = Annotated[str, AfterValidator(_strip), Field(max_length=2048)]


_StrippedOpt = Annotated[str | None, AfterValidator(_strip), Field(max_length=2048)]


class ObjectStorageConnectionResponse(BaseModel):
    kind: Literal["tos"]
    region: str
    endpoint: str
    bucket: str
    access_key_id_masked: str
    secret_access_key_masked: str
    updated_at: str


class ObjectStorageConnectionEnvelope(BaseModel):
    connection: ObjectStorageConnectionResponse | None
    #: 新增图片内容版本的保存位置；只配置连接不改变它。
    new_image_target: NewContentTarget
    pending_ingest_tasks: int


class NewImageTargetBody(BaseModel):
    target: NewContentTarget


class SaveObjectStorageConnectionRequest(BaseModel):
    """保存连接。已有连接时，两个密钥字段留空表示保留已保存的值。"""

    kind: Literal["tos"] = "tos"
    region: _Stripped
    endpoint: _Stripped
    bucket: _Stripped
    access_key_id: _StrippedOpt = None
    secret_access_key: _StrippedOpt = None
    delete_remote_objects: bool = True


class ConnectionCleanupResponse(BaseModel):
    cleanup_failures: dict[str, int] = Field(default_factory=dict)


class SaveConnectionResponse(ObjectStorageConnectionResponse, ConnectionCleanupResponse):
    pass


class ObjectStorageTestResponse(BaseModel):
    success: bool


class WorkCacheCleanupRequest(BaseModel):
    """只清理闲置超过 ``min_idle_seconds`` 的工作文件；缺省为 0，正在使用的文件始终保留。"""

    min_idle_seconds: NonNegativeInt = 0


class WorkCacheCleanupResponse(BaseModel):
    removed: int
    freed_bytes: int
    kept_in_use: int
