"""Result schema shared by draft repair and the text worker."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DraftRepairResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    message: str
    episode_id: int
    doc_type: str
    adopted: bool = Field(description="违约已清零、草稿已采用为正式内容")
    violation_count: int = Field(description="未采用时草稿里剩余的违约数；采用时为 0")
