"""Run project draft operations and queue draft repair."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

from app.integrations.backends.text_backends.base import TextOutputTruncatedError
from app.services.catalog.errors import ModelNotInCatalogError
from app.config.resolver import NoAvailableProviderError
from app.services.generation.generation_result import GenerationAction
from app.services.workflow.workflow_plan import draft_repair_resource_id, TEXT_DRAFT_REPAIR_TASK_TYPE
from app.services.project.draft_repair import DraftRepair
from app.services.project.draft_workflow import (
    DiscardDraftRequest,
    DraftContext,
    DraftDocType,
    DraftLocator,
    DraftWorkflow,
    DraftWorkflowError,
    EPISODE_ID_DESCRIPTION,
    PatchDraftRequest,
    PositiveEpisode,
    PromoteDraftRequest,
)
from app.schemas.draft_repair import DraftRepairResult
from app.services.tasks.generation_problems import (
    model_not_in_catalog_problem,
    no_available_provider_problem,
    truncation_problem,
    video_facts_problem,
)
from app.services.tasks.text_submission import _submit_text_task, _TextInstructions
from app.services.tool_context import (
    _unexpected,
    CallerContext,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)


def _draft_workflow(scope: ProjectScope, services: Services) -> DraftWorkflow:
    return DraftWorkflow(
        DraftContext(
            project_name=scope.project_name,
            data_root=scope.data_root,
            pm=services.projects,
            config_resolver=services.capabilities,
        )
    )


async def _run_draft(
    call: Awaitable[dict[str, Any]], *, notice_as_problem: bool = False
) -> ToolOutcome[dict[str, Any]]:
    """``notice_as_problem`` 为真时，带文案 key 的草稿错误以该 key 为问题码、按修改输入呈现（任务失败原因用）。"""
    try:
        return ToolOutcome(value=await call)
    except DraftWorkflowError as exc:
        if exc.failure is not None:
            return ToolOutcome(problem=video_facts_problem(exc.failure, exc.detail))
        if notice_as_problem and exc.notice_key is not None:
            return ToolOutcome(
                problem=ToolProblem(
                    exc.notice_key, exc.detail, action=GenerationAction.FIX_INPUT, params=dict(exc.notice_params)
                )
            )
        return ToolOutcome(problem=ToolProblem(exc.code, exc.detail))
    except TextOutputTruncatedError as exc:
        return ToolOutcome(problem=truncation_problem(exc))
    except NoAvailableProviderError as exc:
        return ToolOutcome(problem=no_available_provider_problem(exc))
    except ModelNotInCatalogError as exc:
        return ToolOutcome(problem=model_not_in_catalog_problem(exc))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("internal_error", str(exc)))


async def open_draft(
    request: ToolRequest[DraftLocator],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    locator = request.value
    return await _run_draft(
        _draft_workflow(scope, services).open(
            locator.episode_id, locator.doc_type, locator.source, existing_revision=locator.existing_revision
        )
    )


async def patch_draft(
    request: ToolRequest[PatchDraftRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    patch = request.value
    return await _run_draft(
        _draft_workflow(scope, services).patch(
            patch.episode_id,
            patch.doc_type,
            patch.content,
            patch.base_revision,
            accept_formal_revision=patch.accept_formal_revision,
            accepts_formal_revision="accept_formal_revision" in patch.model_fields_set,
            source=patch.source,
            updates_source="source" in patch.model_fields_set,
        )
    )


async def promote_draft(
    request: ToolRequest[PromoteDraftRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    promotion = request.value
    return await _run_draft(
        _draft_workflow(scope, services).promote(
            promotion.episode_id,
            promotion.doc_type,
            promotion.base_revision,
        )
    )


async def discard_draft(
    request: ToolRequest[DiscardDraftRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    discard = request.value
    return await _run_draft(
        _draft_workflow(scope, services).discard(discard.episode_id, discard.doc_type, discard.base_revision)
    )


class RepairDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode = Field(description=EPISODE_ID_DESCRIPTION)
    doc_type: DraftDocType = Field(description="待修复草稿对应的文档，取值同 open_draft")
    base_revision: str = Field(
        description="读取草稿时拿到的 revision；带 sha256-v1: 前缀与裸 hex 两种写法等价；修复写回前按它校验草稿未被改动"
    )
    instructions: _TextInstructions | SkipJsonSchema[None] = None


async def repair_draft(
    request: ToolRequest[RepairDraftRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
) -> ToolOutcome[Any]:
    """AI 修复待修复草稿：预检通过后以排队文本任务提交，修完照常重判，违约清零即采用。"""
    value = request.value
    try:
        await _draft_repair(scope, services).check(value.episode_id, value.doc_type, value.base_revision)
    except DraftWorkflowError as exc:
        return ToolOutcome(problem=ToolProblem(exc.code, exc.detail))
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("repair_draft", exc))
    return await _submit_text_task(
        task_type=TEXT_DRAFT_REPAIR_TASK_TYPE,
        operation="repair_draft",
        unit_id=draft_repair_resource_id(value.episode_id, value.doc_type),
        payload=value.model_dump(mode="json"),
        scope=scope,
        caller=caller,
        services=services,
    )


#: 草稿命令错误码 → 任务失败的文案 key，与草稿 REST 的错误映射一致。写回草稿之前的失败已归为
#: ``draft_repair_failed``；未列出的错误来自正文写回草稿之后的重判与晋升，归为保存未完成。
_DRAFT_REPAIR_FAILURE_KEYS: dict[str, str] = {
    "draft_not_found": "draft_not_found",
    "invalid_request": "draft_doc_type_not_applicable",
    "doc_type_not_applicable": "draft_doc_type_not_applicable",
    "revision_conflict": "draft_revision_conflict",
    "formal_revision_conflict": "draft_formal_revision_conflict",
    "draft_agent_owned": "draft_agent_owned",
    "script_plan_confirmed": "script_review_script_plan_confirmed",
    "draft_repair_failed": "draft_repair_failed",
}


def _draft_repair(scope: ProjectScope, services: Services) -> DraftRepair:
    return DraftRepair(_draft_workflow(scope, services).ctx)


async def _execute_draft_repair(
    request: RepairDraftRequest, scope: ProjectScope, services: Services
) -> ToolOutcome[DraftRepairResult]:
    outcome = await _run_draft(
        _draft_repair(scope, services).repair(
            request.episode_id, request.doc_type, request.base_revision, request.instructions
        ),
        notice_as_problem=True,
    )
    if outcome.problem is not None and outcome.problem.action is not None:
        # 带修复指引的问题（输出截断、视频模型配置、正式剧本单元没过晋升预判）原样透出：问题码即文案 key，失败原因按真实原因呈现。
        return ToolOutcome(problem=outcome.problem)
    if outcome.problem is not None:
        # 任务失败原因按问题码本地化呈现：换成草稿命令对应的错误文案 key，Agent 面向的 detail 只作诊断。
        key = _DRAFT_REPAIR_FAILURE_KEYS.get(outcome.problem.code, "draft_save_failed")
        params = {"episode": request.episode_id} if key == "draft_not_found" else None
        return ToolOutcome(problem=ToolProblem(key, outcome.problem.detail, params=params))
    saved = outcome.value or {}
    adopted = bool(saved.get("adopted"))
    draft = saved.get("draft")
    violations = draft.get("violations") if isinstance(draft, dict) else None
    count = 0 if adopted else len(violations) if isinstance(violations, list) else 0
    message = (
        f"✅ AI 修复后违约已清零，集（id={request.episode_id}）{request.doc_type} 草稿已采用为正式内容"
        if adopted
        else f"AI 修复已写回集（id={request.episode_id}）{request.doc_type} 草稿，仍有 {count} 条违约待处理"
    )
    return ToolOutcome(
        value=DraftRepairResult(
            message=message,
            episode_id=request.episode_id,
            doc_type=request.doc_type,
            adopted=adopted,
            violation_count=count,
        )
    )
