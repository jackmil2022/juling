"""Complete workflow transitions after a script-plan rebuild."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.utils.content_digest import prefixed
from app.services.script.script_review import complete_stale_script_plan_rebuild, ScriptPlanRebuildCompletionError
from app.services.project.draft_workflow import EPISODE_ID_DESCRIPTION
from app.services.project.migration_operations import migration_gate
from app.services.tool_context import (
    _unexpected,
    CallerContext,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)


class CompleteScriptPlanRebuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: int = Field(strict=True, ge=1, description=EPISODE_ID_DESCRIPTION)
    expected_stale_script_plan_revision: str | None = Field(
        description=(
            "重建基线，原样取自制作计划 next_action.args.expected_stale_script_plan_revision（可能为 null，"
            "null 也须显式传；带 sha256-v1: 前缀与裸 hex 两种写法等价）；与项目记录不一致时拒绝"
        )
    )


class CompleteScriptPlanRebuildResult(BaseModel):
    episode_id: int
    script_plan_revision: str


async def complete_script_plan_rebuild(
    request: ToolRequest[CompleteScriptPlanRebuildRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
    *,
    run_sync: Callable[..., Awaitable[Any]] = asyncio.to_thread,
    complete: Callable[..., Any] = complete_stale_script_plan_rebuild,
) -> ToolOutcome[CompleteScriptPlanRebuildResult]:
    if problem := await migration_gate(scope, services):
        return ToolOutcome(problem=problem)
    value = request.value
    try:
        revision = await run_sync(
            complete,
            services.projects,
            scope.project_name,
            value.episode_id,
            value.expected_stale_script_plan_revision,
        )
    except ScriptPlanRebuildCompletionError as exc:
        return ToolOutcome(problem=ToolProblem(exc.code, str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("complete_script_plan_rebuild", exc))
    return ToolOutcome(
        value=CompleteScriptPlanRebuildResult(episode_id=value.episode_id, script_plan_revision=prefixed(revision))
    )
