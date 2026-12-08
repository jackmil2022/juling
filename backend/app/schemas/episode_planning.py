"""HTTP schemas for episode planning."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.services.project.episode_planning import EpisodePlanningGap
from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN


class EpisodePlanningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)] | None = Field(
        default=None, description="附加指令原文；空白视同未传"
    )
    gap: EpisodePlanningGap | None = Field(
        default=None, description="只规划以这一点为终点的那段未切分原文；缺省时从规划起点规划到整本源文结尾"
    )


class EpisodeReplanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: 从哪一集开始重新规划（集 ID）。
    episode: Annotated[int, Field(gt=0)]
    instructions: Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)] | None = Field(
        default=None, description="附加指令原文；空白视同未传"
    )
    dry_run: bool = Field(default=False, description="只返回重新规划的范围，不发起")


class ReplanContinueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str


class ReplanAdoptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    #: 创作者看过的变更清单的 ``revision``；缺省或与当前清单不符时只返回清单，不采纳。
    revision: str | None = None
    #: 一并删除退下的集（已开始制作、转为无原文的集）。
    delete_retired: bool = False


class ReplanDiscardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
