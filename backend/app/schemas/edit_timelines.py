"""HTTP schemas for edit timelines."""

from __future__ import annotations

from typing import Annotated, Literal

from app.services.edit_timeline import TimelineSummary
from app.services.edit_timeline.model import SubtitleTrack
from app.services.edit_timeline.operations import (
    DeleteBgm,
    DeleteClip,
    InsertBgm,
    MoveClip,
    SetBgm,
    SetClipAudio,
    SetTrim,
    SplitClip,
)
from app.services.final_cut.basis import SubtitleMode
from app.services.jianying_draft.basis import DraftNarration
from pydantic import BaseModel, ConfigDict, Field


class CreateEditTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    source: Literal["script"] = Field(alias="from")
    name: str


class CopyEditTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    revision: int | None = Field(default=None, ge=1, description="被复制的修订号；省略时复制最新修订")


class RenameEditTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str


class EditClipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    base_revision: int = Field(ge=1)
    operation: Annotated[
        DeleteClip | MoveClip | SetTrim | SplitClip | SetClipAudio | InsertBgm | SetBgm | DeleteBgm,
        Field(discriminator="op"),
    ]


class ReplaceSubtitlesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    base_revision: int = Field(ge=1)
    subtitles: SubtitleTrack


class RestoreEditTimelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    revision: int = Field(ge=1, description="要回滚到的修订号")
    expected_revision: int | None = Field(default=None, ge=1)


class RenderFinalCutBody(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    revision: int | None = Field(default=None, ge=1)
    # 省略时按项目补齐：TTS 配音项目带旁白、其余不带旁白；字幕默认烧入。
    narration: DraftNarration | None = None
    subtitles: SubtitleMode | None = None


class FinalCutSubmission(BaseModel):
    task_id: str
    deduped: bool
    artifact_path: str


class EditTimelineListResponse(BaseModel):
    timelines: tuple[TimelineSummary, ...]


class ExportJianyingDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    revision: int | None = Field(default=None, ge=1)
    # 省略时按项目取默认旁白版本：TTS 配音项目带旁白，其余不带旁白。
    narration: DraftNarration | None = None


class JianyingDraftSubmission(BaseModel):
    task_id: str
    deduped: bool
    artifact_path: str
