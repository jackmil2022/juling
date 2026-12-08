"""Query project workflow and video capabilities."""

from __future__ import annotations

import asyncio
from typing import Any

from app.services.catalog.errors import ModelNotInCatalogError
from app.config.resolver import caps_generation_mode, video_bucket_for_generation_mode
from app.services.generation.video_request_facts import VideoRequestFactsError
from app.services.workflow.workflow_plan import WorkflowPlan, WorkflowPlanRequest
from app.services.workflow.workflow_state import WorkflowRequestError
from app.services.tasks.generation_problems import model_not_in_catalog_problem
from app.services.tasks.video_caps import (
    annotate_reference_unit_tiers,
    capability_request_facts,
    duration_constraints_payload,
)
from app.services.tool_context import (
    CallerContext,
    NoArguments,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)


async def get_workflow_plan(
    request: ToolRequest[WorkflowPlanRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[WorkflowPlan]:
    try:
        plan = await services.workflow_planner.get_plan(
            scope.project_name,
            request.value,
            user_id=_caller.user_id,
            queue=services.queue,
            config_resolver=services.capabilities,
        )
    except WorkflowRequestError as exc:
        return ToolOutcome(problem=ToolProblem("invalid_request", str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("internal_error", f"get_workflow_plan 失败: {exc}"))
    return ToolOutcome(value=plan)


async def get_video_capabilities(
    _request: ToolRequest[NoArguments],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    try:
        project = await asyncio.to_thread(services.projects.load_project, scope.project_name)
        payload = await services.capabilities.video_capabilities_for_project(project)
        payload["duration_constraints"] = duration_constraints_payload(
            await capability_request_facts(
                project,
                generation_type=video_bucket_for_generation_mode(caps_generation_mode(project)),
                config_resolver=services.capabilities,
            )
        )
        await annotate_reference_unit_tiers(
            payload,
            project,
            config_resolver=services.capabilities,
            projects=services.projects,
            project_name=scope.project_name,
        )
    except FileNotFoundError as exc:
        return ToolOutcome(problem=ToolProblem("project_not_found", f"项目未找到或缺 project.json: {exc}"))
    except VideoRequestFactsError as exc:
        failure = exc.failure
        return ToolOutcome(
            problem=ToolProblem(
                failure.code,
                f"无法解析视频模型能力: {failure.summary()}",
                action=failure.action,
                params=failure.parameters(),
            )
        )
    except ModelNotInCatalogError as exc:
        return ToolOutcome(problem=model_not_in_catalog_problem(exc))
    except ValueError as exc:
        return ToolOutcome(problem=ToolProblem("capabilities_unresolved", f"无法解析视频模型能力: {exc}"))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("internal_error", f"get_video_capabilities 失败: {exc}"))
    return ToolOutcome(value=payload)
