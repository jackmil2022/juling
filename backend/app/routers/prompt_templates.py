"""提示词模版只读 API：系统设置页按类别列出内置模版，展示单个模版的源文与元数据，以及单个片段的正文与引用方。

路由前缀: /api/v1/prompt-templates
"""

from __future__ import annotations

import importlib
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from app.utils.api_errors import NotFoundError
from app.services.prompts.prompt_templates import (
    PartialEntry,
    PromptTemplates,
    TemplateError,
    UserActionTrigger,
)
from app.services.prompts.prompt_templates.builtin import builtin_templates
from pydantic import BaseModel

from app.schemas.prompt_templates import (
    PromptTemplateDetailResponse,
    PromptTemplateListResponse,
)

router = APIRouter(prefix="/prompt-templates")


def get_prompt_templates() -> PromptTemplates:
    return builtin_templates


_AGENT_SESSION_TRIGGER = UserActionTrigger(kind="user_action", name="agent_session")

Templates = Annotated[PromptTemplates, Depends(get_prompt_templates)]


@router.get("")
async def list_prompt_templates(templates: Templates) -> PromptTemplateListResponse:
    """Agent 语言规范随 Agent 会话拼进系统提示，展示在 Agent 分栏，不进本列表；详情接口仍可读取。"""
    return PromptTemplateListResponse(
        templates=[item for item in templates.list_templates() if item.invoked_by != _AGENT_SESSION_TRIGGER]
    )


# 须注册在模版详情之前：模版详情的 ``{template_id:path}`` 会吞下任意子路径。
@router.get("/partials/{name:path}")
async def get_prompt_partial(name: str, templates: Templates) -> PartialEntry:
    try:
        return templates.read_partial(name)
    except TemplateError:
        raise NotFoundError("prompt_partial_not_found", id=name) from None


@router.get("/{template_id:path}")
async def get_prompt_template(template_id: str, templates: Templates) -> PromptTemplateDetailResponse:
    metadata = next((item for item in templates.list_templates() if item.id == template_id), None)
    if metadata is None:
        raise NotFoundError("prompt_template_not_found", id=template_id)
    source, partials = templates.read_source(template_id)
    return PromptTemplateDetailResponse(
        template=metadata,
        skill=templates.skill_for(template_id),
        source=source,
        partials=partials,
        output_schema=_output_json_schema(metadata.output_schema),
    )


def _output_json_schema(spec: str | None) -> dict[str, Any] | None:
    """把 frontmatter 的 ``module:Class`` 解析为该 pydantic 模型的 JSON schema。"""
    if spec is None:
        return None
    module_name, _, class_name = spec.partition(":")
    model = getattr(importlib.import_module(module_name), class_name)
    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        raise TypeError(f"output_schema 不是 pydantic 模型: {spec}")
    return model.model_json_schema()
