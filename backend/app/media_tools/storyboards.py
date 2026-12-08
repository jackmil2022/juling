"""Host-neutral tool for storyboard image generation (narration / drama)."""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

from app.services.artifacts.artifact_activation import (
    ArtifactCurrencyResolver,
    active_artifact_currency_resolver,
    resolve_artifact_episode,
)
from app.services.generation.generation_result import (
    GenerationResultBuilder,
    normalize_requested_ids,
    record_batch_outcomes,
)
from app.utils.async_thread import run_sync_transaction
from app.services.project.resource_paths import resource_relative_path
from app.services.script.script_models import resolve_content_mode
from app.services.script.script_skeleton import ensure_route_skeleton
from app.media_tools.context import (
    GenerationToolValue,
    RequestedIds,
    ScriptFilename,
    generation_batch_submission_outcome,
    generation_result_outcome,
    tool_error,
)
from app.services.admission.storyboard_batch import (
    STORYBOARD_BATCH_OPERATION,
    StoryboardImageBatchPlan,
    plan_storyboard_image_batch,
)
from app.services.tasks.media_submission import submit_media_generation
from app.services.tool_context import CallerContext, ProjectScope, Services, ToolOutcome, ToolRequest

_OPERATION = STORYBOARD_BATCH_OPERATION


class _FailureRecorder:
    """Records storyboard failures to ``storyboards/generation_failures.json``."""

    def __init__(self, output_dir: Path) -> None:
        self.output_path = output_dir / "generation_failures.json"
        self.failures: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def record(self, resource_id: str, resource_type: str, error: str, attempts: int = 3) -> None:
        """Append a failure entry. ``resource_type`` is ``segment`` (narration)
        or ``scene`` (drama) — driven by the script's ``id_field``."""
        with self._lock:
            self.failures.append(
                {
                    "resource_id": resource_id,
                    "type": resource_type,
                    "error": error,
                    "attempts": attempts,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )

    def save(self) -> None:
        if not self.failures:
            return
        with self._lock:
            data = {
                "generated_at": datetime.now(UTC).isoformat(),
                "total_failures": len(self.failures),
                "failures": self.failures,
            }
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            self.output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class GenerateStoryboardsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    script: ScriptFilename = Field(description="剧本纯文件名（不含目录），如 episode_1.json")
    fuse_for_video: bool = Field(default=False, description="为点名分镜的每个时间段生成一张人、景、物融合参考图，显示在参考图位置")
    segment_ids: RequestedIds | SkipJsonSchema[None] = Field(
        default=None,
        description="要生成或重生的分镜 ID（segment_id / scene_id）列表；省略则只选缺参考图的分镜",
    )


async def generate_storyboards(
    request: ToolRequest[GenerateStoryboardsRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
) -> ToolOutcome[GenerationToolValue]:
    try:
        script_filename = request.value.script
        segment_ids = normalize_requested_ids(request.value.segment_ids, field="segment_ids")
        fuse_for_video = request.value.fuse_for_video
        if fuse_for_video and not segment_ids:
            raise ValueError("fuse_for_video requires explicit segment_ids")

        def plan_batch() -> tuple[Path, ArtifactCurrencyResolver, StoryboardImageBatchPlan]:
            script = services.projects.load_script(scope.project_name, script_filename)
            project_dir = services.projects.get_project_path(scope.project_name)

            try:
                project_data = services.projects.load_project(scope.project_name)
            except FileNotFoundError:
                # project.json 缺失时允许降级到空 dict（style 走默认值）；
                # JSON 损坏 / 权限错误等其他异常应该让外层 tool_error 暴露出来，
                # 否则会用空 style 静默继续入队，丢掉了配置。
                project_data = {}

            if project_data:
                # 失配剧本在此被拒：按参考图生视频该读的数组不在剧本里，继续走下去
                # 会落进空结果的假成功，把成因埋掉。project.json 缺失时无生成模式可依，
                # 沿用上面的降级放行。
                ensure_route_skeleton(
                    script, resolve_content_mode(script, project_data), project_data.get("generation_mode")
                )

            resolver = active_artifact_currency_resolver(project_dir, project_data)
            episode = (
                resolve_artifact_episode(
                    project=project_data,
                    script=script,
                    script_filename=script_filename,
                )
                or 1
            )
            plan = plan_storyboard_image_batch(
                project=project_data,
                script=script,
                script_file=script_filename,
                episode=episode,
                resolver=resolver,
                requested_ids=segment_ids,
                fuse_for_video=fuse_for_video,
            )
            return project_dir, resolver, plan

        # 读项目与剧本、建产物时效判定器、按文件内容判定时效都是同步文件读写与哈希
        project_dir, resolver, plan = await run_sync_transaction(plan_batch)
        by_id = plan.states
        specs = plan.task_specs(source=caller.source)
        if fuse_for_video:
            for spec in specs:
                spec.payload = {**(spec.payload or {}), "fuse_for_video": True, "fusion_storyboard_id": spec.resource_id,
                                "previous_storyboard_id": ""}
                spec.resource_id = f"fusion-{spec.resource_id}"
                spec.dependency_resource_id = None
                spec.dependency_group = None
                spec.dependency_index = None

        submitted = await submit_media_generation(
            project_name=scope.project_name,
            source=caller.source,
            user_id=caller.user_id,
            queue=services.queue,
            batch_waiter=caller.batch_waiter,
            operation=_OPERATION,
            preflight=plan.preflight,
            pending_ids=plan.target_ids,
            specs=specs,
            states=by_id,
        )
        if submitted.successes is None or submitted.failures is None:
            return generation_batch_submission_outcome(submitted.batch)
        if specs:
            recorder = _FailureRecorder(project_dir / "storyboards")
            # narration → segment_id / drama → scene_id：``id_field`` 是脚本里
            # 的规范字段名，``"segment"`` / ``"scene"`` 是对应的资源类型。
            resource_type = "segment" if plan.id_field == "segment_id" else "scene"
            for br in submitted.failures:
                recorder.record(br.resource_id.removeprefix("fusion-") if fuse_for_video else br.resource_id,
                                resource_type, br.error or "unknown")
            await run_sync_transaction(recorder.save)

            builder = GenerationResultBuilder.from_preflight(plan.preflight)
            await asyncio.to_thread(
                record_batch_outcomes,
                builder,
                successes=submitted.successes,
                failures=submitted.failures,
                states=None if fuse_for_video else by_id,
                resolver=None if fuse_for_video else resolver,
                unit_id_of=(lambda rid: rid.removeprefix("fusion-")) if fuse_for_video else None,
                fallback_path=None if fuse_for_video else lambda rid: resource_relative_path("storyboards", rid),
            )

            return generation_result_outcome(builder.build(), batch_id=submitted.batch.batch_id)
        return generation_result_outcome(plan.preflight, batch_id=submitted.batch.batch_id)
    except Exception as exc:
        return tool_error(_OPERATION, exc)


__all__ = ["GenerateStoryboardsRequest", "generate_storyboards"]
