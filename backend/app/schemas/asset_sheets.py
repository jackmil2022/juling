"""HTTP schemas for asset sheets."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.admission.asset_sheet_batch import AssetSheetScope

AssetType = Literal["character", "scene", "prop", "product"]


class AssetSheetBatchRequest(BaseModel):
    """批量生成的范围：``asset_type``（画廊类型页）与 ``episode_id``（集层）二选一。"""

    model_config = ConfigDict(extra="forbid")

    asset_type: AssetType | None = None
    episode_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _one_scope(self) -> Self:
        if (self.asset_type is None) == (self.episode_id is None):
            raise ValueError("asset_type 与 episode_id 必须且只能给一个")
        return self

    def scope(self) -> AssetSheetScope:
        return AssetSheetScope(asset_type=self.asset_type, episode_id=self.episode_id)
