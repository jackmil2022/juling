"""HTTP schemas for asset router factory."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class _RenameRequest(BaseModel):
    """级联重命名请求体。``dry_run=True`` 只返回影响预览（将更新的集数/引用处数/文件数）。"""

    new_name: str
    dry_run: bool = False


class _MergeRequest(BaseModel):
    """资产合并请求体：把路径里的资产并入 ``target``。``dry_run=True`` 只返回按集列出的影响预览。"""

    model_config = ConfigDict(extra="forbid")

    target: str
    as_derivative: bool = False
    dry_run: bool = False


class _CreateRequest(BaseModel):
    """创建请求体。按资产类型接受不同的额外字段。"""

    model_config = ConfigDict(extra="allow")

    name: str
    description: str = ""
