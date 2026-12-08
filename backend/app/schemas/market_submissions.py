"""HTTP schemas for market submissions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SubmissionIcon(BaseModel):
    filename: Literal["icon.png", "icon.webp", "icon.svg"]
    #: 标准 base64。
    content: str


class CheckSubmissionRequest(BaseModel):
    endpoint_id: int = Field(gt=0)
    slug: str = Field(max_length=128)
    icon: SubmissionIcon | None = None


class CreateSubmissionRequest(CheckSubmissionRequest):
    github_username: str | None = Field(default=None, max_length=39)


class SubmissionDiagnosticResponse(BaseModel):
    file: str
    path: str
    code: str
    message: str


class CheckSubmissionResponse(BaseModel):
    diagnostics: list[SubmissionDiagnosticResponse]


SubmissionState = Literal["open", "merged", "closed"]


class MarketSubmissionResponse(BaseModel):
    endpoint_id: int
    endpoint_key: str
    endpoint_display_name: str
    type: str
    slug: str
    status: SubmissionState
    pr_url: str
    #: 本次没能从官方服务取回状态，展示的是上次保存的值。
    stale: bool


class MarketSubmissionListResponse(BaseModel):
    submissions: list[MarketSubmissionResponse]
