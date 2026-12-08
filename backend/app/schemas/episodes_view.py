"""HTTP schemas for episodes view."""

from __future__ import annotations

from typing import Literal

from app.services.episode.source_file_changes import MoveDirection
from app.services.episode.source_kinds import SourceKind
from pydantic import BaseModel, Field


class AdoptSourceFileRequest(BaseModel):
    #: whole_source 加入整本源文末尾；episode 用作一集的原文。
    target: Literal["whole_source", "episode"]
    #: target=episode 时填给这一集（须是无原文的集）；缺省时在播出顺序末尾新建一集。
    episode: int | None = None


class _ManualSplitBase(BaseModel):
    #: 创作者在确认清单里看过的有产物的集；锁内复核出清单之外的有产物集时退回确认。
    confirm_episodes: list[int] = Field(default_factory=list)
    #: 只返回波及清单，不写入。
    dry_run: bool = False


class CutRequest(_ManualSplitBase):
    action: Literal["cut"]
    source_file: str
    end: int
    title: str = ""


class SplitRequest(_ManualSplitBase):
    action: Literal["split"]
    episode: int
    at: int
    #: ``at`` 所在的整本源文文件；缺省时按这一集起点所在的文件算。
    source_file: str | None = None


class MoveBoundaryRequest(_ManualSplitBase):
    action: Literal["move_boundary"]
    episode: int
    at: int
    #: ``at`` 所在的整本源文文件；缺省时按这一集终点所在的文件算。
    source_file: str | None = None


class MergeNextRequest(_ManualSplitBase):
    action: Literal["merge_next"]
    episode: int
    #: 创作者在确认清单里看过的并入体量；与锁内复核出的体量不一致时退回确认。
    confirm_merged_units: int = 0


class ClearAfterRequest(_ManualSplitBase):
    action: Literal["clear_after"]
    episode: int


class SetSourceFileKindRequest(BaseModel):
    source_kind: SourceKind
    #: 已确认会让已开始制作的集的脚本规划判 stale。
    confirm: bool = False


class _SourceFileChangeBase(BaseModel):
    #: 创作者确认过的受影响集清单的版本；缺省或与锁内重算的不一致时只返回清单，不写入。
    revision: str | None = None


class EditSourceFileRequest(_SourceFileChangeBase):
    text: str


class MoveSourceFileRequest(_SourceFileChangeBase):
    direction: MoveDirection


class DeleteSourceFileRequest(_SourceFileChangeBase):
    pass


class AcceptExternalChangeRequest(_SourceFileChangeBase):
    pass
