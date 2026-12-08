"""Apply project settings, episode metadata and asset changes."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.episode.episode_ids import describe_episode_for_agent
from app.services.episode.episode_target_duration import (
    EPISODE_TARGET_DURATION_FIELD,
    is_valid_episode_target_duration,
    MAX_EPISODE_TARGET_DURATION,
    MIN_EPISODE_TARGET_DURATION,
)
from app.services.episode.episode_target_volume import EPISODE_TARGET_UNITS_FIELD
from app.utils.async_thread import run_sync_transaction as _run_sync_transaction
from app.services.project.asset_merge import (
    AssetMergeEpisodeImpact,
    AssetMergeNotFoundError,
    AssetMergeRejectedError,
    AssetMergeReport,
    MERGEABLE_ASSET_TYPES,
)
from app.services.project.asset_types import ASSET_SPECS
from app.services.speech.character_voice import VALID_CHARACTER_VOICE_BINDINGS
from app.services.speech.narration_config import NarrationConfigError, validate_project_narration_config
from app.services.tool_context import (
    _unexpected,
    CallerContext,
    ProjectScope,
    Services,
    ToolMessage,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)


ASSET_TABLES = tuple(spec.bucket_key for spec in ASSET_SPECS.values())


MERGEABLE_ASSET_TABLES = tuple(ASSET_SPECS[asset_type].bucket_key for asset_type in MERGEABLE_ASSET_TYPES)


PROJECT_SETTINGS = (
    EPISODE_TARGET_UNITS_FIELD,
    EPISODE_TARGET_DURATION_FIELD,
    "source_language",
    "brief",
    "narration_voice",
    "narration_speed",
    "character_voice_binding",
)


PROJECT_OVERVIEW_FIELDS = ("synopsis", "genre", "theme", "world_setting")


EPISODE_META_FIELDS = ("title",)


_SOURCE_LANGUAGE_VALUES = ("zh", "en", "vi", "ru")


_POSITIVE_INT_SETTINGS = (EPISODE_TARGET_UNITS_FIELD,)


class PatchProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    table: str | None = Field(
        default=None,
        description=f"（资产 upsert 分支，与 entries 同时给出）资产表，取值 {list(ASSET_TABLES)} 之一",
        json_schema_extra={"enum": [*ASSET_TABLES, None]},
    )
    entries: dict[str, Any] | None = Field(
        default=None,
        description=(
            "（资产 upsert 分支）{ 名称: { description, voice_style 等字段 } } 映射，至少一条；名称不存在则新增、"
            "存在则合并改字段。撰写角色设定时将明确性别、年龄和独立面部特写段写进 description，并填写独立的 "
            "voice_style，包括音高、音色、语速、吐字、停顿、气息和情绪。立体道具的 description 写明长宽厚比例、"
            "六面部件布局及 2×2 四视图逐格的机位、可见面和结构。商品条目可写完整 image_prompt_override，"
            "先看商品原图，再按既定格式回填提示词。"
            "角色条目可带 derivatives: { 衍生名: { description } }，登记本体之外的另一套外观，"
            "按衍生名合并（同名改描述、新名加入、未提及的保留），description 写相对本体的变化"
        ),
    )
    settings: dict[str, Any] | None = Field(
        default=None,
        description=f"（settings 写入分支）顶层字段映射，键须在白名单 {list(PROJECT_SETTINGS)} 内，值为 null 时清除该字段",
    )
    overview: dict[str, Any] | None = Field(
        default=None,
        description=(
            f"（项目概述分支）概述字段映射，键须在白名单 {list(PROJECT_OVERVIEW_FIELDS)} 内；只更新传入字段，"
            "概述不存在时创建"
        ),
    )

    @model_validator(mode="after")
    def _validate_shape(self) -> PatchProjectRequest:
        has_upsert = self.table is not None or self.entries is not None
        branches = (has_upsert, self.settings is not None, self.overview is not None)
        if sum(branches) > 1:
            raise ValueError("table/entries、settings、overview 三选一,不能同时给出多个")
        if not any(branches):
            raise ValueError("必须提供 table+entries(资产 upsert)、settings(顶层字段)或 overview(项目概述)之一")
        if has_upsert:
            if self.table is None or self.entries is None:
                raise ValueError("资产 upsert 分支必须同时提供 table 和 entries")
            if self.table not in ASSET_TABLES:
                raise ValueError(f"table 必须是 {list(ASSET_TABLES)} 之一")
            if not self.entries:
                raise ValueError("entries 必须是非空 { 名称: 字段对象 } 映射")
        if self.settings is not None and not self.settings:
            raise ValueError("settings 必须是非空 { 字段名: 值 } 映射")
        if self.overview is not None and not self.overview:
            raise ValueError("overview 必须是非空 { 字段名: 值 } 映射")
        return self


class PatchProjectResult(ToolMessage):
    operation: Literal["assets", "settings", "overview"]
    changes: dict[str, Any]


class PatchEpisodeMetaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    script: str = Field(description="剧本纯文件名（不含目录），如 episode_1.json")
    field: Literal["title"] = Field(description=f"要编辑的剧本顶层字段，白名单 {list(EPISODE_META_FIELDS)}")
    value: str = Field(description="新值；title 须为非空字符串，首尾空白会被裁剪")

    @field_validator("script")
    @classmethod
    def _validate_script(cls, value: str) -> str:
        if not value or "/" in value or "\\" in value or value in (".", ".."):
            raise ValueError(f"script 必须是纯文件名，禁止路径分隔符: {value!r}")
        return value

    @field_validator("value")
    @classmethod
    def _validate_value(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title 必须是非空字符串")
        return value.strip()


class PatchEpisodeMetaResult(ToolMessage):
    script: str
    field: str
    value: str


class RenameAssetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    table: str = Field(
        description=f"资产表，取值 {list(ASSET_TABLES)} 之一", json_schema_extra={"enum": list(ASSET_TABLES)}
    )
    old_name: str = Field(description="现有资产名")
    new_name: str = Field(description="新资产名；与同表既有资产冲突（按 NFC 归一判定）时整体拒绝")

    @field_validator("table")
    @classmethod
    def _validate_table(cls, value: str) -> str:
        if value not in ASSET_TABLES:
            raise ValueError(f"table 必须是 {list(ASSET_TABLES)} 之一")
        return value


class RenameAssetResult(ToolMessage):
    table: str
    old_name: str
    new_name: str
    episodes: int
    references: int
    files: int


class MergeAssetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    table: str = Field(
        description=f"资产表，取值 {list(MERGEABLE_ASSET_TABLES)} 之一",
        json_schema_extra={"enum": list(MERGEABLE_ASSET_TABLES)},
    )
    source: str = Field(description="被并方：合并后从资产表删除")
    target: str = Field(description="保留方：同表的另一个资产，原样保留")
    as_derivative: bool = Field(
        default=False,
        description="仅 characters：true 时把 source 并为 target 的衍生，衍生名取 source 的名字，"
        "描述取 source 的描述，衍生资产图待生成",
    )
    dry_run: bool = Field(default=False, description="true 时只返回按集列出的影响，不做任何更改")

    @field_validator("table")
    @classmethod
    def _validate_table(cls, value: str) -> str:
        if value not in MERGEABLE_ASSET_TABLES:
            raise ValueError(f"table 必须是 {list(MERGEABLE_ASSET_TABLES)} 之一")
        return value


class MergeAssetEpisodeImpact(BaseModel):
    episode_id: int
    script_plan: int
    script: int
    draft: int
    prompt_text: int
    speaker: int
    storyboards: int
    videos: int


class MergeAssetResult(ToolMessage):
    table: str
    source: str
    target: str
    as_derivative: bool
    dry_run: bool
    references: int
    aliases_added: list[str]
    derivative_created: str | None
    derivatives_moved: list[str]
    derivatives_folded: list[str]
    episodes: list[MergeAssetEpisodeImpact]


def _coerce_numeric_string(value: str, parser: Callable[[str], int | float], message: str) -> int | float:
    try:
        return parser(value.strip())
    except ValueError:
        raise ValueError(message) from None


def _coerce_setting_value(key: str, value: Any) -> Any:
    if key in _POSITIVE_INT_SETTINGS:
        if value is None:
            return None
        if isinstance(value, str):
            value = _coerce_numeric_string(value, int, f"{key} 必须是正整数或 null,收到 {value!r}")
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{key} 必须是正整数或 null,收到 {value!r}")
        return value
    if key == EPISODE_TARGET_DURATION_FIELD:
        if value is None:
            return None
        message = (
            f"{EPISODE_TARGET_DURATION_FIELD} 必须是 {MIN_EPISODE_TARGET_DURATION}-"
            f"{MAX_EPISODE_TARGET_DURATION} 秒的整数或 null,收到 {value!r}"
        )
        if isinstance(value, str):
            value = _coerce_numeric_string(value, int, message)
        if not is_valid_episode_target_duration(value):
            raise ValueError(message)
        return value
    if key == "source_language":
        if value is not None and (not isinstance(value, str) or value not in _SOURCE_LANGUAGE_VALUES):
            raise ValueError(f"source_language 必须是 {list(_SOURCE_LANGUAGE_VALUES)} 之一或 null,收到 {value!r}")
        return value
    if key == "brief":
        if value is not None and not isinstance(value, str):
            raise ValueError(f"brief 必须是字符串或 null,收到 {value!r}")
        return value
    if key == "character_voice_binding":
        if value is not None and (not isinstance(value, str) or value not in VALID_CHARACTER_VOICE_BINDINGS):
            raise ValueError(
                f"character_voice_binding 必须是 {sorted(VALID_CHARACTER_VOICE_BINDINGS)} 之一或 null,收到 {value!r}"
            )
        return value
    if key == "narration_voice":
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"narration_voice 必须是非空字符串或 null,收到 {value!r}")
        return value
    if key == "narration_speed":
        if value is None:
            return None
        if isinstance(value, str):
            value = _coerce_numeric_string(value, float, f"narration_speed 必须是正的有限数值或 null,收到 {value!r}")
        is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
        try:
            is_valid = is_number and math.isfinite(value) and value > 0
        except OverflowError:
            is_valid = False
        if not is_valid:
            raise ValueError(f"narration_speed 必须是正的有限数值或 null,收到 {value!r}")
        return value
    raise ValueError(f"settings 字段 {key!r} 缺类型校验")


def _format_settings(changes: dict[str, tuple[str, Any]]) -> str:
    set_items = [(key, value) for key, (operation, value) in changes.items() if operation == "set"]
    cleared = [key for key, (operation, _) in changes.items() if operation == "clear"]
    unchanged = [key for key, (operation, _) in changes.items() if operation == "noop"]
    parts = []
    if set_items:
        parts.append("已更新 " + ", ".join(f"{key}={value}" for key, value in set_items))
    if cleared:
        parts.append("已清除 " + ", ".join(cleared))
    if unchanged:
        parts.append("无变更 " + ", ".join(unchanged))
    icon = "ℹ️" if not set_items and not cleared else "✅"
    return f"{icon} settings: {'; '.join(parts) if parts else '无变更'}"


def _format_overview(changes: dict[str, str]) -> str:
    updated = [key for key, operation in changes.items() if operation == "set"]
    unchanged = [key for key, operation in changes.items() if operation == "noop"]
    parts = []
    if updated:
        parts.append("已更新 " + ", ".join(updated))
    if unchanged:
        parts.append("无变更 " + ", ".join(unchanged))
    return f"{'ℹ️' if not updated else '✅'} overview: {'; '.join(parts) if parts else '无变更'}"


def _format_upsert(table: str, result: dict[str, Any]) -> str:
    added = sorted(result.get("added") or [])
    merged = sorted(result.get("merged") or [])
    noop = sorted(result.get("noop") or [])
    dropped_fields = result.get("dropped_fields") or {}
    dropped_legacy = result.get("dropped_legacy") or {}
    parts = []
    if added:
        parts.append(f"新增 {len(added)} 个: {', '.join(added)}")
    if merged:
        parts.append(f"合并改字段 {len(merged)} 个: {', '.join(merged)}")
    if noop:
        parts.append(f"无可写字段已跳过 {len(noop)} 个: {', '.join(noop)}")
    lines = [
        f"{'ℹ️' if not added and not merged else '✅'} {table}: {'; '.join(parts) if parts else '无变更（所有条目均无可写字段）'}"
    ]
    if dropped_fields:
        detail = "; ".join(f"{name}: {', '.join(fields)}" for name, fields in sorted(dropped_fields.items()))
        lines += [
            f"⚠️  以下字段不在 Agent 可编辑范围,已忽略 → {detail}",
            "   说明: reference_image 由用户上传/系统管理;",
            "   character_sheet / scene_sheet / prop_sheet 由资产生成流水线回写,不可手动设置。",
        ]
    if dropped_legacy:
        detail = "; ".join(f"{name}: {', '.join(fields)}" for name, fields in sorted(dropped_legacy.items()))
        lines.append(f"ℹ️  以下历史字段已废弃,本次未持久化 → {detail}")
    return "\n".join(lines)


def _patch_project_sync(
    request: ToolRequest[PatchProjectRequest],
    scope: ProjectScope,
    services: Services,
) -> ToolOutcome[PatchProjectResult]:
    value = request.value
    try:
        if value.overview is not None:
            overview_patch = value.overview
            for key, field_value in overview_patch.items():
                if key not in PROJECT_OVERVIEW_FIELDS:
                    raise ValueError(f"overview 字段 {key!r} 不在白名单 {list(PROJECT_OVERVIEW_FIELDS)} 内")
                if not isinstance(field_value, str):
                    raise ValueError(f"overview 字段 {key!r} 的值必须是字符串,收到 {field_value!r}")
            changes: dict[str, str] = {}

            def mutate_overview(project_data: dict[str, Any]) -> None:
                overview = project_data.get("overview")
                if not isinstance(overview, dict):
                    overview = {}
                    project_data["overview"] = overview
                for key, field_value in overview_patch.items():
                    changes[key] = "noop" if overview.get(key) == field_value else "set"
                    overview[key] = field_value

            services.projects.update_project(scope.project_name, mutate_overview)
            return ToolOutcome(
                value=PatchProjectResult(message=_format_overview(changes), operation="overview", changes=changes)
            )
        if value.settings is not None:
            coerced = {}
            for key, field_value in value.settings.items():
                if key not in PROJECT_SETTINGS:
                    raise ValueError(f"settings 字段 {key!r} 不在白名单 {list(PROJECT_SETTINGS)} 内")
                coerced[key] = _coerce_setting_value(key, field_value)
            diagnostics: dict[str, tuple[str, Any]] = {}

            def mutate_settings(project_data: dict[str, Any]) -> None:
                if "brief" in coerced and project_data.get("content_mode") != "ad":
                    raise ValueError("brief 仅广告/短片项目（content_mode=ad）可用")
                if EPISODE_TARGET_DURATION_FIELD in coerced and project_data.get("content_mode") == "ad":
                    raise ValueError(
                        f"{EPISODE_TARGET_DURATION_FIELD} 不适用广告/短片项目（整集体量按 target_duration 预算规划）"
                    )
                for key, field_value in coerced.items():
                    current = project_data.get(key)
                    if field_value is None:
                        diagnostics[key] = ("clear", None) if key in project_data else ("noop", None)
                        project_data.pop(key, None)
                    elif current == field_value:
                        diagnostics[key] = ("noop", current)
                    else:
                        diagnostics[key] = ("set", field_value)
                        project_data[key] = field_value
                try:
                    validate_project_narration_config(project_data)
                except NarrationConfigError as exc:
                    raise ValueError(
                        f"项目的旁白交付方式是 TTS 配音，TTS 快照必须完整，本次修改被拒绝（{exc.code}）"
                    ) from exc

            services.projects.update_project(scope.project_name, mutate_settings)
            return ToolOutcome(
                value=PatchProjectResult(
                    message=_format_settings(diagnostics), operation="settings", changes=diagnostics
                )
            )
        assert value.table is not None
        assert value.entries is not None
        changes = services.projects.upsert_assets(scope.project_name, value.table, value.entries)
        return ToolOutcome(
            value=PatchProjectResult(message=_format_upsert(value.table, changes), operation="assets", changes=changes)
        )
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("patch_project", exc))


async def patch_project(
    request: ToolRequest[PatchProjectRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[PatchProjectResult]:
    return await _run_sync_transaction(_patch_project_sync, request, scope, services)


def _patch_episode_meta_sync(
    request: ToolRequest[PatchEpisodeMetaRequest],
    scope: ProjectScope,
    services: Services,
) -> ToolOutcome[PatchEpisodeMetaResult]:
    value = request.value
    try:
        with services.projects.locked_script(scope.project_name, value.script) as script:
            script[value.field] = value.value
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("patch_episode_meta", exc))
    return ToolOutcome(
        value=PatchEpisodeMetaResult(
            message=f"✅ 已更新分集{value.field}为「{value.value}」",
            script=value.script,
            field=value.field,
            value=value.value,
        )
    )


async def patch_episode_meta(
    request: ToolRequest[PatchEpisodeMetaRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[PatchEpisodeMetaResult]:
    return await _run_sync_transaction(_patch_episode_meta_sync, request, scope, services)


def _merge_episode_line(project: Mapping[str, Any], impact: AssetMergeEpisodeImpact) -> str:
    counts = (
        ("脚本规划", impact.script_plan),
        ("正式脚本", impact.script),
        ("草稿", impact.draft),
        ("提示词正文", impact.prompt_text),
        ("说话人", impact.speaker),
    )
    references = "、".join(f"{label} {count} 处" for label, count in counts if count) or "无引用改写"
    return (
        f"- {describe_episode_for_agent(project, impact.episode)}：{references}；"
        f"过期参考图 {impact.storyboards} 张、视频 {impact.videos} 段"
    )


def _merge_asset_message(project: Mapping[str, Any], report: AssetMergeReport) -> str:
    how = f"并为 {report.target!r} 的衍生" if report.as_derivative else f"并入 {report.target!r}"
    head = (
        f"预览：把 {report.table} 资产 {report.source!r} {how}，将改写 {report.references} 处引用。"
        if report.dry_run
        else f"已把 {report.table} 资产 {report.source!r} {how}，改写 {report.references} 处引用。"
    )
    lines = [head, *(_merge_episode_line(project, impact) for impact in report.episodes)]
    if report.aliases_added:
        lines.append("追加为保留方别名：" + "、".join(report.aliases_added))
    if report.derivative_created is not None:
        lines.append(f"新建衍生 {report.derivative_created!r}，资产图待生成")
    if report.derivatives_moved:
        lines.append("迁到保留方名下的衍生：" + "、".join(report.derivatives_moved))
    if report.derivatives_folded:
        lines.append("与保留方已有衍生同名、并入已有衍生：" + "、".join(report.derivatives_folded))
    lines.append(
        "被并方的描述、资产图及版本历史、声音设置、原图与参考音频不并入保留方，将移入项目回收站。"
        if report.dry_run
        else "被并方的描述、资产图及版本历史、声音设置、原图与参考音频已移入项目回收站。"
    )
    return "\n".join(lines)


async def merge_asset(
    request: ToolRequest[MergeAssetRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[MergeAssetResult]:
    value = request.value

    def _merge() -> tuple[AssetMergeReport, dict[str, Any]]:
        report = services.projects.merge_asset(
            scope.project_name,
            value.table,
            value.source,
            value.target,
            as_derivative=value.as_derivative,
            dry_run=value.dry_run,
        )
        return report, services.projects.load_project(scope.project_name)

    try:
        report, project = await _run_sync_transaction(_merge)
    except AssetMergeNotFoundError as exc:
        return ToolOutcome(problem=ToolProblem("invalid_request", f"{value.table} 中不存在名为 {exc.name!r} 的资产"))
    except AssetMergeRejectedError as exc:
        return ToolOutcome(problem=ToolProblem("invalid_request", str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("merge_asset", exc))
    return ToolOutcome(
        value=MergeAssetResult(
            message=_merge_asset_message(project, report),
            table=value.table,
            source=report.source,
            target=report.target,
            as_derivative=report.as_derivative,
            dry_run=report.dry_run,
            references=report.references,
            aliases_added=list(report.aliases_added),
            derivative_created=report.derivative_created,
            derivatives_moved=list(report.derivatives_moved),
            derivatives_folded=list(report.derivatives_folded),
            episodes=[
                MergeAssetEpisodeImpact(
                    episode_id=impact.episode,
                    script_plan=impact.script_plan,
                    script=impact.script,
                    draft=impact.draft,
                    prompt_text=impact.prompt_text,
                    speaker=impact.speaker,
                    storyboards=impact.storyboards,
                    videos=impact.videos,
                )
                for impact in report.episodes
            ],
        )
    )


async def rename_asset(
    request: ToolRequest[RenameAssetRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[RenameAssetResult]:
    value = request.value
    try:
        report = await _run_sync_transaction(
            services.projects.rename_asset,
            scope.project_name,
            value.table,
            value.old_name,
            value.new_name,
        )
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("rename_asset", exc))
    message = (
        f"已把 {value.table} 资产 {report.old_name!r} 重命名为 {report.new_name!r}:"
        f"更新 {report.episodes} 集共 {report.references} 处引用,迁移 {report.files} 个关联文件。"
    )
    return ToolOutcome(
        value=RenameAssetResult(
            message=message,
            table=value.table,
            old_name=report.old_name,
            new_name=report.new_name,
            episodes=report.episodes,
            references=report.references,
            files=report.files,
        )
    )
