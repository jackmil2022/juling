"""
API 调用统计路由

提供调用记录查询和统计摘要接口。
"""

import asyncio
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from app.integrations.backends.providers import CallStatus, CallType
from app.services.billing.usage_summary import (
    UsageFilterOptions,
    UsageWindowTooWideError,
    build_summary,
)
from app.integrations.custom_provider import is_custom_provider, parse_provider_id
from app.utils.i18n import _, translate_or
from app.utils.api_errors import NotFoundError, UnprocessableError
from app.services.project.project_manager import get_project_manager
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.registry import PROVIDER_REGISTRY
from app.db import async_session_factory
from app.db.repositories.custom_provider_repo import CustomProviderRepository
from app.db.repositories.usage_repo import (
    UsageCursor,
    UsageCursorError,
    UsageFilters,
    UsageRepository,
    UsageSessionCursor,
    as_utc,
)
from app.i18n import Locale, Translator
from app.schemas.usage import (
    UsageAgentSessionDetail,
    UsageAgentSessionPage,
    UsageAgentSessionRecord,
    UsageRecordDetail,
    UsageRecordPage,
    UsageSummaryResponse,
)
from app.services.project.episode_item_refs import with_episode_item_refs

router = APIRouter()

# 使用记录的两个视图：「生成调用」不含 Agent 记录，「Agent 会话」只含 Agent 记录。
UsageView = Literal["generation", "agent"]
_VIEW_DESCRIPTION = "视图：generation（生成调用，默认，不含 Agent 记录）或 agent（Agent 会话的记录）"


def _view_filter(view: UsageView) -> bool:
    """视图 → ``UsageFilters.agent``。"""
    return view == "agent"


_CALL_STATUS_DESCRIPTION = f"状态 ({'/'.join(CallStatus)})"


# ---------------------------------------------------------------------------
# 使用记录读接口；响应形状由 Pydantic 模型声明。
# ---------------------------------------------------------------------------


# 时间参数可表示的 UTC 区间：留出一天余量，任何时区偏移、半开右端的减一微秒与本地日折算
# 都不会越过 datetime 的边界。
_EARLIEST_INSTANT = datetime(1, 1, 2, tzinfo=UTC)
_LATEST_INSTANT = datetime(9999, 12, 30, tzinfo=UTC)


def _utc_instant(value: datetime | None) -> datetime | None:
    """时间参数换算到 UTC；落在可表示区间之外的时刻 422，而不是在换算或折日时溢出成 500。"""
    if value is None:
        return None
    aware = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if not _EARLIEST_INSTANT <= aware <= _LATEST_INSTANT:
        raise UnprocessableError("usage_time_out_of_range")
    return as_utc(value)


def _multi(value: str | None) -> tuple[str, ...]:
    """逗号分隔的多选参数；空串与纯空白项丢弃，整体为空表示该维度不筛。"""
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


@router.get("/usage/records", response_model=UsageRecordPage)
async def list_usage_records(
    _t: Translator,
    project_name: str | None = Query(None, description="项目名称；端点试跑记录用空串"),
    provider: str | None = Query(None, description="供应商 id，逗号分隔多选"),
    model: str | None = Query(None, description="模型，逗号分隔多选"),
    media_type: str | None = Query(None, description="媒体类型 (image/video/text/audio)，逗号分隔多选"),
    status: str | None = Query(None, description=f"{_CALL_STATUS_DESCRIPTION}，逗号分隔多选"),
    segment_id: str | None = Query(None, description="分镜 id，逗号分隔多选"),
    since: datetime | None = Query(None, description="起始时刻（含），ISO 8601，无时区按 UTC"),
    until: datetime | None = Query(None, description="结束时刻（不含），ISO 8601，无时区按 UTC"),
    limit: int = Query(20, ge=1, le=200, description="每页记录数"),
    cursor: str | None = Query(None, description="上一页返回的不透明游标"),
    view: UsageView = Query("generation", description=_VIEW_DESCRIPTION),
) -> UsageRecordPage:
    try:
        decoded = UsageCursor.decode(cursor) if cursor else None
    except UsageCursorError as exc:
        raise UnprocessableError("usage_cursor_invalid") from exc

    async with async_session_factory() as session:
        page = await UsageRepository(session).list_records(
            filters=UsageFilters(
                project_name=project_name,
                providers=_multi(provider),
                models=_multi(model),
                media_types=_multi(media_type),
                since=_utc_instant(since),
                until=_utc_instant(until),
                agent=_view_filter(view),
            ),
            statuses=_multi(status),
            segment_ids=_multi(segment_id),
            limit=limit,
            cursor=decoded,
        )
    page["items"] = await asyncio.to_thread(_present_records, page["items"], _t)
    return UsageRecordPage.model_validate(page)


def _with_segment_refs(items: list[dict[str, Any]], translate: Callable[..., str] = _) -> list[dict[str, Any]]:
    return with_episode_item_refs(
        items, id_field="segment_id", ref_field="segment_ref", projects=get_project_manager(), translate=translate
    )


def _project_titles(project_names: Iterable[str]) -> dict[str, str]:
    """项目名 → 标题，只含读得到且标题非空的项目。

    记录按项目名（目录名）落账，界面显示标题。已删除项目的记录挂在墓碑名上，读不到项目，
    与读取失败、未设标题的项目一样不进映射，由界面回退显示项目名。
    """
    projects = get_project_manager()
    titles: dict[str, str] = {}
    for name in set(project_names):
        if not name:
            continue
        try:
            title = projects.load_project(name).get("title")
        except (OSError, ValueError):
            continue
        if isinstance(title, str) and title.strip():
            titles[name] = title.strip()
    return titles


def _present_records(items: list[dict[str, Any]], translate: Callable[..., str] = _) -> list[dict[str, Any]]:
    titles = _project_titles(item["project_name"] for item in items)
    return [
        {**item, "project_title": titles.get(item["project_name"])} for item in _with_segment_refs(items, translate)
    ]


@router.get("/usage/records/{record_id}", response_model=UsageRecordDetail)
async def get_usage_record(record_id: int, _t: Translator) -> UsageRecordDetail:
    async with async_session_factory() as session:
        record = await UsageRepository(session).get_record(record_id)
        if record is None:
            raise NotFoundError("usage_record_not_found")
        in_settings = await _provider_in_settings(session, record.get("provider") or "")
    [record] = await asyncio.to_thread(_present_records, [record], _t)
    return UsageRecordDetail.model_validate({**record, "provider_in_settings": in_settings})


async def _provider_in_settings(session: AsyncSession, provider_id: str) -> bool:
    """供应商设置里还有这个供应商：内置供应商恒在；自定义供应商要求没有删除。"""
    if provider_id in PROVIDER_REGISTRY:
        return True
    if not is_custom_provider(provider_id):
        return False
    try:
        db_id = parse_provider_id(provider_id)
    except ValueError:
        return False
    return await CustomProviderRepository(session).get_provider(db_id) is not None


# --- Agent 会话视图 ---------------------------------------------------------------------
# 记账粒度不变（每轮每个模型一条记录），这里把 Agent 记录按 session_id 聚合成每个会话一行。


@router.get("/usage/sessions", response_model=UsageAgentSessionPage)
async def list_usage_sessions(
    project_name: str | None = Query(None, description="项目名称"),
    provider: str | None = Query(None, description="供应商 id，逗号分隔多选"),
    model: str | None = Query(None, description="模型，逗号分隔多选"),
    since: datetime | None = Query(None, description="起始时刻（含），ISO 8601，无时区按 UTC"),
    until: datetime | None = Query(None, description="结束时刻（不含），ISO 8601，无时区按 UTC"),
    limit: int = Query(20, ge=1, le=200, description="每页会话数"),
    cursor: str | None = Query(None, description="上一页返回的不透明游标"),
) -> UsageAgentSessionPage:
    """Agent 会话列表：按 ``session_id`` 聚合，每个会话一行，按最近一轮的时间倒序。

    筛选与 ``/usage/records`` 同口径（时间范围、项目、供应商、模型）；已经以 ``anthropic`` 落库的
    历史记录同样按会话聚合。
    """
    try:
        decoded = UsageSessionCursor.decode(cursor) if cursor else None
    except UsageCursorError as exc:
        raise UnprocessableError("usage_cursor_invalid") from exc

    async with async_session_factory() as session:
        page = await UsageRepository(session).list_agent_sessions(
            filters=UsageFilters(
                project_name=project_name,
                providers=_multi(provider),
                models=_multi(model),
                since=_utc_instant(since),
                until=_utc_instant(until),
            ),
            limit=limit,
            cursor=decoded,
        )
    titles = await asyncio.to_thread(_project_titles, (item["project_name"] for item in page["items"]))
    page["items"] = [{**item, "project_title": titles.get(item["project_name"])} for item in page["items"]]
    return UsageAgentSessionPage.model_validate(page)


@router.get("/usage/sessions/{session_id}", response_model=UsageAgentSessionDetail)
async def get_usage_session(session_id: str) -> UsageAgentSessionDetail:
    """一个 Agent 会话的明细：按时间每条记录一行，不套列表的筛选。"""
    async with async_session_factory() as session:
        items = await UsageRepository(session).list_agent_session_records(session_id)
    if not items:
        raise NotFoundError("usage_session_not_found")
    return UsageAgentSessionDetail(session_id=session_id, items=[UsageAgentSessionRecord(**item) for item in items])


# --- 汇总读接口（GET /usage/summary）---------------------------------------------------
# 设置页总览与顶栏入口共用这一次请求：KPI、日桶趋势、三维构成、需要关注与筛选候选值。
# 聚合规则在 lib/billing/usage_summary.py，这里只负责取参、取行与形状声明。


@router.get("/usage/summary", response_model=UsageSummaryResponse)
async def get_usage_summary(
    locale: Locale,
    tz: str = Query("UTC", description="IANA 时区名，按此切天"),
    project_name: str | None = Query(None, description="项目名称（空串筛选端点试跑）"),
    provider: str | None = Query(None, description="按供应商筛选"),
    model: str | None = Query(None, description="按模型筛选"),
    media_type: CallType | None = Query(None, description="媒体类型 (image/video/text/audio)"),
    since: datetime | None = Query(None, description="起始时刻（含），ISO 8601，无时区按 UTC"),
    until: datetime | None = Query(None, description="结束时刻（不含），ISO 8601，无时区按 UTC"),
    view: UsageView = Query("generation", description="决定筛选候选值列哪个视图的项目、供应商与模型；合计不分视图"),
) -> dict[str, object]:
    """一次返回总览所需的全部聚合；不传 since / until 即全部时间。

    合计、趋势与构成包含 Agent 记录（构成里 Agent 会话单独占一项），「需要关注」只统计生成调用。

    不收 ``status``：pending 不进聚合，其余三个终态一起构成 KPI 的口径，按状态再切会让
    调用次数与成功率互相矛盾。记录表的状态筛选带上来时在此被忽略。

    since / until 展开的日桶超过 ``MAX_DAILY_BUCKETS`` 返回 422：桶数由这两个时刻直接决定，
    不设上界会让一对离谱的时刻在服务端同步铺出几百万个桶。
    """
    # 解析不了的时区名直接 422，不静默回落 UTC——切天口径错了整张趋势图都会错位。
    try:
        zone = await asyncio.to_thread(ZoneInfo, tz)
    except (KeyError, ValueError, OSError) as exc:
        raise UnprocessableError("usage_timezone_invalid") from exc
    since_utc = _utc_instant(since)
    until_utc = _utc_instant(until)
    filters = UsageFilters(
        project_name=project_name,
        providers=(provider,) if provider else (),
        models=(model,) if model else (),
        media_types=(media_type,) if media_type else (),
        since=since_utc,
        until=until_utc,
    )

    async with async_session_factory() as session:
        repo = UsageRepository(session)
        rows = await repo.fetch_summary_rows(filters=filters)
        options = await repo.fetch_usage_filter_options(agent=_view_filter(view), locale=locale)

    # 仓储按默认语言给出目录里的显示名；有译名表的内置供应商按请求语言改写，自定义供应商
    # 用户自填的名字原样保留，与 /providers 目录同一张表。
    localized = UsageFilterOptions(
        projects=options.projects,
        providers=[
            (provider_id, translate_or(f"provider_name_{provider_id}", label, locale))
            for provider_id, label in options.providers
        ],
        models=options.models,
    )
    try:
        summary = build_summary(rows, tz=zone, since=since_utc, until=until_utc, filter_options=localized)
    except UsageWindowTooWideError as exc:
        raise UnprocessableError("usage_range_too_wide") from exc
    summary["attention"] = await asyncio.to_thread(_with_segment_refs, cast(list[dict[str, Any]], summary["attention"]))
    filter_options = cast(dict[str, Any], summary["filter_options"])
    filter_options["project_titles"] = await asyncio.to_thread(_project_titles, filter_options["projects"])
    return summary
