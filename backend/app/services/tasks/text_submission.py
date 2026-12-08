"""Submit text tasks and adapt generation outcomes for the caller."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Annotated, Any

from pydantic import Field

from app.integrations.backends.text_backends.base import TextOutputTruncatedError
from app.services.catalog.errors import ModelNotInCatalogError
from app.config.resolver import NoAvailableProviderError
from app.services.generation.generation_batch import GenerationBatchRequestedItem, GenerationBatchRequestSnapshot
from app.services.generation.generation_queue import (
    ActiveTaskRequestConflict,
    cleanup_fresh_generation_batch,
    text_task_request_facts,
)
from app.services.generation.generation_queue_client import enqueue_task_only, wait_for_task, WorkerOfflineError
from app.services.generation.generation_result import (
    enqueue_problem,
    GenerationAction,
    GenerationProblem,
    GenerationProblemCode,
    GenerationSelectionMode,
    problem_from_task_failure,
)
from app.services.generation.task_failure_encoding import is_database_failure, is_provider_refusal
from app.services.script.draft_violation import DraftViolation
from app.services.workflow.workflow_plan import TEXT_DRAFT_REPAIR_TASK_TYPE
from app.schemas.draft_repair import DraftRepairResult
from app.services.tasks.generation_problems import (
    _prompt_overwrite_problem,
    model_not_in_catalog_problem,
    no_available_provider_problem,
    truncation_problem,
    video_facts_problem,
)
from app.services.tool_context import CallerContext, ProjectScope, Services, ToolOutcome, ToolProblem
from app.services.project.text_generation import (
    AdScriptRejectedError,
    DraftQuarantinedError,
    MAX_INSTRUCTIONS_LEN,
    OperationNotAdmittedError,
    PromptAuthoringInputError,
    PromptOverwriteRequiredError,
    ScriptOverwriteRequiredError,
    TextGenerationError,
    TextGenerationRequest,
    TextGenerationResult,
    UnexpectedTextGenerationError,
    VideoRequestFactsUnavailableError,
)


def _not_admitted_problem(exc: OperationNotAdmittedError) -> ToolProblem:
    """准入不成立的拒绝：``params.reason`` 与制作状态 ``operations`` 里同一操作的理由码一致。"""
    return ToolProblem(
        "operation_not_admitted",
        str(exc),
        action=GenerationAction.FIX_INPUT,
        params={"operation": exc.operation, "reason": exc.reason.value if exc.reason is not None else None},
    )


def _script_overwrite_problem(exc: ScriptOverwriteRequiredError) -> ToolProblem:
    return ToolProblem("script_overwrite_required", str(exc), params={"script_overwrite": exc.overwrite})


async def _run_text_generation[T](
    operation: str,
    call: Awaitable[T],
) -> ToolOutcome[T]:
    try:
        return ToolOutcome(value=await call)
    except ScriptOverwriteRequiredError as exc:
        return ToolOutcome(problem=_script_overwrite_problem(exc))
    except AdScriptRejectedError as exc:
        return ToolOutcome(
            problem=ToolProblem(
                "ad_script_rejected",
                str(exc),
                action=GenerationAction.FIX_INPUT,
                params={"details": "；".join(exc.problems)},
            )
        )
    except PromptOverwriteRequiredError as exc:
        return ToolOutcome(problem=_prompt_overwrite_problem(exc))
    except OperationNotAdmittedError as exc:
        return ToolOutcome(problem=_not_admitted_problem(exc))
    except TextOutputTruncatedError as exc:
        return ToolOutcome(problem=truncation_problem(exc))
    except VideoRequestFactsUnavailableError as exc:
        return ToolOutcome(problem=video_facts_problem(exc.failure, str(exc)))
    except PromptAuthoringInputError as exc:
        return ToolOutcome(
            problem=ToolProblem(exc.code, str(exc), action=GenerationAction.FIX_INPUT, params=dict(exc.params))
        )
    except UnexpectedTextGenerationError as exc:
        return ToolOutcome(problem=_unexpected_text_failure_problem(str(exc), exc))
    except DraftQuarantinedError as exc:
        return ToolOutcome(problem=_draft_generation_problem(str(exc), exc.count))
    except TextGenerationError as exc:
        return ToolOutcome(problem=ToolProblem("generation_refused", str(exc)))
    except NoAvailableProviderError as exc:
        return ToolOutcome(problem=no_available_provider_problem(exc))
    except ModelNotInCatalogError as exc:
        return ToolOutcome(problem=model_not_in_catalog_problem(exc))
    except Exception as exc:
        return ToolOutcome(problem=_unexpected_text_failure_problem(f"{operation} 失败: {exc}", exc))


def _draft_generation_problem(detail: str, count: int) -> ToolProblem:
    return ToolProblem("draft_generation_invalid", detail, action=GenerationAction.FIX_INPUT, params={"count": count})


def _unexpected_text_failure_problem(detail: str, cause: BaseException) -> ToolProblem:
    """生成中的意外异常：供应商真正拒绝了内容或输入时归为拒绝（修改输入），其余按任务失败重试，与图片任务一致。"""
    if is_database_failure(cause):
        logging.getLogger(__name__).error("文本生成数据库异常", exc_info=cause)
        return ToolProblem("internal_server_error", "internal_server_error", action=GenerationAction.RETRY)
    if isinstance(cause, DraftViolation) and cause.code == "quarantined" and cause.params is not None:
        count = cause.params.get("count")
        if type(count) is int:
            return _draft_generation_problem(detail, count)
    if is_provider_refusal(cause):
        return ToolProblem("generation_refused", detail)
    return ToolProblem(GenerationProblemCode.TASK_FAILED.value, detail, action=GenerationAction.RETRY)


_TEXT_EPISODE_SCRIPT = "text_episode_script"


_TEXT_DRAMA_SCRIPT_PLAN = "text_drama_script_plan"


_TEXT_NARRATION_SCRIPT_PLAN = "text_narration_script_plan"


_TEXT_REFERENCE_SCRIPT_PLAN = "text_reference_script_plan"


_TEXT_EPISODE_PLAN = "text_episode_plan"


#: 嵌入式宿主在本进程内提交、并在本进程内等待的文本任务：worker 沿用提交方的数据根与服务。
#: 只在内存里，不进任务载荷；没有登记的任务（MCP 提交、重启后的存量任务）按当前配置解析。
_TEXT_TASK_SERVICES: dict[str, tuple[ProjectScope, Services]] = {}


def _queued_generation_problem(problem: ToolProblem) -> GenerationProblem:
    try:
        action = GenerationAction(problem.action) if problem.action is not None else GenerationAction.RETRY
    except ValueError:
        action = GenerationAction.RETRY
    if problem.code == "generation_refused" and problem.action is None:
        action = GenerationAction.FIX_INPUT
    return GenerationProblem(code=problem.code, detail=problem.detail, action=action, params=problem.params or {})


async def _submit_text_task(
    *,
    task_type: str,
    operation: str,
    unit_id: str,
    payload: dict[str, Any],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
    conflict_resource_ids: Sequence[str] = (),
) -> ToolOutcome[Any]:
    """提交一个文本任务。``conflict_resource_ids`` 是与 ``unit_id`` 互斥的其他占用槽：其中有在途任务时一律冲突；
    ``unit_id`` 上的在途任务只在请求事实不同时冲突，相同时并入它。"""
    active = await services.queue.get_active_tasks_for_resources(
        project_name=scope.project_name,
        task_type=task_type,
        resource_ids=list(dict.fromkeys([unit_id, *conflict_resource_ids])),
        user_id=caller.user_id,
    )
    conflicting = next(
        (
            task
            for task in active
            if task.get("resource_id") != unit_id
            or text_task_request_facts(task.get("payload")) != text_task_request_facts(payload)
        ),
        None,
    )
    if conflicting is not None:
        return ToolOutcome(
            problem=ToolProblem(
                "generation_active_task_conflict",
                "generation_active_task_conflict",
                action=GenerationAction.WAIT_FOR_TASK,
                params={"task_id": conflicting["task_id"], "status": conflicting["status"]},
            )
        )
    snapshot = GenerationBatchRequestSnapshot(
        selection=GenerationSelectionMode.EXPLICIT,
        requested=[GenerationBatchRequestedItem(unit_id=unit_id)],
    )
    batch_id = await services.queue.create_generation_batch(
        project_name=scope.project_name,
        operation=operation,
        requested=snapshot,
        blocked=[],
        source=caller.source,
        user_id=caller.user_id,
    )
    try:
        enqueue = await enqueue_task_only(
            project_name=scope.project_name,
            task_type=task_type,
            media_type="text",
            resource_id=unit_id,
            payload=payload,
            source=caller.source,
            user_id=caller.user_id,
            batch_id=batch_id,
            batch_unit_id=unit_id,
            queue=services.queue,
        )
        registered_services = caller.source == "embedded" and not enqueue.get("deduped")
        if registered_services:
            _TEXT_TASK_SERVICES[enqueue["task_id"]] = (scope, services)
        try:
            batch = await services.queue.get_generation_batch(
                project_name=scope.project_name, batch_id=batch_id, user_id=caller.user_id
            )
            if caller.source != "embedded":
                return ToolOutcome(value=batch)
            task = await wait_for_task(enqueue["task_id"], queue=services.queue)
        finally:
            if registered_services:
                _TEXT_TASK_SERVICES.pop(enqueue["task_id"], None)
        if task["status"] == "cancelled":
            problem = problem_from_task_failure(task.get("error_message"), cancelled=True)
            return ToolOutcome(problem=ToolProblem(**problem.model_dump(mode="json")))
        if task["status"] == "failed":
            problem = problem_from_task_failure(task.get("error_message"))
            return ToolOutcome(problem=ToolProblem(**problem.model_dump(mode="json")))
        result = task.get("result") or {}
        if task_type == TEXT_DRAFT_REPAIR_TASK_TYPE:
            return ToolOutcome(value=DraftRepairResult.model_validate(result))
        return ToolOutcome(value=TextGenerationResult(**result))
    except BaseException as exc:
        await cleanup_fresh_generation_batch(
            services.queue,
            project_name=scope.project_name,
            batch_id=batch_id,
            user_id=caller.user_id,
            failure=exc,
        )
        if isinstance(exc, WorkerOfflineError):
            return ToolOutcome(problem=ToolProblem(**enqueue_problem(str(exc)).model_dump(mode="json")))
        if isinstance(exc, ActiveTaskRequestConflict):
            return ToolOutcome(
                problem=ToolProblem(
                    "generation_active_task_conflict",
                    "generation_active_task_conflict",
                    action=GenerationAction.WAIT_FOR_TASK,
                    params={"task_id": exc.existing_task_id},
                )
            )
        raise


async def _execute_text_handler(
    operation: str,
    handler: Callable[..., Awaitable[TextGenerationResult]],
    request: TextGenerationRequest,
    scope: ProjectScope,
    services: Services,
) -> ToolOutcome[TextGenerationResult]:
    return await _run_text_generation(
        operation,
        handler(
            request,
            project_name=scope.project_name,
            projects=services.projects,
            config_resolver=services.capabilities,
        ),
    )


_TextInstructions = Annotated[
    str,
    Field(
        max_length=MAX_INSTRUCTIONS_LEN,
        description=(
            "用户对本次生成的附加指令原文（可选）；原样注入 prompt 末尾的「附加指令」分节，"
            f"遵循强度由正文表达，缺省/空白视同未传，最长 {MAX_INSTRUCTIONS_LEN} 字符"
        ),
    ),
]


_DRY_RUN_DESCRIPTION = "仅返回 prompt，不调用模型"
