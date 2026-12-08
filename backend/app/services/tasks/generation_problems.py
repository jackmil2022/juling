"""Stable generation diagnostics shared across entry points."""

from __future__ import annotations

from app.integrations.backends.text_backends.base import TextOutputTruncatedError
from app.services.catalog.errors import ModelNotInCatalogError
from app.config.resolver import NoAvailableProviderError
from app.services.generation.generation_result import GenerationAction
from app.services.generation.video_request_facts import VideoRequestFactsFailure
from app.services.admission.video_batch_admission import generation_action_for
from app.services.tool_context import ToolProblem
from app.services.project.text_generation import PromptOverwriteRequiredError


def _prompt_overwrite_problem(exc: PromptOverwriteRequiredError) -> ToolProblem:
    return ToolProblem("prompt_overwrite_required", str(exc), params={"prompt_overwrite": exc.overwrite})


def truncation_problem(exc: TextOutputTruncatedError) -> ToolProblem:
    """文本模型输出被截断：各文本任务同一个问题码，出路是登记最大输出长度（自定义模型）或换一个文本模型。"""
    return ToolProblem(
        "text_output_truncated",
        str(exc),
        action=GenerationAction.CONFIGURE_PROVIDER,
        params={"provider_id": exc.provider_id or exc.provider, "model": exc.model, "custom_model": exc.custom_model},
    )


def no_available_provider_problem(exc: NoAvailableProviderError) -> ToolProblem:
    return ToolProblem(
        f"{exc.media_type}_default_model_not_set",
        str(exc),
        action=GenerationAction.CONFIGURE_DEFAULT_MODEL,
        params={"media_type": exc.media_type},
    )


def model_not_in_catalog_problem(exc: ModelNotInCatalogError) -> ToolProblem:
    """引用的内置模型已不在供应商清单中：沿用任务失败的稳定码与参数，出路是重新选择模型（去配置供应商）。"""
    return ToolProblem(
        exc.code,
        str(exc),
        action=GenerationAction.CONFIGURE_PROVIDER,
        params=dict(exc.params),
    )


def video_facts_problem(failure: VideoRequestFactsFailure, detail: str) -> ToolProblem:
    """视频请求事实解析不出：问题码与参数原样透出，修复指引与批量准入同一映射（多为配置供应商）。"""
    return ToolProblem(
        failure.code,
        detail,
        action=generation_action_for(failure.action),
        params=failure.parameters(),
    )
