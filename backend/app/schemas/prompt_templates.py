"""HTTP schemas for prompt templates."""

from __future__ import annotations

from typing import Any

from app.services.prompts.prompt_templates import PartialEntry, TemplateMeta
from pydantic import BaseModel, Field


class PromptTemplateListResponse(BaseModel):
    templates: list[TemplateMeta]


class PromptTemplateDetailResponse(BaseModel):
    template: TemplateMeta
    skill: str
    source: str
    partials: list[PartialEntry]
    """按首次引用顺序；变体族展开为 ``applies_to`` 声明的全部轴值。"""
    output_schema: dict[str, Any] | None = Field(default=None, exclude_if=lambda value: value is None)
