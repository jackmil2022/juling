"""Orchestrate script generation, planning and review."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from app.services.generation.generation_result import GenerationAction
from app.services.project.project_manager import is_reference_video_project, ScriptWriteConflict
from app.services.script.script_generator import ScriptGenerator
from app.services.project.draft_workflow import EPISODE_ID_DESCRIPTION, PositiveEpisode
from app.services.tasks.generation_problems import _prompt_overwrite_problem
from app.services.tasks.text_submission import (
    _DRY_RUN_DESCRIPTION,
    _execute_text_handler,
    _not_admitted_problem,
    _run_text_generation,
    _script_overwrite_problem,
    _submit_text_task,
    _TEXT_DRAMA_SCRIPT_PLAN,
    _TEXT_EPISODE_SCRIPT,
    _TEXT_NARRATION_SCRIPT_PLAN,
    _TEXT_REFERENCE_SCRIPT_PLAN,
    _TextInstructions,
)
from app.services.tool_context import (
    CallerContext,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)
from app.services.project.text_generation import (
    confirm_script_review as confirm_script_review_handler,
    generate_drama_script_plan,
    generate_episode_script as generate_episode_script_handler,
    generate_narration_script_plan,
    generate_reference_script_plan,
    OperationNotAdmittedError,
    prepare_reference_script_plan as prepare_reference_script_plan_handler,
    prompt_authoring_preflight,
    PromptOverwriteRequiredError,
    SCOPE_REMOVED_MESSAGE,
    script_plan_preflight,
    ScriptOverwriteRequiredError,
    submit_reference_script_plan as submit_reference_script_plan_handler,
    TextGenerationError,
    TextGenerationRequest,
    TextGenerationResult,
)


class GenerateEpisodeScriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode = Field(description=EPISODE_ID_DESCRIPTION)
    instructions: _TextInstructions | SkipJsonSchema[None] = None
    entry_ids: list[Annotated[str, Field(min_length=1)]] | SkipJsonSchema[None] = Field(
        default=None,
        description="本次编写的范围（分镜 / 单元 id）；省略时为全部待编写条目。点名只划定范围，不授权覆盖已有内容",
    )
    rewrite: bool = Field(
        default=False,
        description="显式重写范围内条目的全部视觉层；省略时补缺，已有的图片 / 视频提示词保留、只补缺失的那一份",
    )
    regenerate: bool = Field(
        default=False,
        description=(
            "仅广告/短片：整份重新生成脚本，替换已有的正式脚本，结果直接成为正式脚本；"
            "不与 entry_ids / rewrite 同用。已有正式脚本且未带有效 overwrite_revision 时返回 script_overwrite 丢失清单"
        ),
    )
    overwrite_revision: str | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "用户确认覆盖的版本：提示词重写取 prompt_overwrite.revision，整份重做取 script_overwrite.revision。"
            "若用户已在界面查看清单并在本轮消息中确认该版本，整份重做直接原样传入，无需再问。"
            "版本不符时不得自动改传新版本。带 sha256-v1: 前缀与裸 hex 两种写法等价；不覆盖已有内容时不必给"
        ),
    )
    dry_run: bool = Field(default=False, description=_DRY_RUN_DESCRIPTION)

    @model_validator(mode="before")
    @classmethod
    def _reject_retired_scope(cls, data: Any) -> Any:
        if isinstance(data, dict) and "scope" in data:
            raise ValueError(SCOPE_REMOVED_MESSAGE)
        return data

    @model_validator(mode="after")
    def _regenerate_is_whole_script(self) -> Self:
        if self.regenerate and (self.entry_ids or self.rewrite):
            raise ValueError("regenerate 整份重做全部条目，不与 entry_ids / rewrite 同用")
        return self

    def text_request(self) -> TextGenerationRequest:
        return TextGenerationRequest(
            episode=self.episode_id,
            instructions=self.instructions,
            entry_ids=tuple(self.entry_ids or ()),
            rewrite=self.rewrite,
            overwrite_revision=self.overwrite_revision,
            dry_run=self.dry_run,
            regenerate=self.regenerate,
        )


class ScriptPlanSourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode = Field(description=EPISODE_ID_DESCRIPTION)
    source: str | SkipJsonSchema[None] = Field(
        default=None, description="可选的项目内源文件相对路径；缺省读取本集派生源文 source/episode_N.txt"
    )


class PrepareReferenceScriptPlanRequest(ScriptPlanSourceRequest):
    instructions: _TextInstructions | SkipJsonSchema[None] = None


class GenerateScriptPlanRequest(PrepareReferenceScriptPlanRequest):
    dry_run: bool = Field(default=False, description=_DRY_RUN_DESCRIPTION)

    def text_request(self) -> TextGenerationRequest:
        return TextGenerationRequest(
            episode=self.episode_id, source=self.source, instructions=self.instructions, dry_run=self.dry_run
        )


class SubmitReferenceScriptPlanRequest(ScriptPlanSourceRequest):
    revision: str = Field(
        pattern=r"^[0-9a-f]{64}$", description="prepare_reference_script_plan 返回的 revision，原样回传"
    )
    plan: dict[str, Any] = Field(description="按准备工具返回的 response_schema 编写的整集规划对象")


async def _active_reference_plan_problem(
    episode: int, scope: ProjectScope, caller: CallerContext, services: Services
) -> ToolProblem | None:
    active = await services.queue.get_active_tasks_for_resources(
        project_name=scope.project_name,
        task_type=_TEXT_REFERENCE_SCRIPT_PLAN,
        resource_ids=[f"episode-{episode}"],
        user_id=caller.user_id,
    )
    if active:
        return ToolProblem(
            "generation_active_task_conflict",
            "本集已有脚本规划任务在运行，请跟踪原任务至结束。",
            action=GenerationAction.WAIT_FOR_TASK,
            params={"task_id": active[0]["task_id"], "status": active[0]["status"]},
        )
    return None


async def prepare_reference_script_plan(
    request: ToolRequest[PrepareReferenceScriptPlanRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    value = request.value
    if problem := await _active_reference_plan_problem(value.episode_id, scope, caller, services):
        return ToolOutcome(problem=problem)
    return await _run_text_generation(
        "prepare_reference_script_plan",
        prepare_reference_script_plan_handler(
            TextGenerationRequest(episode=value.episode_id, source=value.source, instructions=value.instructions),
            project_name=scope.project_name,
            projects=services.projects,
            config_resolver=services.capabilities,
        ),
    )


async def submit_reference_script_plan(
    request: ToolRequest[SubmitReferenceScriptPlanRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
) -> ToolOutcome[TextGenerationResult]:
    value = request.value
    if problem := await _active_reference_plan_problem(value.episode_id, scope, caller, services):
        return ToolOutcome(problem=problem)
    return await _run_text_generation(
        "submit_reference_script_plan",
        submit_reference_script_plan_handler(
            TextGenerationRequest(episode=value.episode_id, source=value.source),
            revision=value.revision,
            plan=value.plan,
            project_name=scope.project_name,
            projects=services.projects,
            config_resolver=services.capabilities,
        ),
    )


class SubmitStoryboardPromptsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode = Field(description=EPISODE_ID_DESCRIPTION)
    base_revision: str = Field(
        pattern=r"^(?:sha256-v1:)?[0-9a-f]{64}$", description="编写前 get_episode_script 返回的正式脚本 revision"
    )
    entry_ids: list[str] = Field(default_factory=list, description="补写范围。省略或为空时，仅处理带待编写标记的分镜")
    visual_output: dict[str, Any] = Field(description="Agent 编写的视觉层对象。使用 dry_run 所给的 segments、scenes 或 shots 结构")


async def submit_storyboard_prompts(
    request: ToolRequest[SubmitStoryboardPromptsRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, Any]]:
    value = request.value
    try:
        project_path = await asyncio.to_thread(services.projects.get_project_path, scope.project_name)
        await asyncio.to_thread(prompt_authoring_preflight, project_path, value.episode_id, entry_ids=value.entry_ids)
        generator = await asyncio.to_thread(ScriptGenerator, project_path, config_resolver=services.capabilities)
        path, ids = await generator.submit_storyboard_prompts(
            value.episode_id, base_revision=value.base_revision, entry_ids=value.entry_ids, visual_output=value.visual_output
        )
    except ScriptWriteConflict as exc:
        return ToolOutcome(problem=ToolProblem("revision_conflict", str(exc)))
    except (TextGenerationError, ValueError, FileNotFoundError) as exc:
        return ToolOutcome(problem=ToolProblem("storyboard_prompts_rejected", str(exc)))
    return ToolOutcome(value={"path": path.relative_to(project_path).as_posix(), "authored_ids": ids})


async def generate_episode_script(
    request: ToolRequest[GenerateEpisodeScriptRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[Any]:
    text_request = request.value.text_request()
    if text_request.dry_run:
        return await _execute_text_handler(
            "generate_episode_script", generate_episode_script_handler, text_request, scope, services
        )
    try:
        await asyncio.to_thread(
            lambda: prompt_authoring_preflight(
                services.projects.get_project_path(scope.project_name),
                text_request.episode,
                entry_ids=text_request.entry_ids,
                rewrite=text_request.rewrite,
                overwrite_revision=text_request.overwrite_revision,
                regenerate=text_request.regenerate,
            )
        )
    except ScriptOverwriteRequiredError as exc:
        return ToolOutcome(problem=_script_overwrite_problem(exc))
    except PromptOverwriteRequiredError as exc:
        return ToolOutcome(problem=_prompt_overwrite_problem(exc))
    except OperationNotAdmittedError as exc:
        return ToolOutcome(problem=_not_admitted_problem(exc))
    except TextGenerationError as exc:
        return ToolOutcome(problem=ToolProblem("generation_refused", str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("internal_error", f"generate_episode_script 失败: {exc}"))
    return await _submit_text_task(
        task_type=_TEXT_EPISODE_SCRIPT,
        operation="generate_episode_script",
        unit_id=f"episode-{text_request.episode}",
        payload=text_request.to_payload(),
        scope=scope,
        caller=_caller,
        services=services,
    )


async def generate_script_plan(
    request: ToolRequest[GenerateScriptPlanRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[Any]:
    text_request = request.value.text_request()
    try:
        project = await asyncio.to_thread(services.projects.load_project, scope.project_name)
        content_mode = project.get("content_mode", "narration")
        if content_mode not in {"narration", "drama", "ad"}:
            raise TextGenerationError(f"不支持的创作类型: {content_mode}")
        await asyncio.to_thread(
            lambda: script_plan_preflight(
                services.projects.get_project_path(scope.project_name),
                project,
                text_request.episode,
                text_request.source,
            )
        )
        if is_reference_video_project(project):
            handler, task_type = generate_reference_script_plan, _TEXT_REFERENCE_SCRIPT_PLAN
        elif content_mode == "narration":
            handler, task_type = generate_narration_script_plan, _TEXT_NARRATION_SCRIPT_PLAN
        else:
            handler, task_type = generate_drama_script_plan, _TEXT_DRAMA_SCRIPT_PLAN
    except OperationNotAdmittedError as exc:
        return ToolOutcome(problem=_not_admitted_problem(exc))
    except TextGenerationError as exc:
        return ToolOutcome(problem=ToolProblem("generation_refused", str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("internal_error", f"generate_script_plan 失败: {exc}"))
    if text_request.dry_run:
        return await _execute_text_handler("generate_script_plan", handler, text_request, scope, services)
    if task_type == _TEXT_REFERENCE_SCRIPT_PLAN and _caller.source == "embedded":
        return ToolOutcome(problem=ToolProblem(
            "reference_script_plan_agent_required",
            "请调用 prepare_reference_script_plan 读取提示词，主 Agent 编写整集后调用 submit_reference_script_plan 送审。",
            action=GenerationAction.FIX_INPUT,
        ))
    return await _submit_text_task(
        task_type=task_type,
        operation="generate_script_plan",
        unit_id=f"episode-{text_request.episode}",
        payload=text_request.to_payload(),
        scope=scope,
        caller=_caller,
        services=services,
    )


class ConfirmScriptReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode = Field(description=EPISODE_ID_DESCRIPTION)
    overwrite_revision: str | SkipJsonSchema[None] = Field(
        default=None,
        description="用户听完丢失清单并同意覆盖后，才传入的令牌，取自 script_overwrite.revision；带 sha256-v1: 前缀与裸 hex 两种写法等价；尚无正式脚本时不必给",
    )


async def confirm_script_review(
    request: ToolRequest[ConfirmScriptReviewRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[TextGenerationResult]:
    return await _run_text_generation(
        "confirm_script_review",
        confirm_script_review_handler(
            request.value.episode_id,
            overwrite_revision=request.value.overwrite_revision,
            project_name=scope.project_name,
            projects=services.projects,
            config_resolver=services.capabilities,
        ),
    )
