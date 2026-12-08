"""HTTP schemas for grids."""

from __future__ import annotations

from pydantic import BaseModel


class GenerateGridRequest(BaseModel):
    script_file: str
    scene_ids: list[str] | None = None


class GenerateGridResponse(BaseModel):
    success: bool
    grid_ids: list[str]
    task_ids: list[str]
    # 逐宫格给出它自己的任务行：调用方的乐观占用标记要各等各的，拿整批清单会让每一张
    # 宫格都等到全批落库为止；未产出宫格的分组不进映射，调用方据此不给它们打标。
    task_ids_by_grid: dict[str, str]
    # 缺失即生成时联合图已就绪、尚未切分落格而跳过的宫格
    unsplit_grid_ids: list[str]
    # 批量语义：全部入队都命中既有任务（一个新任务都没建）才为 True
    deduped: bool
    message: str


class GridCapabilityResponse(BaseModel):
    large_grid_allowed: bool
    max_cell_count: int
