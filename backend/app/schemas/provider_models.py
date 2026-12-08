"""HTTP schemas for provider models."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from juling_catalog_core import MediaType
from app.services.catalog.composition import EntrySource
from app.services.catalog.lifecycle import LifecycleStatus
from pydantic import BaseModel, Field

from app.schemas.catalog import NewEntryBody
from app.schemas.custom_providers import EndpointRequestDescriptor

ModelFlag = Literal["discontinued", "retiring", "unpriced", "modified"]


class LifecycleResponse(BaseModel):
    """供应商模型所对应条目在今天的生命周期（UTC 日期）：状态、关停日期与官方后继（「模型厂商/官方模型名」）。

    对应不上条目的模型为 ``available``，两个日期字段为 ``null``。
    """

    status: LifecycleStatus
    shutdown_date: date | None = None
    successor: str | None = None


class PriceSummaryItemResponse(BaseModel):
    """一个计费项的单价范围；``per`` 是单价对应的计数量（每百万 token 为 1000000，每张、每秒为 1）。"""

    meter: str
    min_price: float
    max_price: float
    per: int


class PriceSummaryResponse(BaseModel):
    currency: str
    items: list[PriceSummaryItemResponse]


class ProviderModelItem(BaseModel):
    """供应商详情模型列表的一行。

    - ``model_id``：设置与项目里引用这个模型的模型键；``api_model_name`` 是发给供应商的模型名。
    - ``display_name``：对应条目的显示名（自定义供应商取用户填写的名字）；没有时为 ``null``，界面显示模型 ID。
    - ``is_default``：实际生效的默认模型；停用或已下线的模型不标，自定义供应商存下的默认设置不因此改动。
    - ``official``：内置供应商官方收录的模型，只能启用、停用；用户添加的与自定义供应商的模型为 ``false``。
    - ``flags``：``discontinued`` 条目已下线；``retiring`` 条目即将下线（关停日期在 ``lifecycle``）；``unpriced`` 调用费用会记为未定价（对应不上条目或条目没有价格，
      两级倍率之积为 0 时不计费，不标）；``modified`` 用户改过对应的条目，不再随官方更新。
    - ``endpoint``：自定义供应商模型的调用端点键；内置供应商为 ``null``。
    - ``lifecycle``：所对应条目在今天的生命周期。已下线的模型仍在列表里，但不进入任何候选、也不能调用。
    - ``min_app_version``：官方收录的模型标注的最低应用版本；没有标注、或不是官方收录的模型时为 ``null``。
    - ``min_app_version_satisfied``：应用版本达到 ``min_app_version``。不满足的模型排在列表末尾，``enabled`` 与
      ``is_default`` 为假，不进入任何候选、不作默认模型、也不能调用；不能启用，也没有模型设置可读（docs/adr/0103）。
    """

    model_id: str
    api_model_name: str
    display_name: str | None
    media_type: MediaType
    enabled: bool
    is_default: bool
    official: bool
    flags: list[ModelFlag]
    price: PriceSummaryResponse | None
    lifecycle: LifecycleResponse
    endpoint: str | None = None
    min_app_version: str | None = None
    min_app_version_satisfied: bool = True


class ProviderModelsResponse(BaseModel):
    """``discoverable``：供应商可以「获取模型」（自定义供应商的 ComfyUI 协议与没有模型列表接口的内置供应商不行）。"""

    models: list[ProviderModelItem]
    discoverable: bool = False


class ProviderModelEnabledUpdate(BaseModel):
    """启用或停用一个供应商模型；自定义供应商的模型停用时同时取消默认。"""

    model_id: str
    enabled: bool


class AddProviderModelRequest(BaseModel):
    """按 ID 添加：``media_type`` 用来区分两栖模型，以及给对应不上条目的模型指定媒体类型；``entry_binding`` 是
    用户为它指定的条目（「模型厂商/官方模型名」）。``endpoint`` 是新模型的调用端点，不给时按名字推断
    （docs/adr/0105）；内置供应商只接受它在该媒体类型下的内置调用端点，对上官方收录的模型时忽略。"""

    model_id: Annotated[str, Field(min_length=1, max_length=128)]
    media_type: MediaType | None = None
    entry_binding: str | None = None
    endpoint: str | None = None


class DiscoveredModelItem(BaseModel):
    """获取到的一个模型。

    - ``recognized``：自定义供应商为名字对应上了条目；内置供应商为对上了清单里官方收录的模型（API 模型名精确匹配），
      ``model_key`` 是它的模型键，对不上时为 ``null``。
    - ``media_type``：对应上的取条目或官方收录模型的，对应不上的按名字推断；添加时作为用户添加的模型的媒体类型。
    - ``matched_entry``：对应到的条目摘要。
    - ``endpoint`` 与 ``endpoint_by_media_type``：自定义供应商的默认调用端点，以及改为对应其他媒体类型的条目时
      各媒体类型下的默认端点；内置供应商为 ``null``。
    """

    model_id: str
    display_name: str
    media_type: MediaType
    recognized: bool
    model_key: str | None = None
    matched_entry: dict[str, Any] | None = None
    endpoint: str | None = None
    endpoint_by_media_type: dict[str, str] | None = None
    is_default: bool = False
    is_enabled: bool = True
    max_output_tokens: int | None = None


class DiscoverProviderModelsResponse(BaseModel):
    """获取模型的结果。``not_applicable`` 为真时这个供应商没有模型列表接口，``reason`` 说明原因。"""

    models: list[DiscoveredModelItem] = []
    not_applicable: bool = False
    reason: str | None = None


class AddProviderModelResponse(BaseModel):
    """``official`` 为真时对上了官方收录的模型，添加即启用它。"""

    model: ProviderModelItem
    official: bool


class CapabilityViewResponse(BaseModel):
    """「这个供应商支持的参数」：每个维度的原值（没有能力覆盖时运行时采用的值，``null`` 表示未收录）、生效的能力
    覆盖与生效值。``editable`` 是可以修改的维度，按界面顺序；官方收录的模型为空。``displayed`` 是界面要显示的全部维度，
    按界面顺序，不在 ``editable`` 里的只读。"""

    media_type: str
    editable: list[str]
    displayed: list[str]
    base: dict[str, Any]
    overrides: dict[str, Any]
    effective: dict[str, Any]


class OfficialEntryValues(BaseModel):
    """用户改过的条目在官方数据里的值，供逐项比对与「采用」。"""

    display_name: str
    facts: dict[str, Any]
    price: dict[str, Any] | None


class SharedProviderResponse(BaseModel):
    provider_id: str
    display_name: str


class EntryInfoResponse(BaseModel):
    """供应商模型对应到的条目（合成后），供 Sheet 下段「模型信息」。

    - ``discontinued``：条目在今天（UTC 日期）是否已下线，含关停日期已到的条目。
    - ``price``：价目表（目录数据的格式，可直接作为 ``EntryUpdate.price`` 回写）；没有价目表时为 ``null``。
    - ``source``：``official`` 跟随官方；``modified`` 用户改过，不再随官方更新；``user_created`` 用户新建、由用户填写。
    - ``official``：用户改过、或用户新建的条目日后被官方数据收录时，官方数据里的值（可「恢复官方数据」「改用官方数据」）；
      其余情况为 ``null``。
    - ``shared_with``：同样使用这个条目的其他供应商（已配置密钥的内置供应商与自定义供应商中启用的模型），
      修改与恢复官方数据会一起影响它们。
    """

    maker: str
    name: str
    display_name: str
    media_type: str
    aliases: list[str]
    discontinued: bool
    context_length: int | None
    facts: dict[str, Any]
    price: dict[str, Any] | None
    source: EntrySource
    official: OfficialEntryValues | None
    shared_with: list[SharedProviderResponse]


class EndpointOption(BaseModel):
    """内置供应商下用户添加的模型可选的一个调用端点。``display_name_key`` 是界面文案的 i18n key（dashboard ns），
    声明式端点为空串，名字取 ``display_name``。"""

    key: str
    display_name_key: str
    display_name: str | None = None


class ProviderModelDetail(BaseModel):
    """供应商模型 Sheet 的内容。

    - ``multiplier``：供应商模型倍率；官方收录的模型随官方数据下发、界面不显示，为 ``null``。
    - ``provider_multiplier``：供应商倍率，界面据此提示两级相乘后的最终倍率。
    - ``entry``：对应到的条目；对应不上时为 ``null``，调用费用记为未定价。
    - ``entry_binding``：用户指定的条目绑定（「模型厂商/官方模型名」）；没有绑定、按名字对应时为 ``null``。官方收录的
      模型没有绑定。
    - 自定义供应商的模型另有 ``endpoint``、``resolution``、``path_overrides`` 与 ``requests``（调用端点可覆盖路径的
      请求）；内置供应商为空。
    - 内置供应商下用户添加的模型另有 ``endpoint``（挂接的内置调用端点）与 ``endpoint_options``（这个供应商在该媒体类型下
      可选的内置调用端点，按声明顺序）；官方收录的模型两者为空，端点跟随官方。
    """

    model: ProviderModelItem
    multiplier: float | None
    provider_multiplier: float
    entry: EntryInfoResponse | None
    entry_binding: str | None = None
    capabilities: CapabilityViewResponse
    endpoint: str | None = None
    resolution: str | None = None
    path_overrides: dict[str, str] | None = None
    requests: list[EndpointRequestDescriptor] = []
    endpoint_options: list[EndpointOption] = []


class EntryUpdate(BaseModel):
    """Sheet 下段「模型信息」的修改。``maker``、``name``、``media_type`` 是 Sheet 读到的条目身份，须与这个供应商模型
    当前对应的条目一致；``display_name``、``facts`` 与 ``price`` 没有传的不改，``facts`` 只给要改的模型事实。
    ``price`` 是整份价目表（见 ``EntryInfoResponse.price``），整份替换；显式传 ``null`` 清除价目表，调用费用记为未定价。"""

    maker: str
    name: str
    media_type: MediaType
    display_name: str | None = None
    facts: dict[str, Any] | None = None
    price: dict[str, Any] | None = None


class ProviderModelSettingsUpdate(BaseModel):
    """保存供应商模型 Sheet 的供应商设置与模型信息；没有传的字段不改。

    - 所有供应商模型：``enabled``，以及 ``entry``（修改对应的条目，存为用户副本，条目从此不再随官方更新）。
    - 用户负责的模型：``model_id``（改模型 ID）、``endpoint``（调用端点；内置供应商只能选它在该媒体类型下的内置调用
      端点）、``multiplier``、``capability_overrides``（整份替换，``null`` 或
      空对象表示清除）、``entry_binding``（关联到目录里的另一个模型，须是同媒体类型的现有条目；``null`` 解除，改回
      按名字对应）、``new_entry``（目录里找不到时手动填写：新建条目并绑定到它，目录里已有同名模型时 422；与
      ``entry_binding`` 同传时以 ``new_entry`` 为准）。条目与绑定都随这一次保存写入，任一步被拒则都不落库。
    - 自定义供应商的模型：``is_default``、``path_overrides``、``resolution``。
    """

    enabled: bool | None = None
    is_default: bool | None = None
    model_id: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    multiplier: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    capability_overrides: dict[str, Any] | None = None
    endpoint: str | None = None
    path_overrides: dict[str, str] | None = None
    resolution: str | None = None
    entry: EntryUpdate | None = None
    entry_binding: str | None = None
    new_entry: NewEntryBody | None = None


class ProjectReference(BaseModel):
    name: str
    title: str | None


class ProviderModelReferences(BaseModel):
    """引用这个供应商模型的全局设置键与项目；移除前提示用。"""

    settings: list[str]
    projects: list[ProjectReference]
