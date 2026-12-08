"""HTTP schemas for market."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas._market_installations import EntryInstallationResponse
from app.schemas.custom_endpoints import CustomEndpointResponse


class MarketIndexSummary(BaseModel):
    name: str
    description: str | None = None
    homepage: str | None = None


class MarketSourceResponse(BaseModel):
    id: int
    kind: str
    display_name: str
    address: str
    index_url: str
    canonical_key: str
    is_enabled: bool
    position: int
    status: str
    last_error: str | None
    fetched_at: str | None
    created_at: str | None
    updated_at: str | None
    #: 快照中本客户端认识的条目数（未知 ``type`` 不计）。
    entry_count: int
    #: 快照索引的顶层信息；从未成功抓取时为 null。
    index: MarketIndexSummary | None


class MarketSourceListResponse(BaseModel):
    sources: list[MarketSourceResponse]


class MarketEntryResponse(BaseModel):
    source_id: int
    source_display_name: str
    type: str
    slug: str
    path: str
    name: str
    author: str
    version: str
    media_type: str
    description: str | None
    homepage: str | None
    #: 索引里的 icon 相对路径；非 null 时经 ``/market/sources/{id}/entries/{slug}/icon`` 取图。
    icon: str | None
    min_app_version: str | None
    #: 当前应用版本满足 ``min_app_version``；无要求或读不到应用版本时为 true。
    min_app_version_satisfied: bool
    installation: EntryInstallationResponse | None = None


class MarketEntryListResponse(BaseModel):
    entries: list[MarketEntryResponse]
    #: 当前应用版本；读不到时为 null。
    app_version: str | None


class MarketEntrySourceSummary(BaseModel):
    id: int
    kind: str
    display_name: str
    canonical_key: str
    is_enabled: bool
    status: str
    fetched_at: str | None
    index: MarketIndexSummary | None


class MarketEntryAggregateResponse(BaseModel):
    source_id: int
    slug: str
    #: 官方服务取整后的展示值，原样展示。
    installs: int
    rating_count: int
    #: 评分人数不足官方服务的阈值时为 null，只展示人数。
    rating_average: float | None


class MarketEntryAggregateListResponse(BaseModel):
    items: list[MarketEntryAggregateResponse]


class RateMarketEntryRequest(BaseModel):
    stars: int = Field(ge=1, le=5, strict=True)


class MarketEntryDetailResponse(BaseModel):
    entry: MarketEntryResponse
    source: MarketEntrySourceSummary
    app_version: str | None


class MarketEntryDefinitionResponse(BaseModel):
    #: 市场源里的定义文件按 JSON 解析后的原文，未经定义校验。
    definition: Any
    entry_matches_definition: bool
    #: 定义是 JSON 对象时的摘要；安装时须原样带回，证明确认的就是这份定义。
    definition_digest: str | None


class AddMarketSourceRequest(BaseModel):
    address: str = Field(max_length=2048)
    display_name: str | None = Field(default=None, max_length=128)


class UpdateMarketSourceRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=128)
    is_enabled: bool | None = None


class ReorderMarketSourcesRequest(BaseModel):
    ids: list[int]


class InstallMarketEntryRequest(BaseModel):
    #: 确认页展示的定义摘要。安装时重新抓取，内容与用户核对过的不同即拒装。
    definition_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    overwrite_endpoint_id: int | None = Field(default=None, gt=0)


class InstallMarketEntryResponse(BaseModel):
    endpoint: CustomEndpointResponse
    installation: EntryInstallationResponse
