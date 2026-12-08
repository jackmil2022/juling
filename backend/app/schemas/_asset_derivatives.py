"""HTTP schemas for asset derivatives."""

from __future__ import annotations

from pydantic import BaseModel


class _DerivativeCreateRequest(BaseModel):
    """新增衍生：名字在所属本体内唯一，描述是相对本体的外观变化。"""

    name: str
    description: str = ""


class _DerivativeUpdateRequest(BaseModel):
    """更新衍生描述。改名走 ``/rename``，资产图路径由生成侧写入，均不在此。"""

    description: str


class _DerivativeRenameRequest(BaseModel):
    new_name: str
