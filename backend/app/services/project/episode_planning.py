"""Orchestrate episode planning, replanning, cancellation and reset."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.db.repositories.task_repo import TaskNotCancellableError
from app.services.episode.episode_ids import describe_episode_for_agent, episode_ids_in_record, episode_position
from app.services.episode.episode_ledger import parse_positive_episode_num
from app.services.episode.episode_planner import (
    EpisodePlanner,
    LedgerStats,
    NoCutPointError,
    PlanningConflictError,
    PlanningWindowReady,
    PlanResult,
)
from app.services.episode.episode_replan import create_replan_candidate, replan_candidate, replan_scope, ReplanError
from app.services.episode.episode_reset import (
    EpisodeResetError,
    reset_episode_planning as reset_episode_planning_service,
    ResetConfirmationRequired,
)
from app.services.episode.episode_sources import first_cut_episode_id
from app.utils.async_thread import run_sync_transaction as _run_sync_transaction
from app.services.project.project_manager import ProjectManager
from app.services.project.source_revision import compute_source_revision, SourceScope
from app.services.workflow.operation_admission import admit_plan_episodes, whole_source_present
from app.services.workflow.workflow_plan import EPISODE_PLANNING_SLOTS
from app.services.workflow.workflow_state import planning_docs
from app.services.project.draft_workflow import PositiveEpisode
from app.services.project.migration_operations import migration_gate
from app.services.tasks.text_submission import _not_admitted_problem, _TEXT_EPISODE_PLAN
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
from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN, OperationNotAdmittedError, require_admitted


class EpisodePlanningGap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_file: str = Field(min_length=1, description="未切分原文所在的整本源文文件")
    end: int = Field(gt=0, description="分集视图中的原文终点偏移")


class PlanEpisodesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    instructions: str | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "用户分集附加指令原文（可选，如「按章节对齐切分」）；原样注入规划 prompt 的「附加指令」分节，"
            f"遵循强度由正文表达，需要强约束时在正文写明。每批调用都要重复带上，缺省 / 空白视同未传，最长 {MAX_INSTRUCTIONS_LEN} 字符"
        ),
    )
    gap: EpisodePlanningGap | SkipJsonSchema[None] = Field(
        default=None,
        description="可选：只规划指定文件中截至 end 的未切分原文；长段分批时每次调用沿用相同范围。",
    )

    revision: str | SkipJsonSchema[None] = Field(default=None, description="读取窗口返回的 revision；提交时必填")
    episodes: list[dict[str, Any]] | SkipJsonSchema[None] = Field(default=None, description="Agent 规划的条目：title、hook、end_anchor；drama 还需 story_beats、next_episode_teaser。读取时省略。")
    candidate_id: str | SkipJsonSchema[None] = Field(default=None, description="接续或提交候选方案时的候选 ID")
    replan_from_episode: PositiveEpisode | SkipJsonSchema[None] = Field(default=None, description="首次生成候选时指定起始集 ID；提交时使用返回的 candidate_id")

    @field_validator("instructions")
    @classmethod
    def _validate_instructions(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value) > MAX_INSTRUCTIONS_LEN:
            raise ValueError(f"instructions 过长（{len(value)} 字符，上限 {MAX_INSTRUCTIONS_LEN}），请精简后重试")
        return value.strip() or None


class PlanEpisodesResult(ToolMessage):
    episodes: list[dict[str, Any]]
    cursor: dict[str, Any] | None
    source_exhausted: bool
    total_planned: int
    ledger_stats: dict[str, Any] | None


class ResetEpisodePlanningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episode_id: PositiveEpisode | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "从哪个切出集起重置（集 ID）；省略或给播出顺序中第一个切出集会移除全部旧分集到项目回收站，其他切出集为部分重置（保留其前面的切出集）"
        ),
    )
    confirm_consumed: bool = Field(
        default=False,
        strict=True,
        description="部分重置波及已消费集时，已向用户说明影响并获确认后置 true。全量重置会把全部旧集移入项目回收站，不需要此确认",
    )


class ResetEpisodePlanningResult(ToolMessage):
    confirmation_required: bool
    #: 从当前分集列表移除的集；全量重置时这些集已移入项目回收站。
    removed_episodes: list[int] = Field(default_factory=list)
    deleted_files: list[str] = Field(default_factory=list)
    archived_files: list[str] | list[tuple[str, str]] = Field(default_factory=list)
    consumed_episodes: list[int] = Field(default_factory=list)
    #: 转为无原文的集并标 stale 的集（确认清单里是将要转换的集）。
    retired_episodes: list[int] = Field(default_factory=list)


def _ledger_stats_payload(stats: LedgerStats | None) -> dict[str, Any] | None:
    if stats is None:
        return None
    volume = stats.target_volume
    return {
        "total_episodes": stats.total_episodes,
        "smallest": stats.smallest,
        "median_units": stats.median_units,
        "target_units": volume.units if volume is not None else None,
        "target_units_source": volume.source if volume is not None else None,
        "target_seconds": volume.seconds if volume is not None else None,
    }


def _render_ledger_stats(stats: LedgerStats, project: Mapping[str, Any]) -> list[str]:
    lines = [f"累计总集数：{stats.total_episodes}"]
    if stats.smallest:
        smallest = "、".join(
            f"{describe_episode_for_agent(project, num)}（约 {units}）" for num, units in stats.smallest
        )
        lines.append(f"体量最小的几集：{smallest}")
    if stats.median_units is not None:
        lines.append(f"全账本体量中位数：约 {stats.median_units}")
    if (volume := stats.target_volume) is not None:
        # 折算来源须与显式设置区分：主 Agent 核对体量偏差时，折算值叠了一层语速估算，
        # 不能当成用户给定的硬指标。
        derived = f"（按单集目标时长 {volume.seconds} 秒折算）" if volume.source == "duration" else ""
        lines.append(f"每集目标体量设置：约 {volume.units}{derived}")
    lines.append("若用户给过总集数、按章节对齐等结构性偏好，请对照以上分布核实，有偏差须向用户明确说明。")
    return lines


def _format_plan(result: PlanResult, project: Mapping[str, Any], *, gap: bool = False) -> str:
    # 规划未切分的空段时，``source_exhausted`` 只表示这段原文规划完了，整本源文后面可能还有未规划的原文
    done = "这段未切分的原文已全部规划完毕" if gap else "源文已全部规划完毕"
    if not result.episodes and result.source_exhausted:
        lines = [f"{done}，没有可规划的新内容。"]
        if result.ledger_stats is not None:
            lines += _render_ledger_stats(result.ledger_stats, project)
        return "\n".join(lines)
    lines = [f"✅ 已规划 {len(result.episodes)} 集："]
    for episode in result.episodes:
        status_note = "（stale，需重做下游产物）" if episode.ledger_status == "stale" else ""
        lines.append(
            f"- {describe_episode_for_agent(project, episode.episode)}{status_note}"
            f"｜体量约 {episode.reading_units}｜钩子：{episode.hook}"
        )
        lines.append(f"  首句：{episode.first_sentence}")
        lines.append(f"  尾句：{episode.last_sentence}")
    if result.source_exhausted:
        lines.append(f"{done}。")
    elif result.cursor:
        lines.append(f"下一批规划起点：{result.cursor.get('source_file')} 偏移 {result.cursor.get('offset')}")
    if result.ledger_stats is not None:
        lines += _render_ledger_stats(result.ledger_stats, project)
    else:
        lines.append(f"累计已规划 {result.total_planned} 集。")
    lines.append(
        "请把以上摘要（含每集首句与尾句原文）展示给用户做批级审阅；需要调整时先调用 reset_episode_planning 退回到"
        "最早受影响的集，再带 instructions 重新调用本工具。"
    )
    return "\n".join(lines)


async def _execute_plan_episodes(
    request: ToolRequest[PlanEpisodesRequest],
    scope: ProjectScope,
    services: Services,
    *,
    gap: tuple[str, int] | None = None,
    candidate_id: str | None = None,
) -> ToolOutcome[Any]:
    value = request.value
    project_path = await asyncio.to_thread(services.projects.get_project_path, scope.project_name)
    try:
        planner = await asyncio.to_thread(EpisodePlanner, project_path, revision=value.revision, episodes=value.episodes)
        if candidate_id is not None:
            candidate = await planner.plan_candidate(candidate_id)
            return ToolOutcome(value={
                "message": f"候选已规划 {candidate.total} 集",
                "candidate_id": candidate_id,
                "episodes": [asdict(item) for item in candidate.episodes],
                "source_exhausted": candidate.source_exhausted,
                "total_planned": candidate.total,
            })
        result = await planner.plan(instructions=value.instructions, gap=gap)
    except PlanningWindowReady as ready:
        return ToolOutcome(value={"message": "请 Agent 根据当前窗口规划各集并提交锚点。", "candidate_id": candidate_id, "window": ready.window})
    except NoCutPointError as exc:
        return ToolOutcome(problem=ToolProblem("episode_planning_no_cut_point", str(exc), params={"source_file": exc.source_file, "offset": exc.offset}))
    except PlanningConflictError as exc:
        return ToolOutcome(problem=ToolProblem("episode_planning_conflict", str(exc)))
    except Exception as exc:
        return ToolOutcome(problem=ToolProblem("episode_planning_failed", str(exc) or type(exc).__name__))
    project = await asyncio.to_thread(services.projects.load_project, scope.project_name)
    value = PlanEpisodesResult(
        message=_format_plan(result, project, gap=gap is not None),
        episodes=[
            {
                "episode_id": episode.episode,
                "position": episode_position(project, episode.episode),
                "title": episode.title,
                "hook": episode.hook,
                "reading_units": episode.reading_units,
                "ledger_status": episode.ledger_status,
                "first_sentence": episode.first_sentence,
                "last_sentence": episode.last_sentence,
            }
            for episode in result.episodes
        ],
        cursor=result.cursor,
        source_exhausted=result.source_exhausted,
        total_planned=result.total_planned,
        ledger_stats=_ledger_stats_payload(result.ledger_stats),
    )
    return ToolOutcome(value=value)


def _plan_episodes_preflight(projects: ProjectManager, project_name: str) -> None:
    """AI 分集规划的准入：有整本源文；与制作状态读同一份源文并调用同一谓词。"""
    project = projects.load_project(project_name)
    source = compute_source_revision(projects.get_project_path(project_name), project, SourceScope(kind="all"))
    require_admitted(
        "plan_episodes",
        admit_plan_episodes(
            project.get("content_mode"),
            whole_source=whole_source_present(planning_docs(project, source)),
            replan_pending=replan_candidate(project) is not None,
        ),
    )


async def _plan_episodes_gate(scope: ProjectScope, services: Services) -> ToolProblem | None:
    if problem := await migration_gate(scope, services):
        return problem
    try:
        await asyncio.to_thread(_plan_episodes_preflight, services.projects, scope.project_name)
    except OperationNotAdmittedError as exc:
        return _not_admitted_problem(exc)
    return None


async def plan_episodes(
    request: ToolRequest[PlanEpisodesRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
) -> ToolOutcome[Any]:
    """Claude Agent 两阶段分集：读窗口、提交锚点；后端不调用模型。"""
    if caller.source != "embedded":
        return ToolOutcome(problem=ToolProblem("episode_planning_refused", "请在剧灵 Claude Agent 中执行分集规划"))
    value = request.value
    if (value.revision is None) != (value.episodes is None):
        return ToolOutcome(problem=ToolProblem("invalid_request", "提交时 revision 与 episodes 必须同时提供"))
    if value.replan_from_episode is not None and (value.candidate_id or value.revision or value.gap):
        return ToolOutcome(problem=ToolProblem("invalid_request", "创建候选时只指定起始集与附加指令"))
    if value.candidate_id and value.gap:
        return ToolOutcome(problem=ToolProblem("invalid_request", "候选与空段规划不能同时使用"))
    problem = await migration_gate(scope, services) if value.candidate_id else await _plan_episodes_gate(scope, services)
    if problem:
        return ToolOutcome(problem=problem)
    if await episode_planning_active(scope, caller, services):
        return ToolOutcome(problem=ToolProblem("generation_active_task_conflict", "仍有旧版分集任务，请等待或停止"))
    candidate_id = value.candidate_id
    if value.replan_from_episode is not None:
        project_path = await asyncio.to_thread(services.projects.get_project_path, scope.project_name)
        try:
            candidate_id = await _run_sync_transaction(create_replan_candidate, project_path, episode=value.replan_from_episode, instructions=value.instructions)
        except ReplanError as exc:
            return ToolOutcome(problem=_replan_refused(exc))
    gap = (value.gap.source_file, value.gap.end) if value.gap else None
    return await _execute_plan_episodes(request, scope, services, gap=gap, candidate_id=candidate_id)


def _replan_refused(exc: ReplanError) -> ToolProblem:
    return ToolProblem("episode_replan_refused", f"❌ 重新规划未能执行：{exc}", params={"reason": exc.code})


async def _active_planning_windows(
    scope: ProjectScope, caller: CallerContext, services: Services
) -> list[dict[str, Any]]:
    return await services.queue.get_active_tasks_for_resources(
        project_name=scope.project_name,
        task_type=_TEXT_EPISODE_PLAN,
        resource_ids=list(EPISODE_PLANNING_SLOTS),
        user_id=caller.user_id,
    )


async def episode_planning_active(scope: ProjectScope, caller: CallerContext, services: Services) -> bool:
    """本项目有分集规划（含重新规划的候选生成）在排队或执行。"""
    return bool(await _active_planning_windows(scope, caller, services))


async def start_episode_replan(
    request: ToolRequest[PlanEpisodesRequest],
    scope: ProjectScope,
    caller: CallerContext,
    services: Services,
    *,
    episode: int,
    dry_run: bool = False,
) -> ToolOutcome[Any]:
    """Web 只保留重新规划范围的预览。"""
    if not dry_run:
        return ToolOutcome(problem=ToolProblem("episode_planning_refused", "请在 Claude Agent 中生成新的分集方案"))
    if problem := await _plan_episodes_gate(scope, services):
        return ToolOutcome(problem=problem)
    project_path = await asyncio.to_thread(services.projects.get_project_path, scope.project_name)
    try:
        return ToolOutcome(value=await asyncio.to_thread(
            lambda: replan_scope(project_path, services.projects.load_project(scope.project_name), episode)
        ))
    except ReplanError as exc:
        return ToolOutcome(problem=_replan_refused(exc))


@dataclass(frozen=True, slots=True)
class StopEpisodePlanningResult:
    #: 被取消的排队中窗口。
    cancelled: list[str]
    #: 仍在执行的窗口：执行中的窗口不可取消，会照常完成并提交。
    running: list[str]


async def stop_episode_planning(
    scope: ProjectScope, caller: CallerContext, services: Services
) -> StopEpisodePlanningResult:
    """停止分集规划：取消排队中的窗口；执行中的那一窗照常完成，它切出的集保留，但不再排下一窗。"""
    active = await services.queue.get_active_tasks_for_resources(
        project_name=scope.project_name,
        task_type=_TEXT_EPISODE_PLAN,
        resource_ids=list(EPISODE_PLANNING_SLOTS),
        user_id=caller.user_id,
    )
    cancelled: list[str] = []
    running: list[str] = []
    for task in active:
        task_id = str(task["task_id"])
        if task.get("status") == "queued":
            try:
                await services.queue.cancel_task(task_id)
            except TaskNotCancellableError:
                pass
            else:
                cancelled.append(task_id)
                continue
        running.append(task_id)
    return StopEpisodePlanningResult(cancelled=cancelled, running=running)


async def reset_episode_planning(
    request: ToolRequest[ResetEpisodePlanningRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
    *,
    resetter: Callable[..., Any] = reset_episode_planning_service,
) -> ToolOutcome[ResetEpisodePlanningResult]:
    if problem := await migration_gate(scope, services):
        return ToolOutcome(problem=problem)
    value = request.value
    project_before = await asyncio.to_thread(services.projects.load_project, scope.project_name)
    first_cut = first_cut_episode_id(project_before)
    full_reset = value.episode_id is None or value.episode_id == first_cut
    if full_reset:
        try:
            episode_ids = {
                number
                for entry in project_before.get("episodes") or []
                if isinstance(entry, Mapping)
                and (number := parse_positive_episode_num(entry.get("episode"))) is not None
            }
            active_ids: set[int] = set()
            for status in ("queued", "running"):
                page = 1
                while True:
                    listing = await services.queue.list_tasks(
                        project_name=scope.project_name,
                        status=status,
                        page=page,
                        page_size=200,
                    )
                    items = listing.get("items") or []
                    for task in items:
                        record = {key: task.get(key) for key in ("resource_id", "script_file", "payload")}
                        active_ids.update(episode_ids_in_record(record))
                    if len(items) < 200:
                        break
                    page += 1
        except Exception as exc:
            return ToolOutcome(
                problem=ToolProblem(
                    "episode_reset_failed",
                    f"无法确认旧集是否仍有排队或执行中的任务，未执行全量重置：{exc}",
                )
            )
        active = sorted(episode_ids & active_ids)
        if active:
            return ToolOutcome(
                problem=ToolProblem(
                    "episode_reset_tasks_active",
                    f"全量重置未执行：以下旧集仍有排队或执行中的任务：{'、'.join(describe_episode_for_agent(project_before, n) for n in active)}。"
                    "任务结束或取消后可重新执行全量重置。",
                )
            )
    try:
        result = await _run_sync_transaction(
            lambda: resetter(
                services.projects.get_project_path(scope.project_name),
                episode_id=value.episode_id,
                confirm_consumed=value.confirm_consumed,
            )
        )
    except (EpisodeResetError, FileNotFoundError) as exc:
        return ToolOutcome(problem=ToolProblem("episode_reset_failed", f"❌ 分集规划重置失败：{exc}"))
    except Exception as exc:
        return ToolOutcome(problem=_unexpected("reset_episode_planning", exc))

    def _episodes(ids: list[int]) -> str:
        return "、".join(describe_episode_for_agent(project_before, episode_id) for episode_id in ids)

    partial = not full_reset
    start = describe_episode_for_agent(project_before, value.episode_id) if value.episode_id is not None else ""
    retired_note = "转为无原文的集并标 stale（原文已重新规划），移到播出顺序末尾，剧本、媒体等产物与产物登记都保留"
    if isinstance(result, ResetConfirmationRequired):
        scope_note = (
            f"从 {start} 起的切出集退回未规划，播出顺序中它之前的集保留不动"
            if partial
            else "全部切出集退回未规划，接续规划从整本源文开头读起"
        )
        lines = [f"⚠️ 本次重置波及已有产物的集，尚未执行任何改动。确认后{scope_note}："]
        if result.retired_episodes:
            lines.append(f"- {_episodes(result.retired_episodes)}：{retired_note}")
        if result.removed_episodes:
            lines.append(f"- {_episodes(result.removed_episodes)}：还没有产物，移出账本")
        if result.deleted_files:
            lines.append(f"- 删除可按原文范围重造的集文件：{'、'.join(result.deleted_files)}")
        if result.archived_files:
            lines.append(f"- 没有原文范围记录的集文件改名留底：{'、'.join(result.archived_files)}")
        lines.append("请把以上清单如实告知用户；用户确认后带 confirm_consumed=true 重新调用。")
        return ToolOutcome(
            value=ResetEpisodePlanningResult(
                message="\n".join(lines),
                confirmation_required=True,
                archived_files=result.archived_files,
                consumed_episodes=result.consumed_episodes,
                removed_episodes=result.removed_episodes,
                deleted_files=result.deleted_files,
                retired_episodes=result.retired_episodes,
            )
        )

    count = len(result.removed_episodes) + len(result.retired_episodes)
    if partial:
        lines = [
            f"✅ 已部分重置分集规划：从 {start} 起的 {count} 个切出集退回未规划，"
            "接续规划从保留段最后一个切出集的结尾读起。"
        ]
    else:
        lines = [
            f"✅ 已全量重置：{count} 个旧集已从分集列表全部移除并移入项目回收站。"
            "剧本、媒体等已有产物随集保留，可从项目回收站恢复。"
        ]
    if result.retired_episodes:
        lines.append(f"{_episodes(result.retired_episodes)} {retired_note}。")
    if result.removed_episodes and partial:
        lines.append(f"{_episodes(result.removed_episodes)} 还没有产物，已移出账本。")
    if result.deleted_files:
        lines.append(f"已删除可重造的派生集文件 {len(result.deleted_files)} 个。")
    if result.archived_files:
        archived = "、".join(f"{src} → {dst}" for src, dst in result.archived_files)
        lines.append(f"无原文范围记录的集文件已改名留底（内容保留）：{archived}")
    lines.append(
        "请调用 plan_episodes 继续规划；新规划的集分配新的集 ID，不复用被清除的集 ID。"
        if partial
        else "整本源文保留。请调用 plan_episodes 从头重构全部分集；新集使用新集 ID，不复用旧集 ID。"
    )
    return ToolOutcome(
        value=ResetEpisodePlanningResult(
            message="\n".join(lines),
            confirmation_required=False,
            removed_episodes=result.removed_episodes,
            deleted_files=result.deleted_files,
            archived_files=result.archived_files,
            consumed_episodes=result.consumed_episodes,
            retired_episodes=result.retired_episodes,
        )
    )
