"""HTTP schemas for projects."""

from __future__ import annotations

from app.services.episode.source_kinds import SourceKind
from app.services.workflow.workflow_state import EpisodeNextStep
from pydantic import BaseModel, ConfigDict, Field


class EpisodeNextSteps(BaseModel):
    episodes: list[EpisodeNextStep]


class InsertScriptItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script_file: str
    #: 新分镜插在这条分镜之后；缺省时追加到末尾，空脚本里即第一条。
    after_id: str | None = Field(default=None, min_length=1)
    #: 旁白 / 解说分镜的正文即配音内容，新增时必填；其余形态插入空条目、忽略此字段。
    novel_text: str | None = None


class MoveScriptItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script_file: str
    #: 移到这条分镜之后；为 null 时移到最前。
    after_id: str | None = Field(min_length=1)


class UpdateSceneRequest(BaseModel):
    script_file: str
    updates: dict


class UpdateShotRequest(BaseModel):
    script_file: str
    updates: dict


class UpdateSegmentRequest(BaseModel):
    script_file: str
    duration_seconds: int | None = None
    segment_break: bool | None = None
    reference_previous_storyboard: bool | None = None
    novel_text: str | None = None
    image_prompt: dict | str | None = None
    video_prompt: dict | str | None = None
    excluded_video_references: list[str] | None = None
    note: str | None = None
    characters_in_segment: list[str] | None = None
    scenes: list[str] | None = None
    props: list[str] | None = None


class UpdateOverviewRequest(BaseModel):
    synopsis: str | None = None
    genre: str | None = None
    theme: str | None = None
    world_setting: str | None = None


class UpdateEpisodeRequest(BaseModel):
    title: str


class UpdateEpisodeSourceRequest(BaseModel):
    text: str
    #: 剧情演绎项目这一集原文的源文件类型；缺省时保留已有类型，没有记录时记为小说。其他创作类型忽略。
    source_kind: SourceKind | None = None
    #: 已确认改类型会让本集已有的脚本规划判 stale。
    confirm: bool = False
