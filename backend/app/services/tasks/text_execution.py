"""Execute queued text tasks and serialize worker results."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, is_dataclass
from typing import Any

from pydantic import BaseModel

from app.services.generation.generation_result import encode_generation_problem
from app.utils.data_root_layout import DataRootLayout
from app.services.project.project_manager import ProjectManager
from app.services.workflow.workflow_plan import TEXT_DRAFT_REPAIR_TASK_TYPE
from app.services.project.draft_operations import _execute_draft_repair, RepairDraftRequest
from app.services.tasks.text_submission import (
    _execute_text_handler,
    _queued_generation_problem,
    _TEXT_DRAMA_SCRIPT_PLAN,
    _TEXT_EPISODE_PLAN,
    _TEXT_EPISODE_SCRIPT,
    _TEXT_NARRATION_SCRIPT_PLAN,
    _TEXT_REFERENCE_SCRIPT_PLAN,
    _TEXT_TASK_SERVICES,
)
from app.services.tool_context import ProjectScope, Services
from app.services.project.text_generation import (
    generate_drama_script_plan,
    generate_episode_script as generate_episode_script_handler,
    generate_narration_script_plan,
    generate_reference_script_plan,
    TextGenerationRequest,
    TextGenerationResult,
)


def _text_result_payload(value: TextGenerationResult) -> dict[str, Any]:
    """任务结果里的文本回执：``warnings``、``new_assets`` 与 ``no_pending_authoring`` 只在非空时写入，读侧按 ``result.warnings`` 渲染。"""
    payload: dict[str, Any] = {"message": value.message}
    if value.warnings:
        payload["warnings"] = list(value.warnings)
    if value.new_assets:
        payload["new_assets"] = list(value.new_assets)
    if value.no_pending_authoring:
        payload["no_pending_authoring"] = True
    return payload


async def execute_queued_text_task(
    task: dict[str, Any],
    *,
    services: Services | None = None,
) -> dict[str, Any]:
    """Execute one durable text task through the same host-independent handlers.

    ``services`` 缺省时按当前配置解析（全局生成队列）；嵌入式宿主登记过的任务沿用提交方的协作者。
    """
    payload = task.get("payload") or {}
    registered = _TEXT_TASK_SERVICES.pop(str(task["task_id"]), None)
    if registered is not None:
        scope, services = registered
    else:
        scope = ProjectScope(project_name=str(task["project_name"]), data_root=DataRootLayout.current().root)
        services = services or Services.defaults(await asyncio.to_thread(ProjectManager, scope.data_root))
    task_type = task["task_type"]
    if task_type == TEXT_DRAFT_REPAIR_TASK_TYPE:
        outcome = await _execute_draft_repair(RepairDraftRequest.model_validate(payload), scope, services)
    elif task_type == _TEXT_EPISODE_PLAN:
        # 升级前遗留任务不再触发后端模型，也不修改已完成的账本。
        raise RuntimeError("分集规划已迁移至 Claude Agent，请从当前分集进度继续")
    else:
        request = TextGenerationRequest(
            episode=payload["episode"],
            source=payload.get("source"),
            instructions=payload.get("instructions"),
            dry_run=bool(payload.get("dry_run")),
            entry_ids=tuple(payload.get("entry_ids") or ()),
            rewrite=bool(payload.get("rewrite")),
            overwrite_revision=payload.get("overwrite_revision"),
            regenerate=bool(payload.get("regenerate")),
        )
        handlers = {
            _TEXT_EPISODE_SCRIPT: ("generate_episode_script", generate_episode_script_handler),
            _TEXT_DRAMA_SCRIPT_PLAN: ("generate_script_plan", generate_drama_script_plan),
            _TEXT_NARRATION_SCRIPT_PLAN: ("generate_script_plan", generate_narration_script_plan),
            _TEXT_REFERENCE_SCRIPT_PLAN: ("generate_script_plan", generate_reference_script_plan),
        }
        try:
            operation, handler = handlers[task_type]
        except KeyError as exc:
            raise ValueError(f"unsupported text task_type: {task_type}") from exc
        outcome = await _execute_text_handler(operation, handler, request, scope, services)
    if outcome.problem is not None:
        raise RuntimeError(encode_generation_problem(_queued_generation_problem(outcome.problem)))
    value = outcome.value
    if isinstance(value, TextGenerationResult):
        return _text_result_payload(value)
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    raise RuntimeError("text task returned no result")
