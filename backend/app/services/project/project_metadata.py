"""Project listing and metadata write transactions."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.config.backend_validation import validate_backend_value
from app.config.resolver import ConfigResolver
from app.db import async_session_factory
from app.services.episode.episode_target_duration import (
    EPISODE_TARGET_DURATION_FIELD,
    MAX_EPISODE_TARGET_DURATION,
    MIN_EPISODE_TARGET_DURATION,
    is_valid_episode_target_duration,
)
from app.utils.api_errors import ApiError, BadRequestError, NotFoundError, UnprocessableError
from app.utils.async_thread import run_sync_transaction
from app.services.project.project_change_hints import project_change_source
from app.services.project.project_manager import get_project_manager
from app.services.prompts.style_templates import is_known_template, resolve_template_prompt
from app.services.speech.character_voice import PROJECT_FIELD as CHARACTER_VOICE_BINDING_FIELD
from app.services.speech.character_voice import VALID_CHARACTER_VOICE_BINDINGS
from app.services.speech.narration_config import (
    NARRATION_DELIVERY_FIELD,
    TTS_BACKEND_FIELD,
    TTS_SPEED_FIELD,
    TTS_VOICE_FIELD,
    NarrationConfigError,
    validate_project_narration_config,
)
from app.services.speech.speech_rate import MAX_SPEECH_RATE_UPS, MIN_SPEECH_RATE_UPS, SPEECH_RATE_FIELD, is_valid_speech_rate
from app.services.workflow.workflow_state import ProjectSummary, WorkflowStateService
from app.schemas.projects import CreateProjectRequest, EpisodePatch, UpdateProjectRequest
from app.services.project.episode_display import present_episode_diagnostics
from app.services.project.narration_settings import (
    NarrationSettingsInput,
    new_project_narration_fields,
    validate_tts_backend,
    validate_tts_speed,
)
from app.services.project.project_activity import project_last_activity_at
from app.services.project.project_cover import resolve_project_cover

logger = logging.getLogger(__name__)


def project_status_payload(
    summary: ProjectSummary, project: dict[str, Any], translate: Callable[..., str]
) -> dict[str, Any]:
    """项目级状态负载：项目摘要去掉每集明细。

    列表与详情的 ``status`` 都只给项目粒度——修复标记、资产计数、分集汇总。摘要里的
    每集明细留在服务层，不让 N 个项目的列表驮上 N×集数 的对象；剧集粒度的消费方另经
    剧集接口取。
    """

    return present_episode_diagnostics(summary.model_dump(mode="json", exclude={"episodes"}), project, translate)


# 项目级模型字段：创建时逐一校验并写入 project.json，PATCH 时另加 audio_backend。
# 值形如 provider/model 或裸 provider，空值 = 清除该层、回退下一层。
_PROJECT_BACKEND_FIELDS = (
    "video_backend",
    "video_provider_i2v",
    "video_provider_r2v",
    "image_provider_t2i",
    "image_provider_i2i",
    "default_image_backend",
    "text_backend_simple",
    "text_backend_complex",
    "default_text_backend",
)


def _validated_episode_target_duration(value: int) -> int:
    """把创建 / PATCH 传入的单集目标时长收进硬区间，越界即 422。

    区间与 ``app.services.episode.episode_target_duration`` 的读时守卫、``patch_project`` 的强制转换、
    前端输入校验同一把尺（``is_valid_episode_target_duration``），不在这里另写边界数字。
    """
    if not is_valid_episode_target_duration(value):
        raise UnprocessableError(
            "episode_target_duration_out_of_range",
            min=MIN_EPISODE_TARGET_DURATION,
            max=MAX_EPISODE_TARGET_DURATION,
        )
    return value


def _validated_speech_rate(value: float) -> float:
    """把创建 / PATCH 传入的口播语速估算收进硬区间，越界即 422。

    区间与 ``app.services.speech.speech_rate`` 的读时守卫、前端输入校验同一把尺（``is_valid_speech_rate``），
    不在这里另写边界数字。
    """
    rate = float(value)
    if not is_valid_speech_rate(rate):
        raise UnprocessableError("speech_rate_out_of_range", min=MIN_SPEECH_RATE_UPS, max=MAX_SPEECH_RATE_UPS)
    return rate


def _apply_narration_patch(project: dict, req: UpdateProjectRequest) -> None:
    """写入旁白交付方式与 TTS 快照；改完后 TTS 配音项目仍须带完整快照，否则整次 PATCH 422。

    交付方式不进产物的生成依据：切换交付方式不让已有产物过期，改为后期配音时 TTS 快照保留。
    """

    fields = req.model_fields_set
    try:
        if "narration_delivery" in fields:
            if req.narration_delivery is None:
                raise NarrationConfigError("narration_delivery_required")
            project[NARRATION_DELIVERY_FIELD] = req.narration_delivery
        if TTS_BACKEND_FIELD in fields:
            if req.audio_backend:
                validate_backend_value(req.audio_backend, TTS_BACKEND_FIELD)
                project[TTS_BACKEND_FIELD] = validate_tts_backend(req.audio_backend)
            else:
                project.pop(TTS_BACKEND_FIELD, None)
        # 音色是照供应商文档填的字符串 id；空串 = 清除
        if TTS_VOICE_FIELD in fields:
            voice = (req.narration_voice or "").strip()
            if voice:
                project[TTS_VOICE_FIELD] = voice
            else:
                project.pop(TTS_VOICE_FIELD, None)
        # 配音语速只做正有限数卫生校验，取值范围由各供应商约束
        if TTS_SPEED_FIELD in fields:
            if req.narration_speed is None:
                project.pop(TTS_SPEED_FIELD, None)
            else:
                project[TTS_SPEED_FIELD] = validate_tts_speed(req.narration_speed)
        validate_project_narration_config(project)
    except NarrationConfigError as exc:
        raise UnprocessableError(exc.code) from exc


_NO_ACTIVITY = datetime.min.replace(tzinfo=UTC)


async def list_projects(summaries: WorkflowStateService, _t: Callable[..., str]):
    """列出所有项目，最近有活动的在前。"""

    def _sync():
        manager = get_project_manager()
        projects = []
        last_activity: dict[str, datetime] = {}
        for name in manager.list_projects():
            try:
                # 列举之后被删除的项目不再列出
                if manager.project_exists(name):
                    project = manager.load_project(name)
                    # 一次性预加载每集剧本，喂给 cover + status 两路下游，去除重复 JSON I/O。
                    # key 为 episode['script_file'] 原值（match resolve_project_cover /
                    # 项目摘要投影对 key 的期望）。任何一集加载失败都不影响列表：
                    # 仅跳过入 map，下游消费者自然按"缺失"路径兜底。
                    preloaded_scripts: dict[str, dict] = {}
                    for ep in project.get("episodes") or []:
                        script_file = ep.get("script_file")
                        if not script_file:
                            continue
                        try:
                            preloaded_scripts[script_file] = manager.load_script(name, script_file)
                        except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError) as load_err:
                            # 与 resolve_project_cover / 项目摘要投影对齐：I/O 缺失 +
                            # JSON/schema 解析失败 → 跳过此集，继续预加载其他集；
                            # 非预期异常（RuntimeError/MemoryError 等）让其冒泡到外层 try，走 basic info 兜底行。
                            logger.debug(
                                "list_projects 预加载剧本失败 project=%s script=%s err=%s",
                                name,
                                script_file,
                                load_err,
                            )

                    # 封面走 resolve_project_cover fallback 链：
                    # video_thumbnail → storyboard_image → scene_sheet → character_sheet
                    # —— 同时覆盖参考图生视频（含宫格装配）与参考生视频。
                    thumbnail = resolve_project_cover(manager, name, project, preloaded_scripts=preloaded_scripts)

                    # 阶段与产物计数一律来自项目摘要投影（读时计算，产物口径取产物清单）。
                    # 列表只看清单登记与文件在场：逐件比对规范状态要哈希每个项目的
                    # 全部参考图与引用图，N 个项目的列表付不起这个代价。
                    status = project_status_payload(
                        summaries.get_project_summary(
                            name,
                            preloaded_scripts=preloaded_scripts,
                            currency="registered",
                        ),
                        project,
                        _t,
                    )

                    activity = project_last_activity_at(
                        manager.get_project_path(name), project, preloaded_scripts.values()
                    )
                    if activity is not None:
                        last_activity[name] = activity

                    raw_title = project.get("title")
                    projects.append(
                        {
                            "name": name,
                            # title 缺失/为 None/类型异常时统一归一为空串,前端 i18n
                            # 兜底显示「未命名项目」,确保接口契约始终返回 str。
                            "title": raw_title if isinstance(raw_title, str) else "",
                            "style": project.get("style", ""),
                            "style_template_id": project.get("style_template_id"),
                            "style_image": project.get("style_image"),
                            "thumbnail": thumbnail,
                            "status": status,
                            "last_activity_at": activity.isoformat() if activity is not None else None,
                        }
                    )
            except Exception as e:
                # 出错时返回基本信息
                logger.warning("加载项目 '%s' 元数据失败: %s", name, e)
                projects.append(
                    {"name": name, "title": "", "style": "", "thumbnail": None, "status": {}, "last_activity_at": None}
                )

        # 没有活动时间的项目排在最后，彼此保持按名字的列举顺序。
        projects.sort(key=lambda p: last_activity.get(p["name"], _NO_ACTIVITY), reverse=True)
        return {"projects": projects}

    return await run_sync_transaction(_sync)


async def create_project(req: CreateProjectRequest):
    """创建新项目"""
    try:
        try:
            narration_fields = await new_project_narration_fields(
                NarrationSettingsInput(
                    delivery=req.narration_delivery,
                    audio_backend=req.audio_backend,
                    narration_voice=req.narration_voice,
                    narration_speed=req.narration_speed,
                    provided=frozenset(req.model_fields_set & {TTS_BACKEND_FIELD, TTS_VOICE_FIELD, TTS_SPEED_FIELD}),
                ),
                resolver=ConfigResolver(async_session_factory),
            )
        except NarrationConfigError as exc:
            raise UnprocessableError(exc.code) from exc

        def _sync():
            manager = get_project_manager()
            title = (req.title or "").strip()
            manual_name = (req.name or "").strip()
            if not title and not manual_name:
                raise BadRequestError("title_required")
            project_name = manual_name or manager.generate_project_name(title)

            style_prompt = req.style or ""
            if req.style_template_id:
                if not is_known_template(req.style_template_id):
                    raise BadRequestError("unknown_style_template", template_id=req.style_template_id)
                style_prompt = resolve_template_prompt(req.style_template_id)

            # 模式专属字段互斥：target_duration/brief 仅 ad 可用；
            # ad 不暴露 default_duration、不开放宫格分镜
            content_mode = req.content_mode or "narration"
            if content_mode == "ad":
                if req.default_duration is not None:
                    raise BadRequestError("ad_no_default_duration")
                if req.episode_target_duration is not None:
                    raise BadRequestError("ad_no_episode_target_duration")
                if req.grid_storyboard:
                    raise BadRequestError("ad_grid_not_supported")
            else:
                if req.target_duration is not None:
                    raise BadRequestError("ad_only_field", field="target_duration")
                if req.brief is not None:
                    raise BadRequestError("ad_only_field", field="brief")

            # 与 update 路径对称：校验所有 backend 字段
            for field_name in _PROJECT_BACKEND_FIELDS:
                value = getattr(req, field_name)
                if value:
                    validate_backend_value(value, field_name)

            # 口播语速估算：可选，未填则不落盘（缺省即回退 app.services.speech.speech_rate 的语言默认）。
            # 在 create_project 之前判，越界请求不留下半成品项目目录。
            speech_rate = (
                None
                if req.speech_rate_units_per_second is None
                else _validated_speech_rate(req.speech_rate_units_per_second)
            )
            # 单集目标时长：同理在 create_project 之前判，越界请求不留下半成品项目目录。
            episode_target_duration = (
                None
                if req.episode_target_duration is None
                else _validated_episode_target_duration(req.episode_target_duration)
            )

            try:
                manager.create_project(project_name, content_mode=req.content_mode or "narration")
            except FileExistsError as exc:
                raise BadRequestError("project_exists", name=project_name) from exc
            extras = {field: value for field in _PROJECT_BACKEND_FIELDS if (value := getattr(req, field))}
            if req.model_settings is not None:
                extras["model_settings"] = req.model_settings
            # 生成模式与宫格开关并入 extras 一次性写入，避免 create 后再 load-save 的额外 RMW；
            # 两字段恒写显式值（grid_storyboard 默认 false 也落盘），新项目即 v5 完整形态
            extras["generation_mode"] = req.generation_mode
            extras["grid_storyboard"] = req.grid_storyboard
            if speech_rate is not None:
                extras[SPEECH_RATE_FIELD] = speech_rate
            with project_change_source("webui"):
                project = manager.create_project_metadata(
                    project_name,
                    title or manual_name,
                    style_prompt,
                    req.content_mode,
                    aspect_ratio=req.aspect_ratio,
                    default_duration=req.default_duration,
                    episode_target_duration=episode_target_duration,
                    style_template_id=req.style_template_id,
                    extras=extras or None,
                    target_duration=req.target_duration,
                    brief=req.brief,
                    narration=narration_fields,
                )
            return {"success": True, "name": project_name, "project": project}

        return await run_sync_transaction(_sync)
    except ValueError as e:
        # 项目名 / duration / brief 等配置校验失败，str(e) 只进日志
        logger.warning("创建项目参数错误: name=%s (%s)", req.name or req.title, e)
        raise BadRequestError("project_config_invalid") from e
    except ApiError:
        raise
    except Exception as exc:
        logger.exception("请求处理失败")
        raise ApiError("internal_server_error", status_code=500) from exc


async def update_project(name: str, req: UpdateProjectRequest):
    """更新项目元数据"""
    try:

        def _sync():
            manager = get_project_manager()

            def _mutate(project: dict) -> None:
                # 整段 read-modify-write 在单一 _project_lock 内完成，避免并发 PATCH / 任务回写丢更新
                is_ad = project.get("content_mode") == "ad"
                if req.title is not None:
                    project["title"] = req.title
                if req.style is not None:
                    project["style"] = req.style
                for field in _PROJECT_BACKEND_FIELDS:
                    if field in req.model_fields_set:
                        value = getattr(req, field)
                        if value:
                            validate_backend_value(value, field)
                            project[field] = value
                        else:
                            project.pop(field, None)

                if "video_generate_audio" in req.model_fields_set:
                    if req.video_generate_audio is None:
                        project.pop("video_generate_audio", None)
                    else:
                        project["video_generate_audio"] = req.video_generate_audio
                # 角色声音绑定方式：枚举，null / 空串 = 清除、回落默认（提示词软约束）
                if "character_voice_binding" in req.model_fields_set:
                    binding = (req.character_voice_binding or "").strip()
                    if not binding:
                        project.pop(CHARACTER_VOICE_BINDING_FIELD, None)
                    elif binding in VALID_CHARACTER_VOICE_BINDINGS:
                        project[CHARACTER_VOICE_BINDING_FIELD] = binding
                    else:
                        raise UnprocessableError("character_voice_binding_invalid")
                _apply_narration_patch(project, req)
                # 口播语速估算（阅读单位 / 秒）：宽松硬区间，null = 清除、回退语言默认
                if "speech_rate_units_per_second" in req.model_fields_set:
                    if req.speech_rate_units_per_second is None:
                        project.pop(SPEECH_RATE_FIELD, None)
                    else:
                        project[SPEECH_RATE_FIELD] = _validated_speech_rate(req.speech_rate_units_per_second)
                if "aspect_ratio" in req.model_fields_set and req.aspect_ratio is not None:
                    project["aspect_ratio"] = req.aspect_ratio
                if "grid_storyboard" in req.model_fields_set:
                    if is_ad and req.grid_storyboard:
                        raise BadRequestError("ad_grid_not_supported")
                    # null 与 false 同义：宫格关闭态落盘为显式 false，与创建路径同形态
                    project["grid_storyboard"] = bool(req.grid_storyboard)
                if "default_duration" in req.model_fields_set:
                    # ad 项目对字段出现本身即拒绝（含 null）：与创建路径"禁写字段"契约一致，
                    # 避免 null 走删除分支静默返回 200
                    if is_ad:
                        raise BadRequestError("ad_no_default_duration")
                    if req.default_duration is None:
                        project.pop("default_duration", None)
                    else:
                        project["default_duration"] = req.default_duration
                if "episode_target_duration" in req.model_fields_set:
                    # 与 default_duration 同口径：ad 项目对字段出现本身即拒绝（含 null）
                    if is_ad:
                        raise BadRequestError("ad_no_episode_target_duration")
                    if req.episode_target_duration is None:
                        project.pop(EPISODE_TARGET_DURATION_FIELD, None)
                    else:
                        project[EPISODE_TARGET_DURATION_FIELD] = _validated_episode_target_duration(
                            req.episode_target_duration
                        )
                if "target_duration" in req.model_fields_set:
                    if not is_ad:
                        raise BadRequestError("ad_only_field", field="target_duration")
                    if req.target_duration is None:
                        raise BadRequestError("ad_target_duration_required")
                    project["target_duration"] = req.target_duration
                if "brief" in req.model_fields_set:
                    if not is_ad:
                        raise BadRequestError("ad_only_field", field="brief")
                    project["brief"] = req.brief if req.brief is not None else ""

                if "style_template_id" in req.model_fields_set:
                    if req.style_template_id is None:
                        # 取消模版选择：同时清掉展开的 style prompt，避免遗留孤儿文本
                        project.pop("style_template_id", None)
                        project["style"] = ""
                    else:
                        if not is_known_template(req.style_template_id):
                            raise BadRequestError("unknown_style_template", template_id=req.style_template_id)
                        project["style_template_id"] = req.style_template_id
                        project["style"] = resolve_template_prompt(req.style_template_id)
                        # 强互斥:模版与参考图二选一
                        project.pop("style_image", None)
                        project.pop("style_description", None)

                if req.clear_style_image:
                    # 显式清除自定义参考图，用于"取消风格"流程
                    project.pop("style_image", None)
                    project.pop("style_description", None)

                if "model_settings" in req.model_fields_set:
                    if req.model_settings is None:
                        project.pop("model_settings", None)
                    else:
                        project["model_settings"] = req.model_settings

                if "episodes" in req.model_fields_set and req.episodes is not None:
                    # 合并 episodes：保留现有 episode 的完整数据，仅更新请求中显式提供的字段。
                    # 使用 model_fields_set（而非 exclude_none）判断字段是否显式出现，使得
                    # 传 null 可用于清空对应字段。可写字段由 EpisodePatch 自身界定（extra="ignore"）：
                    # 读时计算的每集统计字段不在模型上，请求里带了也进不来。title 同样不可写：
                    # 它以剧本顶层 title 为唯一真相源，经 _apply_episode_sync 单向同步进
                    # episodes[].title，专用端点 PATCH /episodes/{episode} 写入。
                    existing_list = project.get("episodes", [])
                    patch_map: dict[int, EpisodePatch] = {}
                    for ep in req.episodes:
                        patch_map[ep.episode] = ep  # 重复编号：后者覆盖前者

                    new_episodes: list[dict] = []
                    for existing_ep in existing_list:
                        ep_num = existing_ep.get("episode")
                        patch = patch_map.pop(ep_num, None)
                        if patch is None:
                            new_episodes.append(existing_ep)
                            continue
                        updated = dict(existing_ep)
                        for field_name in patch.model_fields_set - {"episode"}:
                            value = getattr(patch, field_name)
                            if value is None:
                                updated.pop(field_name, None)
                            else:
                                updated[field_name] = value
                        new_episodes.append(updated)

                    for unknown_ep in patch_map:
                        logger.warning("Skipping patch for unknown episode %s", unknown_ep)

                    project["episodes"] = new_episodes

            with project_change_source("webui"):
                # 单一 project 锁内完成字段更新与 episode 绑定所影响的 Manifest claim 清理；
                # 返回升级后字段，无需二次 load_project。
                project = manager.update_project_reconciling_episode_bindings(name, _mutate)
                return {"success": True, "project": project}

        return await run_sync_transaction(_sync)
    except FileNotFoundError as exc:
        raise NotFoundError("project_not_found", name=name) from exc
    except ApiError:
        raise
    except Exception as exc:
        logger.exception("请求处理失败")
        raise ApiError("internal_server_error", status_code=500) from exc
