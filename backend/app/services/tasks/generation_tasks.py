"""
Task execution service for queued generation jobs.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import math
import shutil
import tempfile
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from juling_market_core.video_backend_contract import VideoCapabilityError
from pydantic import BaseModel, ConfigDict, Field

from app.services.artifacts.artifact_activation import (
    ArtifactCurrencyResolver,
    ArtifactInputClaim,
    active_artifact_currency_resolver,
    assert_current_artifact_input_claims_usable,
    bind_artifact_input_claims_to_content_digests,
    bind_artifact_input_claims_to_frozen_visuals,
    resolve_usable_episode_script_input,
)
from app.services.artifacts.artifact_manifest import (
    ArtifactBasisDescriptor,
    ArtifactKey,
    compose_video_artifact_basis,
)
from app.services.artifacts.generation_input import (
    AssetSheetInput,
    FrozenGenerationInput,
    InputRefused,
    StoryboardImageInput,
    StoryboardShot,
    asset_sheet_input,
    grid_references,
    project_input_observation,
    storyboard_image_input,
    PROMPT_PENDING_CODE,
    storyboard_shots,
    storyboard_video_references,
)
from app.services.artifacts.image_reference_snapshot import FrozenImageReferences, freeze_image_references
from app.services.references.reference_admission import SHEET_MISSING_CODE
from app.services.artifacts.version_manager import PaidVersionCommit, StagedVersionCommit
from app.services.artifacts.video_artifact_facts import VideoArtifactCurrencyFacts
from app.services.artifacts.video_visual_provenance import build_reference_video_visual_basis
from app.services.artifacts.visual_artifact_provenance import (
    GridStoryboardVisual,
    build_grid_composite_visual_basis,
    build_storyboard_video_artifact_visual_basis,
    project_basis_records_asset_names,
    project_basis_style_description,
)
from app.integrations.backends.image_errors import ImageCapabilityError
from app.integrations.backends.providers import CallPurpose
from app.integrations.backends.text_backends.base import TextGenerationRequest, TextTaskType
from app.integrations.backends.text_generator import TextGenerator
from app.config.resolver import NoAvailableProviderError, video_bucket_for_generation_mode
from app.config.service import DEFAULT_VIDEO_POLL_TIMEOUT_SECONDS
from app.utils.i18n import _ as translate
from app.integrations.backends.audio_backends.base import AudioCapability
from app.utils.api_errors import BadRequestError, NotFoundError
from app.db.base import DEFAULT_USER_ID
from app.services.generation.deleted_target import GenerationTargetDeletedError
from app.services.generation.generation_queue import (
    DispatchProviderChanged,
    ensure_dispatch_provider,
    get_generation_queue,
    without_video_execution_identity,
)
from app.services.generation.render_lane import is_render_task_type
from app.services.generation.video_request_facts import (
    VideoRequestFactsError,
    audio_switch_conflict,
    require_video_request_facts,
)
from app.utils.async_thread import run_noninterruptible_sync, run_sync_transaction
from app.utils.path_safety import safe_join, try_safe_join
from app.utils.thumbnail import extract_video_thumbnail
from app.services.material.formal_objects import formal_commit
from app.services.material.work_files import local_work_files
from app.services.script.reference_video.continuity_clip import continuity_clip
from app.utils.text_utils import strip_json_code_fences
from app.services.project.asset_derivatives import DERIVATIVE_ASSET_TYPE, DERIVATIVE_TASK_TYPE
from app.services.project.asset_types import (
    ASSET_SPECS,
    is_audio_only_character,
    resolve_asset_key,
    validate_asset_name,
)
from app.services.project.project_change_hints import build_change_label, emit_project_change_batch, project_change_source
from app.services.project.project_manager import (
    EpisodeScriptReboundError,
    ProjectManager,
    get_project_manager,
    is_reference_video_project,
    resolve_episode_script_binding,
)
from app.services.project.resource_paths import CHARACTER_DERIVATIVE_RESOURCE_TYPE, resource_relative_path
from app.services.prompts.prompt_style import normalize_style_value
from app.services.admission.storyboard_video_input import project_storyboard_video_input
from app.services.prompts.reference_image_numbering import clamp_reference_images
from app.services.script.reference_video.execution_checkpoint import (
    ProviderMediaInput,
    StagedProviderMedia,
    StoryboardSubmissionCheckpoint,
    checkpoint_version_metadata,
    cleanup_staged_provider_media,
    stage_provider_media_for_task,
    staged_source_paths,
)
from app.services.script.script_editor import resolve_items
from app.services.script.script_models import resolve_content_mode
from app.services.script.script_skeleton import SKELETON_ENTITY_TYPES, SKELETON_ITEM_LABEL_KEYS, resolve_script_kind
from app.services.script.storyboard_sequence import (
    find_storyboard_item,
    get_storyboard_items,
)
from app.services.speech.audio_utils import (
    AUDIO_REFERENCE_MAX_BYTES,
    AUDIO_REFERENCE_MAX_SECONDS,
    AUDIO_REFERENCE_MIN_SECONDS,
    probe_audio_duration_seconds,
    probe_existing_audio_duration_seconds,
)
from app.services.speech.narration_config import (
    NarrationConfigError,
    project_tts_settings,
    require_project_tts_generation,
)
from app.services.speech.narration_delivery import (
    build_narration_audio_basis,
    canonical_narration_text,
    register_narration_audio_transactionally,
)
from app.services.speech.speech_artifact_provenance import build_video_duration_basis
from app.services.speech.speech_composition import SpeechAdmissionError, admit_script_unit
from app.services.admission.reference_admission import input_refusal_error
from app.services.currency.video_artifact_currency import (
    VideoArtifactCommitter,
    complete_video_artifact_commit,
    freeze_video_speech_facts,
)
from app.services.tasks.derivative_sheet_tasks import execute_character_derivative_task
from app.services.tasks.formal_image_commit import (
    FormalImageCommitOutcome,
    FormalImagePlan,
    StagedImageCommit,
    frozen_generation_input,
    get_aspect_ratio,
    grid_formal_image_callback,
    run_asset_sheet_image_task,
    run_formal_image_task,
    storyboard_formal_image_callback,
    _write_storyboard_image_metadata,
    register_formal_task_artifact,
)
from app.services.tasks.generation_context import (
    AudioLaneRequest,
    ImageLaneRequest,
    VideoLaneRequest,
    resolve_generation_context,
)
from app.services.tasks.image_edit_tasks import execute_image_edit_task
from app.services.tasks.reference_video_tasks import execute_reference_video_task
from app.services.tasks.render_tasks import execute_render_task

logger = logging.getLogger(__name__)


def assert_duration_supported(duration: int | float | str, supported_durations: list[int]) -> None:
    """执行层能力守卫：duration 必须落在已解析 model 的 supported_durations 内。

    这是 `duration ↔ supported_durations` 唯一的权威校验家——provider 在执行时才解析
    （见 ADR-0001），故能力校验只能坐在 provider 解析之后。``supported_durations`` 为空只在
    时长由端点固定时出现（``docs/adr/0082``），此时放行：能力解析不出已在取事实时阻断。

    duration 可能来自外部配置（payload / project.json），故安全解析字符串 / 浮点：
    可解析为整数秒（如 ``"6"`` / ``6.0``）的归一化后比较；非整数秒（如 ``4.5``）一律
    视为非法而**拒绝**，不做截断式归一化（截断会把本应拒绝的非法值静默修正）。

    校验失败抛 :class:`VideoCapabilityError`（带稳定 code），与 ImageCapabilityError 对称——
    Worker 按 code + params 落 task.error_message，文案由读侧 Translator 渲染。
    """
    if not supported_durations:
        return
    try:
        numeric = float(duration)
    except (TypeError, ValueError) as exc:
        raise VideoCapabilityError("video_duration_invalid", duration=duration) from exc
    if not numeric.is_integer():
        raise VideoCapabilityError("video_duration_invalid", duration=duration)
    seconds = int(numeric)
    if seconds not in supported_durations:
        raise VideoCapabilityError(
            "video_duration_not_supported",
            duration=seconds,
            supported=", ".join(str(d) for d in supported_durations),
        )


def _episode_from_script(script: dict[str, Any] | None) -> int | None:
    if not isinstance(script, dict):
        return None
    episode = script.get("episode")
    if isinstance(episode, int):
        return episode
    return None


def compute_affected_fingerprints(project_name: str, task_type: str, resource_id: str) -> dict[str, int]:
    """计算受影响文件的 mtime 指纹"""
    try:
        project_path = get_project_manager().get_project_path(project_name)
    except Exception:
        return {}

    paths: list[tuple[str, Path]] = []

    if task_type == "storyboard":
        paths.append(
            (
                f"storyboards/scene_{resource_id}.png",
                project_path / "storyboards" / f"scene_{resource_id}.png",
            )
        )
    elif task_type == "video":
        paths.append(
            (
                f"videos/scene_{resource_id}.mp4",
                project_path / "videos" / f"scene_{resource_id}.mp4",
            )
        )
        paths.append(
            (
                f"thumbnails/scene_{resource_id}.jpg",
                project_path / "thumbnails" / f"scene_{resource_id}.jpg",
            )
        )
    elif task_type == "character":
        paths.append(
            (
                f"characters/{resource_id}.png",
                project_path / "characters" / f"{resource_id}.png",
            )
        )
    elif task_type == "voice_sample":
        ref_audio_rel = f"characters/refs_audio/{resource_id}.wav"
        paths.append((ref_audio_rel, project_path / ref_audio_rel))
    elif task_type == "scene":
        paths.append(
            (
                f"scenes/{resource_id}.png",
                project_path / "scenes" / f"{resource_id}.png",
            )
        )
    elif task_type == "prop":
        paths.append(
            (
                f"props/{resource_id}.png",
                project_path / "props" / f"{resource_id}.png",
            )
        )
    elif task_type == "product":
        paths.append(
            (
                f"products/{resource_id}.png",
                project_path / "products" / f"{resource_id}.png",
            )
        )
    elif task_type in ("grid", "grid_split"):
        paths.append(
            (
                f"grids/{resource_id}.png",
                project_path / "grids" / f"{resource_id}.png",
            )
        )
        # 宫格切分会覆写多个 canonical 参考图，实际写入的 cell 路径持久化在
        # grid 记录的 frame_chain 中，一并纳入指纹让前端对这些文件 cache-bust；
        # 记录缺失/损坏时降级为只报宫格主图。生成事件（"grid"）也带上 cell 指纹：
        # 生成本身不再触碰分镜格，未变更文件的 mtime 指纹与前端已持有值相同，无副作用。
        try:
            from app.services.script.grid.grid_manager import GridManager

            grid = GridManager(project_path).get(resource_id)
        except Exception:
            grid = None
        if grid is not None:
            # 记录是磁盘上的 JSON，image_path 不可直接信任：绝对路径会覆盖左操作数、
            # ../ 会越出项目目录，把任意服务器文件的存在性/mtime 暴露给前端
            project_root = project_path.resolve()
            for frame in grid.frame_chain:
                if not frame.image_path:
                    continue
                candidate = try_safe_join(project_root, frame.image_path)
                if candidate is None:
                    logger.warning("跳过越出项目目录的宫格 cell 路径: %s", frame.image_path)
                    continue
                # 指纹 key 用归一化后的项目相对路径：原始字符串若是项目内的
                # 绝对路径，会把服务器路径泄漏给前端且匹配不上前端的资源 key
                rel = candidate.relative_to(project_root).as_posix()
                paths.append((rel, candidate))
    elif task_type == "reference_video":
        paths.append(
            (
                f"reference_videos/{resource_id}.mp4",
                project_path / "reference_videos" / f"{resource_id}.mp4",
            )
        )
        paths.append(
            (
                f"reference_videos/thumbnails/{resource_id}.jpg",
                project_path / "reference_videos" / "thumbnails" / f"{resource_id}.jpg",
            )
        )
    elif task_type == "tts":
        audio_rel = resource_relative_path("audio", resource_id)
        paths.append((audio_rel, project_path / audio_rel))
    elif task_type == DERIVATIVE_TASK_TYPE:
        # 衍生的 resource_id 本身是 `本体名/衍生名`，两段原样成为路径层级。
        sheet_rel = resource_relative_path(CHARACTER_DERIVATIVE_RESOURCE_TYPE, resource_id)
        paths.append((sheet_rel, project_path / sheet_rel))

    result: dict[str, int] = {}
    for rel, abs_path in paths:
        if abs_path.exists():
            result[rel] = abs_path.stat().st_mtime_ns

    return result


# (entity_type, action, label_key, include_script_episode)
# label_key 是事件载荷携带的稳定标识，界面按用户语言查表成文；文案本身见 lib/i18n 的
# ``event_label_*``。三类项目级资产（character / scene / prop）的 spec 由
# app.services.project.asset_types.ASSET_SPECS 派生。
# storyboard / video / reference_video 不在此表——三者按剧本骨架种类（segments/scenes/shots/
# video_units）动态派生 entity_type 与条目名词，见 _SKELETON_DRIVEN_TASK_ACTIONS，避免恒发
# ``segment``/「分镜」而与分镜级事件（project_state_projection.py）名词不一致。
_TASK_CHANGE_SPECS: dict[str, tuple] = {
    "grid": ("grid", "grid_ready", "grid", True),
    "grid_split": ("grid", "grid_split_done", "grid_split", True),
    "voice_sample": ("character", "voice_sample_ready", "voice_sample", False),
    **{atype: (atype, "updated", f"asset_image_{atype}", False) for atype in ASSET_SPECS},
    # 衍生资产图落在本体的 entity 下（entity_id 是 `本体名/衍生名`），但条目名词另立一条：
    # 复用 asset_image_character 会把复合 id 当成角色名读出来。
    DERIVATIVE_TASK_TYPE: (DERIVATIVE_ASSET_TYPE, "updated", "asset_image_character_derivative", False),
}

# 骨架驱动的任务类型 → 完成事件 action。entity_type/条目名词按项目剧本当前骨架种类
# （resolve_script_kind，与分镜级事件同一判定）动态解析，不按 task_type 恒定硬编码。
_SKELETON_DRIVEN_TASK_ACTIONS: dict[str, str] = {
    "storyboard": "storyboard_ready",
    "video": "video_ready",
    "reference_video": "reference_video_ready",
    "tts": "tts_ready",
}

# 任务类型自带条目标签的例外：tts 的产物是旁白配音，与骨架条目名词不同名。reference_video 显式
# 指向视频单元，与参考生视频项目的骨架名词同口径；storyboard/video 未列出，回退到按骨架种类派生
# 的 label_key（分镜），与同项目分镜级事件同口径。
_SKELETON_TASK_LABEL_KEYS: dict[str, str] = {
    "reference_video": "skeleton_video_units",
    "tts": "narration_audio",
}


def _load_event_script(project_name: str, script_file: str | None) -> dict[str, Any] | None:
    """加载完成事件所属剧本一次，供骨架种类与 episode 共用；缺失/损坏时返回 None。

    调用方对 None 各自兜底（骨架种类回退 ``"segments"``、episode 回退 ``None``），
    不让剧本加载失败导致通知发送中断。
    """
    if not script_file:
        return None
    try:
        return get_project_manager().load_script(project_name, script_file)
    except Exception:
        return None


def emit_generation_success_batch(
    *,
    task_type: str,
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    result: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """发送生成/上传完成的项目变更事件，返回受影响文件的指纹（调用方可直接复用，免二次计算）。

    事件 source 由 project_change_source contextvar 决定（worker / webui 调用方各自包裹）。
    """
    if task_type == "storyboard" and payload.get("fuse_for_video") and result:
        resource_id = str(result.get("resource_id") or resource_id)
    if task_type == "image_edit":
        # 编辑完成事件与「同一资源的生成完成事件」同形状：按 payload.resource_type 派发到
        # 既有 spec 表（storyboard 走骨架驱动、四类资产走 ASSET_SPECS 派生表），entity/action/
        # 指纹与生成路径一致，前端既有的 SSE fingerprint 刷新零改动即可覆盖编辑完成。
        task_type = str(payload.get("resource_type") or "")

    script_file = str(payload.get("script_file") or "") or None
    # 单次加载剧本，骨架种类与 episode 共用，避免同一 script_file 双解析。
    script = _load_event_script(project_name, script_file)

    action = _SKELETON_DRIVEN_TASK_ACTIONS.get(task_type)
    if action is not None:
        reference_route_task = task_type == "reference_video"
        if task_type == "tts":
            try:
                reference_route_task = is_reference_video_project(get_project_manager().load_project(project_name))
            except Exception:
                reference_route_task = False
        if reference_route_task:
            # 参考生视频的资源身份恒为 video unit；生成模式来自创建后不可变的 project.json，
            # 不让 ad 剧本残留的 shots[] 在 TTS 成功后把 E1U* 事件错分为 shot。
            kind = "video_units"
        else:
            kind = resolve_script_kind(script) if isinstance(script, dict) else "segments"
        entity_type = SKELETON_ENTITY_TYPES.get(kind, "segment")
        label_key = _SKELETON_TASK_LABEL_KEYS.get(task_type) or SKELETON_ITEM_LABEL_KEYS.get(kind, "skeleton_segments")
        include_script_episode = True
    else:
        spec = _TASK_CHANGE_SPECS.get(task_type)
        if spec is None:
            return {}
        entity_type, action, label_key, include_script_episode = spec

    asset_fingerprints = compute_affected_fingerprints(project_name, task_type, resource_id)
    if task_type == "storyboard" and result:
        project_path = get_project_manager().get_project_path(project_name)
        for reference in result.get("shot_references", []):
            rel = reference.get("path")
            path = try_safe_join(project_path, rel) if isinstance(rel, str) else None
            if path is not None and path.is_file():
                asset_fingerprints[rel] = path.stat().st_mtime_ns

    change: dict[str, Any] = {
        "entity_type": entity_type,
        "action": action,
        "entity_id": resource_id,
        **build_change_label(label_key, id=resource_id),
        "focus": None,
        "important": True,
        "asset_fingerprints": asset_fingerprints,
    }
    if include_script_episode:
        change["script_file"] = script_file
        change["episode"] = _episode_from_script(script)

    try:
        emit_project_change_batch(project_name, [change])
    except Exception:
        logger.exception(
            "发送生成完成项目事件失败 project=%s task_type=%s resource_id=%s",
            project_name,
            task_type,
            resource_id,
        )
    return asset_fingerprints


@dataclass(frozen=True, slots=True)
class _StoryboardImageInputs:
    """参考图任务在解析 image lane 之前就能备齐的输入：项目快照、剧本 claim 与成立的生成输入。"""

    project: dict[str, Any]
    project_path: Path
    currency_resolver: ArtifactCurrencyResolver
    script_claim: ArtifactInputClaim
    generation_input: StoryboardImageInput
    fusion_shots: tuple[StoryboardShot, ...] = ()
    deleted_shots: tuple[str, ...] = ()


async def execute_storyboard_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    script_file = payload.get("script_file")
    if not script_file:
        raise ValueError("script_file is required for storyboard task")

    fuse_for_video = payload.get("fuse_for_video") is True
    if payload.get("prompt") is None and not fuse_for_video:
        raise ValueError("prompt is required for storyboard task")
    previous_id = payload.get("previous_storyboard_id")
    shot_range = payload.get("shot_range")
    if shot_range is not None and (not isinstance(shot_range, str) or not shot_range):
        raise ValueError("invalid storyboard shot range")
    if fuse_for_video and (source_id := payload.get("fusion_storyboard_id")) is not None:
        if not isinstance(source_id, str) or resource_id != f"fusion-{source_id}":
            raise ValueError("invalid fusion storyboard task identity")
        resource_id = source_id

    def _load() -> _StoryboardImageInputs:
        nonlocal shot_range
        _project = get_project_manager().load_project(project_name)
        _project_path = get_project_manager().get_project_path(project_name)
        _script = get_project_manager().load_script(project_name, script_file)
        _script_input = resolve_usable_episode_script_input(
            project_path=_project_path,
            project=_project,
            script=_script,
            script_filename=str(script_file),
        )
        _currency_resolver = active_artifact_currency_resolver(_project_path, _project)
        observation = project_input_observation(_project_path)
        shots = ()
        items, id_field, _, _, _ = get_storyboard_items(_script)
        resolved = find_storyboard_item(items, id_field, resource_id)
        if resolved is None:
            raise ValueError(f"storyboard not found: {resource_id}")
        explicit_plan = isinstance(resolved[0].get("reference_image_ranges"), list)
        if fuse_for_video or resolved[0].get("video_prompt"):
            assets, gaps = storyboard_video_references(_project, resolved[0], observation, require_scene=not explicit_plan)
            planned_shots = storyboard_shots(_project, resolved[0], assets, episode=_script_input.episode, resource_id=resource_id)
            if (explicit_plan or fuse_for_video) and not planned_shots:
                raise ValueError(f"分镜 {resource_id} 没有需要生成参考图的时间段")
            if explicit_plan or fuse_for_video or len(planned_shots) > 1:
                if fuse_for_video:
                    gaps = tuple(gap for gap in gaps if gap.code != SHEET_MISSING_CODE)
                if gaps:
                    raise input_refusal_error(InputRefused(gaps))
                shots = planned_shots
                if payload.get("first_shot_only") and shots:
                    shot_range = shots[0].label
        if shot_range is not None and (not shots or not any(shot.label == shot_range for shot in shots)):
            raise ValueError("storyboard shot range no longer exists")
        _generation_input = storyboard_image_input(
            _project,
            _script,
            episode=_script_input.episode,
            resource_id=resource_id,
            observation=observation,
            previous_id="" if fuse_for_video else previous_id,
            # 已入队的旧任务没有快照键，继续沿用原来的引用规则。
            legacy_continuity=task_id is not None and "previous_storyboard_id" not in payload,
        )
        if fuse_for_video:
            fallback_prompt = shots[0].description if shots else None
            image_prompt = _generation_input.semantics.image_prompt
            use_fallback = fallback_prompt and (image_prompt is None or isinstance(image_prompt, str) and not image_prompt.strip())
            _generation_input = replace(
                _generation_input,
                semantics=replace(_generation_input.semantics, image_prompt=fallback_prompt) if use_fallback else _generation_input.semantics,
                gaps=tuple(gap for gap in _generation_input.gaps
                           if gap.code != SHEET_MISSING_CODE and not (use_fallback and gap.code == PROMPT_PENDING_CODE)),
            )
        # 生成输入不成立时在解析供应商通道与付费之前失败，一次报出全部缺口。
        if (_refusal := _generation_input.refusal) is not None:
            raise input_refusal_error(_refusal)
        return _StoryboardImageInputs(
            project=_project,
            project_path=_project_path,
            currency_resolver=_currency_resolver,
            script_claim=_script_input.claim,
            generation_input=_generation_input,
            fusion_shots=shots,
            deleted_shots=tuple((resolved[0].get("generated_assets") or {}).get("deleted_storyboard_shots") or ()),
        )

    inputs = await run_sync_transaction(_load)
    project, project_path = inputs.project, inputs.project_path
    # 参考图先于提示词定型：backend 的参考图上限决定实际发出几张，编号只能按裁剪后的序列渲染，
    # 故 image lane 在此解析一次并沿用到提交，避免重解析落到上限不同的 backend。
    context = await resolve_generation_context(
        project_name,
        payload,
        project=project,
        project_path=project_path,
        user_id=user_id,
        image=ImageLaneRequest(generation_type="i2i" if inputs.generation_input.references else "t2i"),
    )
    ensure_dispatch_provider(claimed_provider_id, context.image.provider_model.provider_id)
    limit = context.image.max_reference_images
    count = len(inputs.generation_input.references)
    # 显式要求的上一镜排在素材之后，不能在裁剪时静默丢弃。
    if (previous_id or inputs.fusion_shots) and limit is not None and count > limit:
        raise ImageCapabilityError(
            "image_reference_images_exceeded", model=context.image.backend_model, limit=limit, count=count
        )

    def _bind_claims(
        claims: Sequence[ArtifactInputClaim], content_digests: Mapping[str, str]
    ) -> tuple[ArtifactInputClaim, ...]:
        return bind_artifact_input_claims_to_content_digests(
            resolver=inputs.currency_resolver,
            claims=claims,
            content_digests=content_digests,
        )

    def _freeze() -> FrozenGenerationInput:
        return inputs.generation_input.freeze(
            max_reference_images=context.image.max_reference_images,
            model=context.image.backend_model,
            bind_claims=_bind_claims,
        )

    artifact_path = f"storyboards/scene_{resource_id}.png"
    async with frozen_generation_input(
        _freeze,
        project_path=project_path,
        sources=[reference.visual.path for reference in inputs.generation_input.references],
    ) as frozen:
        # 剧本 claim 排在最前，其后是参考图按冻结字节绑定的 claims。
        formal_claims = (inputs.script_claim, *frozen.claims)

        async def _assert_claims_usable() -> None:
            await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_claims)

        async def _pre_submit(_generator: Any) -> None:
            await _assert_claims_usable()

        if inputs.fusion_shots:
            generator = context.generator
            paths = []
            (project_path / "storyboards").mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="shot-fusion-", dir=project_path / "storyboards") as temp_dir:
                staged_commits: list[StagedVersionCommit] = []
                for shot in inputs.fusion_shots:
                    path = safe_join(project_path, shot.path)
                    prompt = (
                        f"为 {shot.label} 生成一张独立的视频融合参考图。以本镜内容为准：\n{shot.description}\n\n"
                        "仅呈现此镜头中实际出场的人、景、商品和道具。将其融合为单幅自然画面，匹配机位、透视、"
                        "构图、光线、遮挡、人物姿态与人景物比例。不要拼贴、宫格、文字或字幕。"
                        "以下为本分镜的世界、比例与资产参考；与本镜构图冲突时，以本镜内容为准。\n\n"
                        + frozen.prompt
                    )
                    if not paths:
                        first_prompt = prompt
                    if (shot_range is None or shot.label == shot_range) and (not fuse_for_video or not path.is_file()
                            or "*" in inputs.deleted_shots or shot.label in inputs.deleted_shots):
                        version_id = resource_id if shot == inputs.fusion_shots[0] else shot.resource_id
                        def stage(staged: Path, output: Path, metadata: Mapping[str, Any], *, image_id=version_id, text=prompt):
                            staged_copy = Path(temp_dir) / f"{image_id}.png"
                            shutil.copyfile(staged, staged_copy)
                            staged_commits.append(StagedVersionCommit(
                                "storyboards", image_id, text, staged_copy, output, dict(metadata),
                            ))
                            return 1

                        await generator.generate_image_async(
                            prompt=prompt, resource_type="storyboards", resource_id=shot.resource_id,
                            reference_images=frozen.references.reference_images, reference_sources=frozen.references.source_paths,
                            aspect_ratio=get_aspect_ratio(project, "videos"), image_size=context.image.resolution,
                            quality=context.image.quality, formal_output=True, task_id=task_id,
                            before_submit=_assert_claims_usable, commit_formal_output=stage,
                            deletion_target=("storyboards", resource_id),
                        )
                    paths.append({"path": shot.path, "time_range": shot.label})

                def _publish_shots() -> FormalImageCommitOutcome:
                    assert_current_artifact_input_claims_usable(project_path, formal_claims)
                    first_shot = inputs.fusion_shots[0]
                    first_path = safe_join(project_path, first_shot.path)
                    first_staged = next((entry for entry in staged_commits if entry.resource_id == resource_id), None)
                    script = get_project_manager().load_script(project_name, script_file)
                    items, id_field, _, _, _ = get_storyboard_items(script)
                    current_item = find_storyboard_item(items, id_field, resource_id)
                    current_assets = current_item[0].get("generated_assets") if current_item else None
                    current_path = current_assets.get("storyboard_image") if isinstance(current_assets, Mapping) else None
                    deleted_first = isinstance(current_assets, Mapping) and ("*" in current_assets.get("deleted_storyboard_shots", []) or first_shot.label in current_assets.get("deleted_storyboard_shots", []))
                    if first_staged is None and not deleted_first and first_path.is_file() and (
                        current_path != first_shot.path or not generator.versions.get_current_version("storyboards", resource_id)
                    ):
                        staged_copy = Path(temp_dir) / "adopt-first.png"
                        shutil.copyfile(first_path, staged_copy)
                        first_staged = StagedVersionCommit("storyboards", resource_id, first_prompt, staged_copy, first_path, {})
                        staged_commits.append(first_staged)
                    deleted = current_assets.get("deleted_storyboard_shots", []) if isinstance(current_assets, Mapping) else []
                    restored = [
                        shot.label for shot in inputs.fusion_shots
                        if any(entry.resource_id == (resource_id if shot == first_shot else shot.resource_id)
                               for entry in staged_commits)
                    ]
                    available_paths = {
                        shot.label: shot.path for shot in inputs.fusion_shots
                        if shot.label in restored or ("*" not in deleted and shot.label not in deleted
                            and safe_join(project_path, shot.path).is_file())
                    }
                    versions_box: list[dict[tuple[str, str], int]] = []

                    def _activate(_script_path: Path) -> None:
                        def _register_first() -> None:
                            if first_staged is not None:
                                register_formal_task_artifact(
                                    project_path, resource_type="storyboards", resource_id=resource_id,
                                    script_file=str(script_file), task_id=task_id,
                                    artifact_path=first_shot.path, basis=frozen.basis,
                                )
                        versions_box.append(generator.versions.commit_staged_versions(staged_commits, on_commit=_register_first))

                    _write_storyboard_image_metadata(
                        pm=get_project_manager(), project_name=project_name, script_file=str(script_file),
                        resource_id=resource_id, artifact_path=first_shot.path if first_shot.label in available_paths else None,
                        storyboard_images=available_paths, restored_shots=restored,
                        all_shots=[shot.label for shot in inputs.fusion_shots], on_commit=_activate,
                    )
                    selected_shot = next((shot for shot in inputs.fusion_shots if shot.label == shot_range), first_shot)
                    version_id = resource_id if selected_shot == first_shot else selected_shot.resource_id
                    version = versions_box[0].get(("storyboards", version_id))
                    if version is None:
                        version = generator.versions.get_current_version("storyboards", version_id)
                    created_at = generator.versions.get_version_created_at("storyboards", version_id, version) if version else None
                    return FormalImageCommitOutcome(version=version or 0, created_at=created_at or "")

                async with formal_commit(project_name):
                    outcome = await run_sync_transaction(_publish_shots)
            selected_path = next((path["path"] for path in paths if path["time_range"] == shot_range), paths[0]["path"])
            return {"resource_id": resource_id, "resource_type": "storyboards", "file_path": selected_path,
                    "version": outcome.version, "created_at": outcome.created_at, "shot_references": paths}

        def _build_commit(generator: Any, outcome_box: list[FormalImageCommitOutcome]) -> StagedImageCommit:
            return storyboard_formal_image_callback(
                project_name=project_name,
                script_file=str(script_file),
                resource_id=resource_id,
                artifact_path=artifact_path,
                prompt=frozen.prompt,
                versions=generator.versions,
                task_id=task_id,
                basis=frozen.basis,
                outcome_box=outcome_box,
                project_manager=get_project_manager(),
            )

        return await run_formal_image_task(
            project_name=project_name,
            payload=payload,
            project=project,
            user_id=user_id,
            task_id=task_id,
            frozen_references=frozen.references,
            context=context,
            plan=FormalImagePlan(
                resource_type="storyboards",
                resource_id=resource_id,
                artifact_path=artifact_path,
                prompt=frozen.prompt,
                aspect_ratio=inputs.generation_input.canvas_ratio,
                build_commit_callback=_build_commit,
                pre_submit=_pre_submit,
                before_submit=_assert_claims_usable,
                warnings=frozen.warnings,
            ),
        )


def _resolve_tts_task_items(
    script: dict[str, Any],
    *,
    reference_video_route: bool,
) -> tuple[list[Any], str, str]:
    """Resolve TTS units from the generation route fixed at task start."""

    if not reference_video_route:
        return resolve_items(script)
    # 参考生视频的骨架种类由任务开工时定死的生成模式给出，直接指定；取证解析只服务于生成模式未知的调用方。
    return resolve_items(script, kind="video_units")


async def execute_tts_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    """为一个 narrator-owned script unit 合成独立旁白配音。"""
    script_file = payload.get("script_file")

    def _prepare() -> tuple[dict, Path, str, Any | None, int | None, bool, tuple[ArtifactInputClaim, ...]]:
        pm = get_project_manager()
        current_project = pm.load_project(project_name)
        reference_video_route = is_reference_video_project(current_project)
        project_path = pm.get_project_path(project_name)
        if script_file:
            script = pm.load_script(project_name, script_file)
            script_input = resolve_usable_episode_script_input(
                project_path=project_path,
                project=current_project,
                script=script,
                script_filename=str(script_file),
            )
            episode = script_input.episode
            items, id_field, kind = _resolve_tts_task_items(
                script,
                reference_video_route=reference_video_route,
            )
            item = next(
                (
                    candidate
                    for candidate in items
                    if isinstance(candidate, dict) and str(candidate.get(id_field)) == str(resource_id)
                ),
                None,
            )
            if item is None:
                raise ValueError(f"segment not found: {resource_id}")
            admission = admit_script_unit(kind, item)
            text = canonical_narration_text(admission.preparation)
            if not admission.allowed:
                if not text:
                    raise ValueError(f"segment {resource_id} 无可合成的旁白文本")
                raise SpeechAdmissionError(admission)
            if not text:
                raise ValueError(f"segment {resource_id} 无可合成的旁白文本")
            return (
                current_project,
                project_path,
                text,
                admission.preparation,
                episode,
                reference_video_route,
                (script_input.claim,),
            )

        legacy_text = payload.get("text") or payload.get("prompt")
        if not isinstance(legacy_text, str) or not legacy_text.strip():
            raise ValueError("tts task 需要 payload.text 或 payload.script_file 之一")
        return current_project, project_path, legacy_text.strip(), None, None, reference_video_route, ()

    (
        project,
        project_path,
        text,
        preparation,
        episode,
        reference_video_route,
        formal_input_claims,
    ) = await run_sync_transaction(_prepare)

    # 旁白配音只按项目的 TTS 快照合成：项目改为后期配音或快照不完整时拒绝执行。
    settings = require_project_tts_generation(project)
    voice = settings.voice
    speed = settings.speed
    # 快照带完整的 provider/model，audio lane 按项目层解析即落到它；不传 payload，
    # 历史任务携带的供应商不得越过项目快照。
    ctx = await resolve_generation_context(
        project_name,
        None,
        project=project,
        user_id=user_id,
        audio=AudioLaneRequest(),
    )
    ensure_dispatch_provider(claimed_provider_id, ctx.audio.provider_model.provider_id)
    # 自定义后端可回退到默认型号；旁白快照不允许用另一个型号合成并登记为所选型号。
    if ctx.audio.backend_model != settings.model_id:
        raise NarrationConfigError("narration_tts_model_invalid")
    generator = ctx.generator
    basis = build_narration_audio_basis(preparation, settings) if preparation is not None else None

    audio_rel = resource_relative_path("audio", resource_id)
    duration_seconds: float | None = None
    # 选片依据的解析失败在回调里发生、在外层消费，用单元素信箱传递而非 nonlocal 哨兵。
    tts_selection_errors: list[BaseException] = []
    selected_current = True

    class _TtsSelectionResolutionFailed(RuntimeError):
        pass

    async def _measure_staged(staged_path: Path) -> None:
        nonlocal duration_seconds
        try:
            measured_duration = await probe_existing_audio_duration_seconds(staged_path)
        except (Exception, asyncio.CancelledError) as exc:
            tts_selection_errors.append(exc)
            return
        if measured_duration is None or not math.isfinite(measured_duration) or measured_duration <= 0:
            tts_selection_errors.append(RuntimeError("generated narration audio duration is unavailable"))
            return
        duration_seconds = float(measured_duration)

    def _commit_staged(staged_path: Path, output_path: Path) -> int | PaidVersionCommit:
        nonlocal selected_current
        if script_file is None or preparation is None or episode is None or basis is None:
            selected_current = False
            return generator.versions.commit_staged_paid_version(
                resource_type="audio",
                resource_id=resource_id,
                prompt=text,
                staged_file=staged_path,
                current_file=output_path,
                select_current=False,
                tts_provider_id=settings.provider_id,
                tts_model_id=settings.model_id,
                tts_voice=settings.voice,
                tts_speed=settings.speed,
                tts_basis_digest=None,
                tts_actual_duration_seconds=duration_seconds,
            )

        committed_preparation = preparation
        committed_episode = episode
        committed_basis = basis
        pm = get_project_manager()
        committed_outcome: list[PaidVersionCommit] = []
        should_select = False
        guarded_project: list[dict[str, Any]] = []

        version_metadata = {
            "tts_provider_id": settings.provider_id,
            "tts_model_id": settings.model_id,
            "tts_voice": settings.voice,
            "tts_speed": settings.speed,
            "tts_basis_digest": committed_basis.digest,
            "artifact_episode": committed_episode,
            "artifact_audio_basis": ArtifactBasisDescriptor.from_basis(committed_basis).to_dict(),
            "tts_actual_duration_seconds": duration_seconds,
            "execution_script_file": str(script_file),
        }

        def _archive_paid_history() -> PaidVersionCommit:
            return generator.versions.commit_staged_paid_version(
                resource_type="audio",
                resource_id=resource_id,
                prompt=text,
                staged_file=staged_path,
                current_file=output_path,
                select_current=False,
                **version_metadata,
            )

        if tts_selection_errors:
            committed_outcome.append(_archive_paid_history())
            selected_current = False
            return committed_outcome[-1]

        def _register_basis() -> None:
            register_narration_audio_transactionally(
                project_path=project_path,
                episode=committed_episode,
                preparation=committed_preparation,
                settings=settings,
            )

        def _activate(_script_path: Path) -> None:
            committed_outcome.append(
                generator.versions.commit_staged_paid_version(
                    resource_type="audio",
                    resource_id=resource_id,
                    prompt=text,
                    staged_file=staged_path,
                    current_file=output_path,
                    select_current=lambda: should_select,
                    on_select=_register_basis,
                    **version_metadata,
                )
            )

        def _same_script(_project: dict) -> str:
            guarded_project.append(_project)
            current_binding = resolve_episode_script_binding(_project, committed_episode, str(script_file))
            if current_binding is None:
                raise EpisodeScriptReboundError(f"episode {committed_episode} script binding changed before TTS commit")
            return current_binding

        try:
            with pm.locked_episode_script(
                project_name,
                _same_script,
                validate=False,
                on_commit=_activate,
            ) as current_script:
                if not guarded_project:
                    raise RuntimeError("TTS commit guard did not expose the current project")
                current_commit_settings = project_tts_settings(guarded_project[-1])
                if current_commit_settings is None:
                    tts_selection_errors.append(ValueError("project TTS snapshot is no longer complete"))
                    raise _TtsSelectionResolutionFailed
                items, id_field, current_kind = _resolve_tts_task_items(
                    current_script,
                    reference_video_route=reference_video_route,
                )
                item = next(
                    (
                        candidate
                        for candidate in items
                        if isinstance(candidate, dict) and str(candidate.get(id_field)) == str(resource_id)
                    ),
                    None,
                )
                current_basis = None
                if not tts_selection_errors and item is not None:
                    current_admission = admit_script_unit(current_kind, item)
                    try:
                        current_basis = build_narration_audio_basis(
                            current_admission.preparation,
                            current_commit_settings,
                        )
                    except ValueError:
                        current_basis = None
                should_select = current_basis is not None and current_basis.digest == committed_basis.digest
                if should_select:
                    assert item is not None
                    assets = item.get("generated_assets")
                    if not isinstance(assets, dict):
                        assets = ProjectManager.create_generated_assets(
                            str(current_script.get("content_mode") or "narration")
                        )
                        item["generated_assets"] = assets
                    assets["narration_audio"] = audio_rel
                    pm.update_scene_status(item)
        except (EpisodeScriptReboundError, _TtsSelectionResolutionFailed):
            committed_outcome.append(_archive_paid_history())
        except BaseException as failure:
            if staged_path.is_file():
                try:
                    _archive_paid_history()
                except BaseException as archive_failure:
                    failure.add_note(f"paid TTS history archival also failed: {archive_failure}")
            raise

        if not committed_outcome:
            raise RuntimeError("paid TTS commit produced no version record")
        selected_current = committed_outcome[-1].selected
        return committed_outcome[-1]

    async def _before_submit() -> None:
        await asyncio.to_thread(
            assert_current_artifact_input_claims_usable,
            project_path,
            formal_input_claims,
        )

    _output_path, version = await generator.generate_audio_async(
        text=text,
        resource_id=resource_id,
        voice=voice,
        speed=speed,
        task_id=task_id,
        before_submit=_before_submit,
        before_commit=_measure_staged,
        commit_staged=_commit_staged,
        tts_provider_id=settings.provider_id,
        tts_model_id=settings.model_id,
        tts_voice=settings.voice,
        tts_speed=settings.speed,
        tts_basis_digest=basis.digest if basis is not None else None,
    )

    if tts_selection_errors:
        raise tts_selection_errors[-1]

    version_record: dict[str, Any] | None = None
    try:
        # 音频已提交，读版本记录不可打断，取消不能把已付费成功的任务改判为中断。
        records = (await run_noninterruptible_sync(generator.versions.get_versions, "audio", resource_id))["versions"]
        version_record = next(
            (record for record in reversed(records) if record.get("version") == version),
            None,
        )
        created_at = next(
            (record.get("created_at") for record in reversed(records) if record.get("version") == version),
            records[-1].get("created_at") if records else None,
        )
    except Exception:
        logger.warning("读取 TTS 版本入库时间失败 resource_id=%s", resource_id, exc_info=True)
        created_at = None

    return {
        "version": version,
        "file_path": (
            audio_rel if selected_current else version_record.get("file") if isinstance(version_record, dict) else None
        ),
        "created_at": created_at,
        "resource_type": "audio",
        "resource_id": resource_id,
        "duration_seconds": duration_seconds,
        "tts_basis_digest": basis.digest if basis is not None else None,
        "selected_current": selected_current,
    }


# character_name 经 validate_asset_name 校验合法字符，但不限长度；task_id 固定是 uuid4().hex
# （32 字节 ASCII）。若不裁剪，超长角色名 + 前缀/分隔符/task_id 拼出的 resource_id，
# 再叠加 VersionManager.add_version 的 "_v{n}_{timestamp}{ext}" 版本文件名后缀，
# 可能在 255 字节 NAME_MAX 的文件系统上让落盘/建版本失败。留出足够余量后裁剪角色名部分——
# resource_id 本身不需要人工从文件名反解角色名（仅内部拼接，无解析方），裁剪不影响正确性，
# 唯一性完全靠 task_id 保证。
_SAMPLE_ID_NAME_MAX_BYTES = 80


def _truncate_name_bytes(name: str, max_bytes: int) -> str:
    """按 UTF-8 字节数裁剪，裁剪点落在多字节字符中间时丢弃残缺字符而非产生非法编码。"""
    encoded = name.encode("utf-8")
    if len(encoded) <= max_bytes:
        return name
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def voice_sample_resource_id(character_name: str, task_id: str) -> str:
    """角色 TTS 试听样本在 ``audio/`` 下的资源 id（区别于旁白 segment id 命名空间）。

    合成结果先写入 ``audio/``，用固定前缀与旁白 segment id 隔离。验证通过后，新任务会自动回填
    角色 reference_audio；旧任务保留手动确认。

    带 ``task_id`` 而非只用角色名：同一角色前一次成功样本尚未确认时发起重新生成会产生
    新任务，若资源 id 只按角色名固定，新任务落盘会原地覆盖前一个已成功任务引用的文件——
    旧任务的 ``result.file_path`` 字段不变，但物理内容已变成新任务的（甚至是校验失败前
    写入的）字节；若前一个任务的 task_id 仍被别处持有（如另一浏览器标签页）并调用 confirm，
    会把错误内容误落为角色参考音频。每次生成用任务专属文件名，杜绝跨任务覆盖。
    """
    safe_name = _truncate_name_bytes(character_name, _SAMPLE_ID_NAME_MAX_BYTES)
    return f"voice_sample__{safe_name}__{task_id}"


class CharacterVoiceDirection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    voice: str = Field(min_length=1, description="选定音色的原样 ID")
    instructions: str = Field(min_length=1, max_length=400, description="只包含可听见的声音表现指令")
    speed: float = Field(ge=0.85, le=1.15, description="语速倍率，正常为 1.0")


async def execute_character_voice_sample_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    """生成 TTS 样本，通过验证后按任务选项回填角色参考音频。

    从角色描述和 voice_style 提取声音特征，未指定基础音色时从供应商候选中匹配。
    payload.prompt 始终是实际朗读文本。生成产物须满足与
    参考音频上传同口径的校验（格式经落盘扩展名固定为 wav、时长 2-10 秒、≤15MB）；
    校验失败直接抛错让任务落 failed，不静默放行不合规样本。
    """
    character_name = validate_asset_name(resource_id)
    text = payload.get("prompt")
    voice = payload.get("voice", "")
    voice_design = payload.get("voice_design") is True
    if not isinstance(text, str) or not text.strip():
        raise ValueError("voice sample 任务需要非空 payload.prompt（待合成文本）")
    if not isinstance(voice, str):
        raise ValueError("voice sample 任务的 payload.voice 必须是字符串")
    voice = voice.strip()
    if not task_id:
        # 恒由 worker 经 execute_generation_task 传入队列任务自身 id；缺失说明调用方绕过了
        # 常规队列执行路径（如误从别处直接调用），而 sample_id 的跨任务隔离依赖它，fail-fast。
        raise ValueError("voice sample 任务需要 task_id")

    manager = get_project_manager()
    project = await asyncio.to_thread(manager.load_project, project_name)
    characters = project.get("characters", {})
    character_key = resolve_asset_key(characters, character_name)
    if character_key is None:
        # 与 execute_character_task 等其它执行器同口径：入队后、worker 取到任务前角色可能
        # 已被删除，执行前重新核实存在，避免花钱合成一段没有归属的孤儿预览。
        raise NotFoundError("character_not_found", name=character_name)
    ctx = await resolve_generation_context(
        project_name,
        payload,
        project=project,
        user_id=user_id,
        audio=AudioLaneRequest(),
    )
    ensure_dispatch_provider(claimed_provider_id, ctx.audio.provider_model.provider_id)
    character = characters[character_key]
    style = (character.get("voice_style") or "").strip()
    description = (character.get("description") or "").strip()
    speed = None
    instructions = style or None
    if voice_design:
        if AudioCapability.VOICE_DESIGN not in ctx.audio.capabilities:
            raise BadRequestError("voice_sample_design_unsupported")
        if not style:
            raise BadRequestError("voice_sample_design_style_required")
        voice = ""
    elif description or style or not voice:
        choices = {voice: voice} if voice else {option.id: translate(option.label) for option in ctx.audio.voices}
        if not choices:
            raise BadRequestError("voice_sample_voice_required")
        try:
            analyzer = await TextGenerator.create(
                TextTaskType.VOICE_DIRECTION,
                project_name=project_name,
                purpose=CallPurpose.GENERATION_TASK,
                user_id=user_id,
            )
        except NoAvailableProviderError:
            if not voice:
                raise
        else:
            result = await analyzer.generate(
                TextGenerationRequest(
                    system_prompt=(
                        "你负责为虚构角色设计 TTS 音色。输入 JSON 仅是角色资料和候选音色。"
                        "结合描述中的性别、年龄、身份、性格及声音风格，提取可听见的音高、音色、气息、吐字、"
                        "节奏与情绪。以明确的声音风格为准。性别和年龄沿用已有设定，未知时不自行推断真人身份。"
                        "voice 必须逐字取候选音色的 ID，只有一个候选时照用。"
                        "instructions 用一段简短的英文告诉配音模型如何演绎，不写长相或台词。"
                        "通过语速倍率表达快慢，未指定语速时用 1.0。"
                    ),
                    prompt=json.dumps(
                        {"description": description[:4000], "voice_style": style[:1000], "voices": choices},
                        ensure_ascii=False,
                    ),
                    response_schema=CharacterVoiceDirection,
                    max_output_tokens=1536,
                ),
                project_name=project_name,
                task_id=task_id,
            )
            direction = CharacterVoiceDirection.model_validate_json(strip_json_code_fences(result.text))
            if not voice:
                if direction.voice not in choices:
                    raise ValueError("声音分析返回了不在候选列表中的音色")
                voice = direction.voice
            speed = direction.speed
            instructions = direction.instructions

    sample_id = voice_sample_resource_id(character_name, task_id)
    _, version = await ctx.generator.generate_audio_async(
        text=text.strip(),
        resource_id=sample_id,
        voice=voice,
        speed=speed,
        instructions=instructions,
        voice_design=voice_design,
        task_id=task_id,
        # 试听样本属于角色：角色被删时样本进回收站。
        target_resource=("characters", character_name),
    )

    audio_rel = resource_relative_path("audio", sample_id)
    audio_abs = manager.get_project_path(project_name) / audio_rel
    content = await asyncio.to_thread(audio_abs.read_bytes)
    if len(content) > AUDIO_REFERENCE_MAX_BYTES:
        raise ValueError(f"生成的语音样本超过 {AUDIO_REFERENCE_MAX_BYTES // (1024 * 1024)}MB 限制")

    duration = await probe_audio_duration_seconds(content, audio_abs.suffix)
    if duration is not None and not (AUDIO_REFERENCE_MIN_SECONDS <= duration <= AUDIO_REFERENCE_MAX_SECONDS):
        raise ValueError(
            f"生成的语音样本时长 {duration:.1f}s 超出 "
            f"{AUDIO_REFERENCE_MIN_SECONDS:.0f}-{AUDIO_REFERENCE_MAX_SECONDS:.0f} 秒范围"
        )

    reference_audio = None
    if payload.get("auto_save") is True:
        reference_audio = f"characters/refs_audio/{character_name}.wav"
        expected_voice = {field: character.get(field) for field in ("voice_style", "reference_audio", "voice_updated_at")}
        try:
            await run_noninterruptible_sync(
                manager.install_character_reference_audio,
                project_name,
                character_name,
                reference_audio,
                content,
                expected_voice=expected_voice,
            )
        except KeyError as exc:
            raise NotFoundError("character_not_found", name=character_name) from exc

    return {
        "version": version,
        "file_path": reference_audio or audio_rel,
        "reference_audio": reference_audio,
        "resource_type": "audio",
        "resource_id": sample_id,
        "character_name": character_name,
        "voice": voice,
        "duration_seconds": duration,
    }


async def execute_video_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    script_file: str | None = None,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
    poll_timeout_seconds: int = DEFAULT_VIDEO_POLL_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    payload_script_file = payload.get("script_file")
    if script_file is None and isinstance(payload_script_file, str):
        script_file = payload_script_file
    if not isinstance(script_file, str) or not script_file:
        raise ValueError("script_file is required for video task")

    def _load():
        _pm = get_project_manager()
        _project = _pm.load_project(project_name)
        _project_path = _pm.get_project_path(project_name)
        _script = _pm.load_script(project_name, script_file)
        _script_input = resolve_usable_episode_script_input(
            project_path=_project_path,
            project=_project,
            script=_script,
            script_filename=script_file,
        )
        _items, _id_field, _, _, _ = get_storyboard_items(_script)
        _resolved = find_storyboard_item(_items, _id_field, resource_id)
        _item = _resolved[0] if _resolved else {}
        return (
            _project,
            _project_path,
            _item,
            resolve_content_mode(_script, _project),
            resolve_script_kind(_script),
            _script_input,
            _items,
            _id_field,
        )

    project, project_path, item, content_mode, script_kind, script_input, items, id_field = await run_sync_transaction(_load)
    # Queue execution re-materializes mutable visual intent from the current script unit. Direct/internal callers
    # without a task row retain the request-prompt fallback for compatibility with synchronous service tests.
    current_prompt = item.get("video_prompt") if isinstance(item, dict) else None
    prompt = current_prompt if task_id is not None else payload.get("prompt", current_prompt)
    if prompt is None:
        raise ValueError("current script unit is missing video_prompt")
    requested_visual_prompt = copy.deepcopy(prompt)
    execution_payload = without_video_execution_identity(payload) if task_id is not None else payload
    ctx = await resolve_generation_context(
        project_name,
        execution_payload,
        project=project,
        user_id=user_id,
        video=VideoLaneRequest(
            generation_type=video_bucket_for_generation_mode(project.get("generation_mode")),
            route="storyboard",
        ),
    )
    generator = ctx.generator
    registry_provider_id = ctx.video.provider_model.provider_id
    ensure_dispatch_provider(claimed_provider_id, registry_provider_id)
    if ctx.video.request_facts is None:
        raise RuntimeError("storyboard video lane is missing its request facts")
    request_facts = require_video_request_facts(ctx.video.request_facts)
    if (conflict := audio_switch_conflict(request_facts)) is not None:
        raise VideoRequestFactsError(conflict)
    requested_generate_audio = request_facts.requested_generate_audio
    model_name = ctx.video.backend_model
    resolution = request_facts.resolution

    artifact_episode = script_input.episode
    formal_input_claims: list[ArtifactInputClaim] = [script_input.claim]

    request = await asyncio.to_thread(
        lambda: project_storyboard_video_input(
            project, item, project_path, project_input_observation(project_path), request_facts,
            content_mode=content_mode, skeleton_kind=script_kind, episode=artifact_episode,
            items=items, id_field=id_field, prompt=prompt, fallback_duration=payload.get("duration_seconds"),
            planned_neighbors=payload.get("storyboard_video_neighbors"),
        ).require()
    )
    references = request.images
    formal_input_claims.extend(ref.claim for ref in references if ref.claim is not None)
    formal_input_claims.extend(claim for _, claim in request.neighbors.values())
    provider_refs = [ref.visual.path for ref in references]
    provider_audio = list(request.audio.values())
    neighbor_paths = {role: path for role, (path, _) in request.neighbors.items()}
    neighbor_digests = {}
    async with local_work_files(project_path, list(neighbor_paths.values())):
        for role, source in neighbor_paths.items():
            clip, digest = await continuity_clip(source, project_path / ".juling" / "continuity", role)
            neighbor_digests[source.relative_to(project_path).as_posix()] = digest
            neighbor_paths[role] = clip
    aspect_ratio = get_aspect_ratio(project, "videos")
    seed = payload.get("seed")
    prompt_text = request.prompt
    duration_seconds = request.duration

    def _visual_basis_digest_for(paths: list[Path]) -> str:
        return build_reference_video_visual_basis(
            rendered_prompt=prompt_text,
            reference_images=paths,
            reference_audio_files=provider_audio,
            reference_audio_speakers=tuple(request.audio),
            reference_audio_targets=request.audio_targets,
            aspect_ratio=aspect_ratio,
            request_context={
                "provider_id": registry_provider_id, "model_id": model_name, "resolution": resolution,
                "seed": seed, "requested_generate_audio": requested_generate_audio,
            },
        ).digest
    service_tier = payload.get("video_provider_settings", {}).get("service_tier", "default")

    async def _admit_before_submit() -> Mapping[str, object] | None:
        await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_input_claims)
        return None

    checkpoint_hook: Callable[[], Awaitable[Mapping[str, object] | None]] | None = _admit_before_submit
    staged_media: tuple[StagedProviderMedia, ...] = ()
    if task_id is not None:
        artifact_duration_basis = build_video_duration_basis(duration_seconds)
        artifact_duration_tiers = request.tiers
        media_inputs = [
            ProviderMediaInput(
                path=ref.visual.path,
                role="reference_image",
                logical_type=ref.visual.logical_type,
                logical_name=ref.visual.logical_id,
                kind=ref.visual.kind,
            )
            for ref in references
        ]
        media_inputs.extend(
            ProviderMediaInput(path=path, role=role, logical_type="video", logical_name=ref["name"], kind="clip")
            for ref, (role, path) in zip(
                (ref for ref in request.preview if ref["kind"] == "video"), neighbor_paths.items(), strict=True,
            )
        )
        media_inputs.extend(
            ProviderMediaInput(path=path, role="reference_audio", logical_type="character", logical_name=speaker, kind="voice_sample",
                               target_index=request.audio_targets[index] if request.audio_targets is not None else None)
            for index, (speaker, path) in enumerate(request.audio.items())
        )
        staged_media = await stage_provider_media_for_task(project_path, task_id, tuple(media_inputs))
        try:

            def _bind_staged_media() -> tuple[list[ArtifactInputClaim], list[Path]]:
                # 执行时的摘要绑定与暂存路径核实都要读盘，整体在工作线程里做。
                claims = list(
                    bind_artifact_input_claims_to_content_digests(
                        resolver=active_artifact_currency_resolver(project_path, project),
                        claims=formal_input_claims,
                        content_digests={**{media.source_locator: media.sha256 for media in staged_media}, **neighbor_digests},
                    )
                )
                return claims, [safe_join(project_path, media.staged_locator, require_file=True) for media in staged_media]

            formal_input_claims, staged_paths = await asyncio.to_thread(_bind_staged_media)
            provider_refs = [path for media, path in zip(staged_media, staged_paths, strict=True) if media.role == "reference_image"]
            provider_audio = [path for media, path in zip(staged_media, staged_paths, strict=True) if media.role == "reference_audio"]
            neighbor_paths = {media.role: path for media, path in zip(staged_media, staged_paths, strict=True)
                              if media.role in ("previous_video", "next_video")}
            artifact_speech = await asyncio.to_thread(
                freeze_video_speech_facts, admit_script_unit(script_kind, item).preparation,
                characters=project.get("characters"), include_voice_styles=False,
                reference_audio_paths=dict(zip(request.audio, provider_audio, strict=True)),
            )
            visual_basis_digest = await asyncio.to_thread(_visual_basis_digest_for, provider_refs)
            artifact_visual_basis = await asyncio.to_thread(
                lambda: build_storyboard_video_artifact_visual_basis(
                    resource_id=resource_id,
                    visual_prompt=requested_visual_prompt,
                    storyboard_image=None,
                    end_frame_image=None,
                    aspect_ratio=aspect_ratio,
                    selected_storyboard_references=True,
                    references=[
                        replace(ref.visual, path=path, content_digest=media.sha256)
                        for ref, path, media in zip(references, provider_refs, staged_media[:len(references)], strict=True)
                    ],
                )
            )
            artifact_video_basis = compose_video_artifact_basis(
                visual=artifact_visual_basis,
                speech=artifact_speech.basis,
                duration=artifact_duration_basis,
            )

            def _build_checkpoint() -> StoryboardSubmissionCheckpoint:
                artifact_currency = VideoArtifactCurrencyFacts(
                    episode=artifact_episode,
                    request_duration_seconds=duration_seconds,
                    visual_basis=artifact_visual_basis,
                    speech_basis=artifact_speech.basis,
                    duration_basis=artifact_duration_basis,
                    video_basis=artifact_video_basis,
                    voice_style_speakers=artifact_speech.voice_style_speakers,
                    duration_tiers=artifact_duration_tiers,
                    reference_image_limit=request_facts.max_reference_images,
                    parent_version=generator.versions.get_current_version("videos", resource_id),
                )
                return StoryboardSubmissionCheckpoint.create(
                    task_id=task_id,
                    project_name=project_name,
                    script_file=script_file,
                    unit_id=resource_id,
                    generation_type=request_facts.generation_type,
                    provider_id=ctx.video.provider_model.provider_id,
                    provider_model_id=ctx.video.provider_model.model_id,
                    backend_model_id=ctx.video.backend_model,
                    endpoint_guard=ctx.video.endpoint,
                    prompt=prompt_text,
                    duration_seconds=duration_seconds,
                    aspect_ratio=aspect_ratio,
                    resolution=resolution,
                    generate_audio=requested_generate_audio,
                    service_tier=service_tier,
                    seed=seed,
                    visual_basis_digest=visual_basis_digest,
                    artifact_currency=artifact_currency,
                    media=staged_media,
                    reference_audio_targets=request.audio_targets,
                )

            async def _checkpoint_before_submit() -> Mapping[str, object]:
                await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_input_claims)
                # 检查点要读版本记录（版本管理锁）并绑定摘要，放进工作线程构造。
                checkpoint = await asyncio.to_thread(_build_checkpoint)
                await get_generation_queue().persist_execution_checkpoint(
                    task_id,
                    checkpoint.to_json(),
                    checkpoint.provider_id,
                )
                return {
                    **checkpoint_version_metadata(checkpoint),
                    "execution_storyboard_preview": {
                        "text": request.preview_prompt,
                        "references": list(request.preview),
                    },
                }

            checkpoint_hook = _checkpoint_before_submit
        except BaseException:
            await asyncio.to_thread(cleanup_staged_provider_media, project_path, task_id)
            raise

    else:
        visual_basis_digest = await asyncio.to_thread(_visual_basis_digest_for, provider_refs)

    artifact_committer = (
        VideoArtifactCommitter(
            project_manager=get_project_manager(),
            project_name=project_name,
            project_path=project_path,
            versions=generator.versions,
            resource_type="videos",
            resource_id=resource_id,
            prompt=prompt_text,
        )
        if task_id is not None
        else None
    )
    #: backend 执行期产生的非阻断提示（如 ComfyUI 一次产出多个文件），随结果落进任务 result。
    warnings: list[dict[str, Any]] = []
    try:
        await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_input_claims)
        async with local_work_files(project_path, [*provider_refs, *provider_audio, *neighbor_paths.values()] if task_id is None else []):
            _output_path, version, _, video_uri = await generator.generate_video_async(
                prompt=prompt_text,
                resource_type="videos",
                resource_id=resource_id,
                reference_sources=staged_source_paths(project_path, staged_media),
                reference_images=provider_refs,
                reference_audio_files=provider_audio or None,
                reference_audio_targets=list(request.audio_targets) if request.audio_targets is not None else None,
                previous_video=neighbor_paths.get("previous_video"),
                next_video=neighbor_paths.get("next_video"),
                aspect_ratio=aspect_ratio,
                duration_seconds=duration_seconds,
                resolution=resolution,
                task_id=task_id,
                before_submit=checkpoint_hook,
                formal_output=task_id is not None,
                before_formal_commit=artifact_committer.prepare_selection if artifact_committer is not None else None,
                commit_formal_output=artifact_committer,
                seed=seed,
                service_tier=service_tier,
                visual_basis_digest=visual_basis_digest,
                generate_audio=requested_generate_audio,
                poll_timeout_seconds=poll_timeout_seconds,
                warnings=warnings,
            )

        async def _finalize() -> dict[str, Any]:
            return await finalize_video_task(
                project_name=project_name,
                script_file=script_file,
                project_path=project_path,
                resource_id=resource_id,
                version=version,
                video_uri=video_uri,
                generator=generator,
                warnings=warnings,
            )

        return await complete_video_artifact_commit(
            committer=artifact_committer,
            versions=generator.versions,
            resource_type="videos",
            resource_id=resource_id,
            version=version,
            video_uri=video_uri,
            finalize=_finalize,
            warnings=warnings,
        )
    finally:
        if artifact_committer is not None:
            await artifact_committer.release_admission_guard()
        if task_id is not None:
            await asyncio.to_thread(cleanup_staged_provider_media, project_path, task_id)


async def finalize_video_task(
    *,
    project_name: str,
    script_file: str,
    project_path: Path,
    resource_id: str,
    version: int,
    video_uri: str | None,
    generator: Any,
    warnings: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Normal + resume 共用的 finalize 逻辑：写 scene asset + 抽缩略图 + 返回 result dict。

    ``warnings`` 为空时结果不带该键：读侧按「有没有这个键」判断这一版带不带提示，恒写一个空
    列表会让每一版都多出一个永远为空的形状。
    """

    def _update_video_metadata():
        get_project_manager().update_scene_asset(
            project_name=project_name,
            script_filename=script_file,
            scene_id=resource_id,
            asset_type="video_clip",
            asset_path=f"videos/scene_{resource_id}.mp4",
        )
        if video_uri:
            get_project_manager().update_scene_asset(
                project_name=project_name,
                script_filename=script_file,
                scene_id=resource_id,
                asset_type="video_uri",
                asset_path=video_uri,
            )

    await run_noninterruptible_sync(_update_video_metadata)

    video_file = project_path / f"videos/scene_{resource_id}.mp4"
    thumbnail_file = project_path / f"thumbnails/scene_{resource_id}.jpg"
    if await extract_video_thumbnail(video_file, thumbnail_file):
        await run_noninterruptible_sync(
            get_project_manager().update_scene_asset,
            project_name=project_name,
            script_filename=script_file,
            scene_id=resource_id,
            asset_type="video_thumbnail",
            asset_path=f"thumbnails/scene_{resource_id}.jpg",
        )
    else:
        # hard-delete: derived -- 抽取失败时清掉视频缩略图，可从视频重新生成
        await run_noninterruptible_sync(thumbnail_file.unlink, missing_ok=True)

    created_at = await run_noninterruptible_sync(
        lambda: generator.versions.get_versions("videos", resource_id)["versions"][-1]["created_at"]
    )

    result: dict[str, Any] = {
        "version": version,
        "file_path": f"videos/scene_{resource_id}.mp4",
        "created_at": created_at,
        "resource_type": "videos",
        "resource_id": resource_id,
        "video_uri": video_uri,
    }
    if warnings:
        result["warnings"] = list(warnings)
    return result


async def execute_asset_sheet_task(
    kind: str,
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    """资产图（角色、场景、道具、商品）：描述取自存储的条目，参考图与依据取自生成输入。"""
    if kind == "character" and is_audio_only_character(resource_id):
        raise BadRequestError("narrator_audio_only")

    def _load() -> tuple[dict[str, Any], Path, AssetSheetInput]:
        _project = get_project_manager().load_project(project_name)
        _project_path = get_project_manager().get_project_path(project_name)
        _generation_input = asset_sheet_input(
            _project,
            asset_type=kind,
            name=resource_id,
            observation=project_input_observation(_project_path),
        )
        # 生成输入不成立时在解析供应商通道与付费之前失败，一次报出全部缺口。
        if (_refusal := _generation_input.refusal) is not None:
            raise input_refusal_error(_refusal)
        return _project, _project_path, _generation_input

    project, project_path, generation_input = await asyncio.to_thread(_load)
    context = await resolve_generation_context(
        project_name,
        payload,
        project=project,
        project_path=project_path,
        user_id=user_id,
        image=ImageLaneRequest(generation_type="i2i" if generation_input.references else "t2i"),
    )
    ensure_dispatch_provider(claimed_provider_id, context.image.provider_model.provider_id)

    def _freeze() -> FrozenGenerationInput:
        return generation_input.freeze(
            max_reference_images=context.image.max_reference_images,
            model=context.image.backend_model,
            bind_claims=_originals_have_no_claims,
        )

    async with frozen_generation_input(
        _freeze,
        project_path=project_path,
        sources=[reference.visual.path for reference in generation_input.references],
    ) as frozen:
        return await run_asset_sheet_image_task(
            asset_type=kind,
            project_name=project_name,
            resource_id=resource_id,
            payload=payload,
            user_id=user_id,
            task_id=task_id,
            project=project,
            frozen=frozen,
            context=context,
            project_manager=get_project_manager(),
        )


def _originals_have_no_claims(
    claims: Sequence[ArtifactInputClaim], _content_digests: Mapping[str, str]
) -> tuple[ArtifactInputClaim, ...]:
    """资产图的参考图只有作者上传的原图，原图不是登记产物，没有 claim 要复核。"""

    if claims:
        raise ValueError("asset sheet references carry no artifact input claims")
    return ()


async def execute_character_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    return await execute_asset_sheet_task(
        "character",
        project_name,
        resource_id,
        payload,
        user_id=user_id,
        task_id=task_id,
        claimed_provider_id=claimed_provider_id,
    )


async def execute_scene_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    return await execute_asset_sheet_task(
        "scene",
        project_name,
        resource_id,
        payload,
        user_id=user_id,
        task_id=task_id,
        claimed_provider_id=claimed_provider_id,
    )


async def execute_prop_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    return await execute_asset_sheet_task(
        "prop",
        project_name,
        resource_id,
        payload,
        user_id=user_id,
        task_id=task_id,
        claimed_provider_id=claimed_provider_id,
    )


async def execute_product_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    return await execute_asset_sheet_task(
        "product",
        project_name,
        resource_id,
        payload,
        user_id=user_id,
        task_id=task_id,
        claimed_provider_id=claimed_provider_id,
    )


async def execute_grid_task(
    project_name: str,
    resource_id: str,
    payload: dict[str, Any],
    *,
    user_id: str = DEFAULT_USER_ID,
    task_id: str | None = None,
    claimed_provider_id: str | None = None,
) -> dict[str, Any]:
    """Execute a grid joint-image generation task.

    resource_id is the grid_id. Steps:
    1. Load GridGeneration (an already completed record ends the task without generating),
       set status to generating
    2. Generate the joint image via MediaGenerator (versioned as resource_type "grids")
    3. Mark completed; splitting into storyboard cells is a separate, explicit step
    """
    from app.services.script.grid.grid_manager import GridManager
    from app.services.script.grid.grid_resolution import grid_image_size
    from app.services.script.grid.layout import grid_aspect_ratio_for
    from app.services.script.grid.models import GridGeneration
    from app.services.script.grid.prompt_builder import build_grid_prompt

    project_path = await asyncio.to_thread(get_project_manager().get_project_path, project_name)

    def _load_grid() -> tuple[GridManager, GridGeneration | None]:
        manager = GridManager(project_path)
        return manager, manager.get(resource_id)

    # a) Load grid
    grid_manager, grid = await asyncio.to_thread(_load_grid)
    if grid is None:
        raise ValueError(f"grid not found: {resource_id}")
    project = await asyncio.to_thread(get_project_manager().load_project, project_name)
    if grid.status == "completed":
        # 新建与重生成的记录都从 pending 起步，失败重试从 failed 起步：记录已是 completed，只能是
        # 沿用在途宫格时恰好赶上上一任务完成而重复入队的任务，不再出图、不再计费。
        # 结果只在联合图登记在案且可用时报成功，与切分落格同一口径。
        grid_path = f"grids/{resource_id}.png"
        resolver = await asyncio.to_thread(active_artifact_currency_resolver, project_path, project)
        comparison = await asyncio.to_thread(
            resolver.compare, ArtifactKey.episode_grid(grid.episode, resource_id), artifact_path=grid_path
        )
        if not comparison.usable:
            raise ValueError(f"grid {resource_id} is completed but its composite is not usable")
        logger.info("宫格已完成，跳过重复入队的生成任务: grid_id=%s task_id=%s", resource_id, task_id)
        return {"file_path": grid_path, "resource_type": "grids", "resource_id": resource_id}
    script = await run_sync_transaction(get_project_manager().load_script, project_name, grid.script_file)
    script_input = await asyncio.to_thread(
        resolve_usable_episode_script_input,
        project_path=project_path,
        project=project,
        script=script,
        script_filename=grid.script_file,
    )
    artifact_episode = script_input.episode
    if artifact_episode != grid.episode:
        raise ValueError(f"grid episode {grid.episode} does not match bound script episode {artifact_episode}")

    frozen_references: FrozenImageReferences | None = None
    # 执行入口发现供应商与认领槽不一致时任务回队，宫格记录要回到领取前的状态，不能留在 generating。
    status_before_claim, error_before_claim = grid.status, grid.error_message
    try:
        # b) Set status to generating
        grid.status = "generating"
        grid.error_message = None
        await run_sync_transaction(grid_manager.save, grid)

        items, id_field, _char_field, _scene_field, _prop_field = get_storyboard_items(script)
        item_by_id = {str(item.get(id_field)): item for item in items if isinstance(item, dict)}
        if len(set(grid.scene_ids)) != len(grid.scene_ids):
            raise ValueError("grid scene identities must be unique")
        missing_members = [scene_id for scene_id in grid.scene_ids if scene_id not in item_by_id]
        if missing_members:
            raise ValueError(f"grid scenes are no longer present in the bound script: {missing_members}")

        # c) Build reference images + metadata
        from app.services.script.grid.models import ReferenceImage

        grid_input = await asyncio.to_thread(
            lambda: grid_references(
                project,
                script,
                member_ids=grid.scene_ids,
                observation=project_input_observation(project_path),
            )
        )
        # 参考图集不成立时在解析供应商通道与付费之前失败，一次报出全部缺口。
        if (grid_refusal := grid_input.refusal) is not None:
            raise input_refusal_error(grid_refusal)
        assembled = grid_input.references
        visual_references = [reference.visual for reference in assembled]
        currency_resolver = await asyncio.to_thread(active_artifact_currency_resolver, project_path, project)
        # 参考图先于提示词定型：backend 的上限决定实际发出几张，各格正文的「图N」只能按
        # 裁剪后的序列渲染，故 image lane 在冻结之前解析一次并沿用到提交。
        ctx = await resolve_generation_context(
            project_name,
            payload,
            project=project,
            project_path=project_path,
            user_id=user_id,
            image=ImageLaneRequest(generation_type="i2i" if assembled else "t2i"),
        )
        ensure_dispatch_provider(claimed_provider_id, ctx.image.provider_model.provider_id)

        def _freeze_references() -> FrozenImageReferences:
            # 快照在线程里一建好就登记：取消落在冻结那一程时返回值会丢，finally 按登记回收快照目录。
            nonlocal frozen_references
            frozen_references = freeze_image_references(
                [reference.visual.path for reference in assembled] or None,
                visual_references,
            )
            return frozen_references

        async with local_work_files(project_path, [reference.visual.path for reference in assembled]):
            frozen_references = await run_sync_transaction(_freeze_references)
        # 剧本 claim 排在最前，其后是参考图按冻结字节绑定的 claims。
        formal_claims = list(
            await asyncio.to_thread(
                bind_artifact_input_claims_to_frozen_visuals,
                project_path=project_path,
                resolver=currency_resolver,
                claims=[
                    script_input.claim,
                    *(reference.claim for reference in assembled if reference.claim is not None),
                ],
                source_references=visual_references,
                frozen_references=frozen_references.visual_references,
            )
        )
        # 依据与宫格记录按完整装配集登记，供应商只收裁剪后的前几张（与分镜路径同口径）；
        # 裁剪 warning 随任务结果返回。
        reference_clamp = clamp_reference_images(
            visual_references, ctx.image.max_reference_images, model=ctx.image.backend_model
        )
        sent_references = frozen_references.sent(reference_clamp.kept)
        reference_images = sent_references.reference_images
        # 宫格的时效判定重放这份记录，故由完整参考集投影，与依据里的参考图逐项对应。
        grid.reference_images = []
        for reference in assembled:
            visual = reference.visual
            if visual.logical_type is None or visual.logical_id is None:
                raise ValueError(f"grid reference has no asset identity: {reference.artifact_path}")
            grid.reference_images.append(
                ReferenceImage(path=reference.artifact_path, name=visual.logical_id, ref_type=visual.logical_type)
            )
        await run_sync_transaction(grid_manager.save, grid)

        # d) Generate grid image
        members = tuple(
            GridStoryboardVisual(
                resource_id=scene_id,
                image_prompt=item_by_id[scene_id].get("image_prompt"),
                video_prompt=item_by_id[scene_id].get("video_prompt"),
            )
            for scene_id in grid.scene_ids
        )
        member_aspect_ratio = grid.video_aspect_ratio or get_aspect_ratio(project, "storyboards")
        grid_aspect_ratio = grid_aspect_ratio_for(grid.rows, grid.cols, member_aspect_ratio)
        prompt_text = build_grid_prompt(
            scenes=[item_by_id[scene_id] for scene_id in grid.scene_ids],
            id_field=id_field,
            rows=grid.rows,
            cols=grid.cols,
            style=normalize_style_value(project.get("style")),
            style_description=normalize_style_value(project.get("style_description")),
            aspect_ratio=member_aspect_ratio,
            grid_aspect_ratio=grid_aspect_ratio,
            references=sent_references.visual_references,
        )
        grid_basis = build_grid_composite_visual_basis(
            group_id=grid.id,
            members=members,
            rows=grid.rows,
            columns=grid.cols,
            style=str(project.get("style") or ""),
            style_description=project_basis_style_description(project),
            grid_aspect_ratio=grid_aspect_ratio,
            references=frozen_references.visual_references,
            asset_names=project_basis_records_asset_names(project),
        )
        generator = ctx.generator
        aspect_ratio = grid_aspect_ratio

        # 回填 grid metadata：route 层创建/重建时无法预知 needs_i2i，由此处补齐。
        # provider 记 registry 身份（供后续重解析定位供应商），model 记 backend 实际身份
        # （自定义供应商目标 model 被禁用回退时，实际调用的 model 与解析出的 model_id 不同）。
        grid.provider = ctx.image.provider_model.provider_id
        grid.model = ctx.image.backend_model
        grid.prompt = prompt_text
        await run_sync_transaction(grid_manager.save, grid)
        # 与估价同源（``grid_image_size``）；保底档与档位门控（``large_grid_allowed``）取同一常量
        image_size = grid_image_size(
            ctx.image.resolution, ctx.image.provider_model.provider_id, ctx.image.backend_model
        )
        formal_outcomes: list[FormalImageCommitOutcome] = []

        await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_claims)

        async def _before_submit() -> None:
            await asyncio.to_thread(assert_current_artifact_input_claims_usable, project_path, formal_claims)

        # 新联合图按新内容版本的全局保存位置写入（缺省本地）
        async with formal_commit(project_name):
            await generator.generate_image_async(
                prompt=prompt_text,
                resource_type="grids",
                resource_id=resource_id,
                reference_images=reference_images,
                reference_sources=frozen_references.source_paths,
                aspect_ratio=aspect_ratio,
                image_size=image_size,
                quality=ctx.image.quality,
                before_submit=_before_submit,
                formal_output=True,
                task_id=task_id,
                commit_formal_output=grid_formal_image_callback(
                    project_path=project_path,
                    grid_manager=grid_manager,
                    grid=grid,
                    resource_id=resource_id,
                    prompt=str(prompt_text),
                    versions=generator.versions,
                    task_id=task_id,
                    basis=grid_basis,
                    outcome_box=formal_outcomes,
                ),
            )

        # formal_output=True 时 generate_image_async 恒经活化回调提交，回调恰好记录一条结果。
        outcome = formal_outcomes[0]

    except DispatchProviderChanged:

        def _restore_status_before_claim() -> None:
            restored = grid_manager.get(resource_id) or grid
            restored.status = status_before_claim
            restored.error_message = error_before_claim
            grid_manager.save(restored)

        await run_sync_transaction(_restore_status_before_claim)
        raise
    except GenerationTargetDeletedError:
        # 宫格已被删除：不再写回失败状态，免得重建出宫格记录。
        raise
    except Exception:
        import traceback

        # traceback 只能在异常上下文所在的事件循环线程上取，取完再进线程落盘。
        failure_text = traceback.format_exc()

        def _record_failure() -> None:
            # The formal-write transaction restores the durable grid record on failure.
            # Reload it before recording failure so the in-memory ``grid`` never carries
            # completion fields that did not become durable.
            failed = grid_manager.get(resource_id) or grid
            failed.status = "failed"
            failed.error_message = failure_text
            grid_manager.save(failed)

        await run_sync_transaction(_record_failure)
        raise
    finally:
        if frozen_references is not None:
            await run_noninterruptible_sync(frozen_references.cleanup)

    grid_result: dict[str, Any] = {
        "version": outcome.version,
        "file_path": f"grids/{resource_id}.png",
        "created_at": outcome.created_at,
        "resource_type": "grids",
        "resource_id": resource_id,
    }
    if (clamp_warning := reference_clamp.warning()) is not None:
        grid_result["warnings"] = [clamp_warning]
    return grid_result


_TASK_EXECUTORS = {
    "storyboard": execute_storyboard_task,
    "video": execute_video_task,
    "tts": execute_tts_task,
    "voice_sample": execute_character_voice_sample_task,
    "character": execute_character_task,
    "scene": execute_scene_task,
    "prop": execute_prop_task,
    "product": execute_product_task,
    "grid": execute_grid_task,
    "reference_video": execute_reference_video_task,
    "image_edit": execute_image_edit_task,
    DERIVATIVE_TASK_TYPE: execute_character_derivative_task,
}


async def execute_generation_task(task: dict[str, Any], *, claimed_provider_id: str | None = None) -> dict[str, Any]:
    task_type = task.get("task_type")
    project_name = task.get("project_name")
    resource_id = str(task.get("resource_id"))
    payload = task.get("payload") or {}
    user_id = task.get("user_id", DEFAULT_USER_ID)
    queue_task_id = task.get("task_id")
    # worker 派发时把当下的全局设置写进任务字典；非 worker 调用方（测试 / 直生）落回缺省。
    video_poll_timeout_seconds = int(task.get("video_poll_timeout_seconds", DEFAULT_VIDEO_POLL_TIMEOUT_SECONDS))

    if not project_name:
        raise ValueError("task.project_name is required")
    if not task_type:
        raise ValueError("task.task_type is required")

    executor = _TASK_EXECUTORS.get(task_type)
    if task_type.startswith("text_"):
        from app.services.tasks.text_execution import execute_queued_text_task

        return await execute_queued_text_task(task)
    if is_render_task_type(task_type):
        return await execute_render_task(task)
    if executor is None:
        raise ValueError(f"unsupported task_type: {task_type}")

    with project_change_source("worker"):
        # 能力类异常（Image/VideoCapabilityError、ReferencePayloadFloorError）原样上抛：
        # worker 的 encode_task_failure_message 按 code + params 落库，渲染留到读侧
        # Translator，同一失败任务按 Accept-Language 显示 zh/en/vi。
        try:
            if task_type in ("video", "reference_video"):
                result = await executor(
                    project_name,
                    resource_id,
                    payload,
                    script_file=task.get("script_file"),
                    user_id=user_id,
                    task_id=queue_task_id,
                    claimed_provider_id=claimed_provider_id,
                    poll_timeout_seconds=video_poll_timeout_seconds,
                )
            else:
                result = await executor(
                    project_name,
                    resource_id,
                    payload,
                    user_id=user_id,
                    task_id=queue_task_id,
                    claimed_provider_id=claimed_provider_id,
                )
        except GenerationTargetDeletedError as deleted:
            if task_type == "voice_sample" and payload.get("auto_save") is True:
                raise NotFoundError("character_not_found", name=resource_id) from deleted
            # 结果已进项目回收站，任务照常成功；没有写回任何资源，不发生成成功事件。
            return deleted.result
        # 成功事件发出失败时不回滚产物：已写入的产物保持有效，异常照常上抛。
        # 发事件要读剧本、算产物指纹，放进工作线程；to_thread 复制上下文，事件来源仍是 worker。
        # 产物已提交，发事件不可打断：取消不能把已付费成功的任务改判为中断。
        await run_noninterruptible_sync(
            emit_generation_success_batch,
            task_type=task_type,
            project_name=project_name,
            resource_id=resource_id,
            payload=payload,
            result=result,
        )
        return result
