"""HTTP schemas for custom providers."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from juling_market_core.endpoint_definition import COMFYUI_KIND
from app.services.catalog.query import binding_key
from app.integrations.custom_provider import is_custom_endpoint
from app.integrations.custom_provider.capabilities import CHANNEL_FACT_OVERRIDE_KEYS
from app.integrations.custom_provider.endpoints import ENDPOINT_REGISTRY, EndpointSpec
from app.integrations.custom_provider.model_facts import ALL_MODEL_FACT_OVERRIDE_KEYS
from app.integrations.custom_provider.path_overrides import BaseUrlRule
from pydantic import AfterValidator, BaseModel, Field, field_validator


def _validate_endpoint(value: str) -> str:
    """Pydantic 层校验内置键或合法的自定义端点键形状；存在性由写入事务异步确认。"""
    if value not in ENDPOINT_REGISTRY and not is_custom_endpoint(value):
        raise ValueError(f"unknown endpoint: {value!r}")
    return value


# 写入路径上的 endpoint 字段统一走运行时校验，键集合自动跟随 ENDPOINT_REGISTRY；
# 响应路径不需校验，直接 str。
EndpointType = Annotated[str, AfterValidator(_validate_endpoint)]


DiscoveryFormatLiteral = Literal["openai", "google", "comfyui"]


# 并发上限定型字段：可空正整数（≥1）；None = 未设置 → 容量装载回退全局默认。
MaxWorkers = Annotated[int | None, Field(default=None, ge=1)]


# 开放给用户覆盖的能力维度（docs/adr/0104）：模型事实（文本的图片输入、结构化输出、最大输出 token；图片的
# 文生图、图生图；视频的可选时长、分辨率与时长联动约束）与视频的通道事实（输入模式、参考上限、提示词长度
# 上限、音轨形态）。每个维度整体替换、优先级最高。未列入的键即便是合法字段名也不落库。
CAPABILITY_OVERRIDE_ALLOWLIST = CHANNEL_FACT_OVERRIDE_KEYS | ALL_MODEL_FACT_OVERRIDE_KEYS


def _narrow_to_allowlist(overrides: dict[str, object]) -> dict[str, object]:
    """收窄至开放白名单。写入侧与回显侧共用，两处键集合同源而非各自推导后靠注释约定一致。"""
    return {k: v for k, v in overrides.items() if k in CAPABILITY_OVERRIDE_ALLOWLIST}


logger = logging.getLogger(__name__)


class ModelInput(BaseModel):
    model_id: str
    display_name: str
    endpoint: EndpointType
    is_default: bool = False
    is_enabled: bool = True
    resolution: str | None = None
    # 稀疏覆盖字典：模型事实维度与视频通道事实维度（docs/adr/0104）；None 或键缺席 = 跟随条目与通道声明。
    # 保存模型列表是整体替换语义，本字段必须随列表回传，否则存量覆盖被清空。
    capability_overrides: dict[str, object] | None = None
    # 路径覆盖：请求名 → 整条替换的路径（docs/adr/0101），与 capability_overrides 一样须随列表回传。
    # 空字典收敛为 None。
    path_overrides: dict[str, str] | None = None

    @field_validator("path_overrides")
    @classmethod
    def _empty_path_overrides_to_none(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        return value or None

    # 供应商模型倍率（docs/adr/0100），与供应商倍率相乘后作用在整笔参考费用上。
    multiplier: float = Field(default=1.0, ge=0, allow_inf_nan=False)
    # 条目绑定（docs/adr/0105）：「模型厂商/官方模型名」；None = 按名字对应条目。与覆盖同理须随列表回传。
    entry_binding: str | None = None

    @field_validator("entry_binding")
    @classmethod
    def _entry_binding_shape(cls, value: str | None) -> str | None:
        """条目绑定只校验形状「模型厂商/官方模型名」，不校验条目是否还在目录里：官方数据删掉条目后，存量绑定
        随整表 PUT 回传时不能把与它无关的编辑堵在 422 上；读取侧对找不到的绑定回到按名字对应。"""
        value = (value or "").strip() or None
        if value is not None and binding_key(value, "text") is None:
            raise ValueError("entry_binding must look like 'maker/name'")
        return value

    @field_validator("capability_overrides")
    @classmethod
    def _keep_open_capabilities_only(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        """静默剔除开放白名单外的覆盖键，空字典收敛为 None。

        白名单外的键只能由手工改库产生：界面既不显示也没有入口能删，写入侧若为此报错，用户
        会被堵在一个自己无法处置的 422 上，连改显示名都保存不了。剔除即这类键的唯一出口，
        落库的覆盖字典因此只含当前开放的维度。剔除对用户静默，但落一条 warning：这是数据被
        丢弃的唯一痕迹，运维排查"我改的库值怎么没了"时需要它。
        """
        if not value:
            return None
        kept = _narrow_to_allowlist(value)
        if dropped := sorted(value.keys() - kept.keys()):
            logger.warning("能力覆盖含未开放键，保存时已剔除: %s", ", ".join(dropped))
        return kept or None

    def to_db_dict(self, endpoint_spec: EndpointSpec) -> dict:
        """返回适合写入数据库的字典。

        价格不在模型行上：模型按所对应条目的价目表计价（docs/adr/0106）。可选时长与最大输出 token 只以能力覆盖
        的形式保存，保存时不预填：预设只用于新建模型条目时预填与运行时回落（``docs/adr/0105``）。

        ComfyUI 视频端点的可选时长默认只含 workflow 的原生时长，用户增删后的档位存为 ``durations`` 覆盖
        （``docs/adr/0082``、``0104``）：与端点推导的档位相同时不存；端点驱动不了时长（档位为空集）时一律不存，
        这一维由 workflow 固定。

        媒体类型读调用方已解析好的 spec：``ce-`` 端点的媒体类型写在它那份定义里，键前缀推不出来。
        """
        d = self.model_dump()
        overrides = d.get("capability_overrides")
        if endpoint_spec.kind == COMFYUI_KIND and isinstance(overrides, dict) and "durations" in overrides:
            endpoint_durations = endpoint_spec.endpoint_durations or []
            durations = overrides.get("durations")
            if not endpoint_durations or (
                isinstance(durations, list) and sorted(set(durations)) == sorted(set(endpoint_durations))
            ):
                overrides = {k: v for k, v in overrides.items() if k != "durations"}
            d["capability_overrides"] = overrides or None
        return d


class CreateProviderRequest(BaseModel):
    display_name: str
    discovery_format: DiscoveryFormatLiteral
    base_url: str
    extra_base_urls: list[str] | None = None
    api_key: str
    models: list[ModelInput] = []
    image_max_workers: MaxWorkers
    video_max_workers: MaxWorkers
    audio_max_workers: MaxWorkers


class UpdateProviderRequest(BaseModel):
    display_name: str | None = None
    base_url: str | None = None
    extra_base_urls: list[str] | None = None
    api_key: str | None = None


class FullUpdateProviderRequest(BaseModel):
    """PUT 全量更新：provider 元数据，以及可选的模型列表。

    ``models`` 不传（``None``）时不改模型：供应商详情的模型经供应商模型接口逐个保存，整表回传会覆盖其间单行的
    启停与设置。传列表时整体替换。
    """

    display_name: str
    base_url: str
    extra_base_urls: list[str] | None = None
    api_key: str | None = None  # None = 不修改
    models: list[ModelInput] | None = None
    # 并发上限随 PUT 全量提交（空输入 → None → 全局默认）；None 即清除，非"不修改"。
    image_max_workers: MaxWorkers
    video_max_workers: MaxWorkers
    audio_max_workers: MaxWorkers


class ConnectivityCheckRequest(BaseModel):
    # 连通性检查故意接受任意字符串，由 _run_connectivity_check 软失败返回 200 + success=False。
    discovery_format: str
    base_url: str
    extra_base_urls: list[str] | None = None
    api_key: str


class EndpointRequestDescriptor(BaseModel):
    """调用端点发出的一条可覆盖路径的请求，与 app.integrations.custom_provider.path_overrides.EndpointRequest 对齐。"""

    name: str
    # 前端 i18n key（dashboard ns）。
    display_name_key: str
    default_path: str
    placeholders: list[str]
    base_url_rule: BaseUrlRule


class ModelResponse(BaseModel):
    id: int
    model_id: str
    display_name: str
    endpoint: str
    is_default: bool
    is_enabled: bool
    resolution: str | None = None
    # 系统判定值（四字段全量），video endpoint 才有；非 video 或 endpoint 声明异常时为 None。
    system_capabilities: dict[str, object] | None = None
    # 用户覆盖（稀疏字典），与 system_capabilities 平凡合并即为生效值。
    capability_overrides: dict[str, object] | None = None
    # 生效的路径覆盖（docs/adr/0101）：端点定义里已不存在的请求名不回显，下次保存随之丢弃。
    path_overrides: dict[str, str] | None = None
    # 当前端点可覆盖路径的请求（请求名、显示名 key、默认路径），供界面渲染请求地址。
    requests: list[EndpointRequestDescriptor] = []
    # 供应商模型倍率与条目绑定，原样回显供整表 PUT 回传。
    multiplier: float = 1.0
    entry_binding: str | None = None
    # 对应到的条目摘要（maker / name / media_type / display_name / priced）；对应不上条目时为 None，
    # 这个模型的调用记为未定价。
    matched_entry: dict[str, object] | None = None
    # 图片模型的有效画质可选值（条目的画质取值与调用端点是否接受显式画质两侧求值，见
    # app.integrations.backends.image_capabilities.custom_image_quality_options），按条目里的顺序；没有或端点解析不出时为空。
    qualities: list[str] = []


class ProviderResponse(BaseModel):
    id: int
    display_name: str
    discovery_format: str
    base_url: str
    extra_base_urls: list[str] = Field(default_factory=list)
    api_key_masked: str
    models: list[ModelResponse]
    created_at: str | None = None
    image_max_workers: int | None = None
    video_max_workers: int | None = None
    audio_max_workers: int | None = None


class ConnectivityCheckResponse(BaseModel):
    success: bool
    message: str
    model_count: int = 0


class DiscoverResponse(BaseModel):
    models: list[dict] = []
    # 该协议没有可枚举的模型列表。ComfyUI 的「模型」是 workflow 里的节点选择，服务端给不出
    # 与模型行对应的清单——回一个空列表会被读成「一个都没发现」，前端据此显示「请检查凭证」。
    # 前端据本位用一段说明替代「发现模型」按钮。
    not_applicable: bool = False
    reason: str | None = None


class DiscoverAnthropicRequest(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    from_custom_provider_id: int | None = None
    protocol: Literal["anthropic", "openai"] = "anthropic"


class EndpointDescriptor(BaseModel):
    """前端从 catalog API 拿到的单条 endpoint 描述（与 app.integrations.custom_provider.endpoints.EndpointSpec 对齐，去掉闭包）。"""

    key: str
    media_type: str
    family: str
    # 实现形态："python"（backend 代码）| "declarative"（声明式定义）| "comfyui"（workflow
    # 与节点绑定）。前端据此决定「复制为我的 / 查看定义」是否可见（只对声明式端点成立），并
    # 按供应商协议过滤端点选择器的选项。
    kind: str
    # 端点来源：内置（随版发布，不可编辑删除）或用户自定义（落 custom_endpoint 表）。
    # 前端据此分组，并只对 custom 开放编辑与删除。
    source: Literal["builtin", "custom"] = "builtin"
    display_name_key: str
    # 声明式端点的显示名（定义里的 meta.name，专有名词不翻译）；Python 内置为 None，
    # 由前端按 display_name_key 取 i18n 文案。两者恰有其一，前端取名时先看本字段。
    display_name: str | None = None
    request_method: str
    request_path_template: str
    image_capabilities: list[str] | None = None  # image 类填能力字符串列表，其他为 None
    # 该 endpoint 的执行层是否真的下传尾帧约束；仅 video 类有意义。前端据此收窄 last_frame
    # 覆盖控件里「强制开」的可选范围——否则用户只能撞上写入侧的 422 才知道这条路不通。
    end_image_capable: bool = False
    # 参数约束四项，只有 ComfyUI 端点会取非默认值（``docs/adr/0082``）：尺寸 / 时长这两维由节点
    # 绑定决定 剧灵 驱不驱动得了，驱动不了时对应的选择器禁用并明示；native_resolution 是不选
    # 档位时这份 workflow 实际会出的那一档，用作分辨率选择器的空值占位。
    size_fixed: bool = False
    duration_fixed: bool = False
    # 档位为空的第二种成因：frames 绑了却读不到帧率来源。与 duration_fixed 同为「只挑文案」的一位。
    duration_frame_rate_missing: bool = False
    # 档位根本给不出来（frames 未绑定、绑了却没有帧率来源，或帧率有但换算不出整秒档位）：时长
    # 这一维不由 剧灵 驱动，模型行的档位编辑区只读、项目页的时长控件不渲染。上面两位都是它的
    # 子集，只决定文案说「天生固定」「缺帧率来源、补一处」还是「换算不出整秒时长」。
    duration_tier_empty: bool = False
    native_resolution: str | None = None
    # 可覆盖路径的请求（docs/adr/0101）；空列表 = 该端点不开放修改请求地址。
    requests: list[EndpointRequestDescriptor] = []


class EndpointCatalogResponse(BaseModel):
    endpoints: list[EndpointDescriptor]
