"""Gate project operations on migration status and retry migrations."""

from __future__ import annotations

import asyncio

from app.services.generation.generation_result import migration_problem
from app.utils.async_thread import run_sync_transaction as _run_sync_transaction
from app.services.project.project_migration_failure import load_migration_failure, MigrationFailureRecord
from app.services.project.project_migration_guard import project_migration_failure
from app.services.project.project_migrations import migrate_project_with_verdict
from app.services.workflow.workflow_plan import WorkflowPlan, WorkflowPlanRequest
from app.services.project.episode_id_records import recorded_episode_ids_on
from app.services.tool_context import (
    _unexpected,
    CallerContext,
    NoArguments,
    ProjectScope,
    Services,
    ToolMessage,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)


class RetryProjectMigrationResult(ToolMessage):
    workflow_plan: WorkflowPlan


def _migration_tool_problem(failure: MigrationFailureRecord) -> ToolProblem:
    payload = migration_problem(failure).model_dump(mode="json")
    return ToolProblem(
        code=str(payload["code"]),
        detail=str(payload["detail"]),
        action=str(payload["action"]),
        params=payload.get("params"),
    )


async def migration_gate(scope: ProjectScope, services: Services) -> ToolProblem | None:
    failure = await asyncio.to_thread(project_migration_failure, scope.project_name, services.projects)
    return _migration_tool_problem(failure) if failure is not None else None


async def retry_project_migration(
    _request: ToolRequest[NoArguments],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[RetryProjectMigrationResult]:
    project_dir = await asyncio.to_thread(services.projects.get_project_path, scope.project_name)
    try:
        failure = await _run_sync_transaction(
            migrate_project_with_verdict,
            project_dir,
            recorded_episode_ids=recorded_episode_ids_on(asyncio.get_running_loop()),
        )
        if failure is not None:
            return ToolOutcome(problem=_migration_tool_problem(failure))
        plan = await services.workflow_planner.get_plan(
            scope.project_name,
            WorkflowPlanRequest(),
            user_id=_caller.user_id,
            queue=services.queue,
            config_resolver=services.capabilities,
        )
    except Exception as exc:
        try:
            residual = await asyncio.to_thread(load_migration_failure, project_dir)
        except (FileNotFoundError, ValueError, OSError):
            residual = None
        return ToolOutcome(
            problem=_migration_tool_problem(residual) if residual else _unexpected("retry_project_migration", exc)
        )
    return ToolOutcome(
        value=RetryProjectMigrationResult(
            message="✅ 数据升级已完成，项目解除阻断。当前制作计划：\n" + plan.model_dump_json(),
            workflow_plan=plan,
        )
    )
