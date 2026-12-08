"""HTTP schemas for providers."""

from __future__ import annotations

from typing import Annotated

from juling_market_core.video_backend_contract import VideoAudioMode
from pydantic import AfterValidator, BaseModel, Field

from app.config.resolver import VoiceConsistency


class ModelInfoResponse(BaseModel):
    display_name: str
    media_type: str
    capabilities: list[str]
    default: bool
    # 时长联动约束（分辨率↔时长、参考图↔时长）不在目录里透出：收窄结果由
    # /providers/video-capabilities 与 /projects/{name}/video-capabilities 按上下文算好回给
    # 前端，规则只在 app.config.resolver 一处。
    supported_durations: list[int] = []
    resolutions: list[str] = []
    # 图片模型的有效画质可选值（条目的画质取值与调用端点是否接受显式画质两侧求值，见
    # app.integrations.backends.image_capabilities.builtin_image_quality_options），按条目里的顺序；没有时为空。
    # 项目把选择存在 model_settings["<供应商>/<模型>"].quality。
    qualities: list[str] = []
    # 成片音轨形态（``VideoAudioMode``：可控 / 恒有声 / 恒无声），按执行路径各给一份——同一
    # model 在图生与参考生两条子路径上的请求形态可以不同（可灵 v3-omni 的多图主体子路径不带
    # 音轨开关）。设置页按当前生效的桶取对应字段决定开关是否可交互，能力线渲染按「非恒无声即
    # 有音轨」判定；前端不解读 capabilities token，也不自行合成三态。
    # 真相源是 backend 的 VideoCapabilities（app.config.resolver.builtin_video_audio_track）；
    # 非视频 model 恒 always_off。
    audio_track: str = VideoAudioMode.ALWAYS_OFF.value
    reference_route_audio_track: str = VideoAudioMode.ALWAYS_OFF.value
    # 无项目上下文（全局设置「模型选择」）下的声音一致性档位：generation_mode 未知，故按非参考
    # 生视频路径派生，native 恒降格。派生走 app.config.resolver.derive_voice_consistency 这唯一
    # 一处公式，前端只读枚举。有项目上下文时改用 /projects/{name}/video-capabilities（同一函数、
    # 带真实 generation_mode），本字段不参与。
    voice_consistency: VoiceConsistency = "none"


class ProviderSummary(BaseModel):
    id: str
    display_name: str
    description: str
    status: str
    media_types: list[str]
    capabilities: list[str]
    # 凭证（界面称「密钥」）条数；没有凭证时为 0。
    credential_count: int
    models: dict[str, ModelInfoResponse]


class ProvidersListResponse(BaseModel):
    providers: list[ProviderSummary]


class FieldInfo(BaseModel):
    key: str
    label: str
    type: str
    required: bool
    is_set: bool
    value: str | None = None
    value_masked: str | None = None
    placeholder: str | None = None


class CredentialSecretField(BaseModel):
    """凭证表单需渲染的 secret 输入字段（按 provider 的 required ∩ secret ∩ 凭证键派生）。

    驱动设置页凭证表单渲染：单 secret provider 给 ``[api_key]``（见 ADR 0037），可灵给
    ``[api_key, access_key, secret_key]``（二选一分组见 ``secret_field_groups``）。
    key 名全程同名，前端据此读写各字段。
    """

    key: str
    label: str


class ProviderConfigResponse(BaseModel):
    id: str
    display_name: str
    description: str
    status: str
    media_types: list[str]
    fields: list[FieldInfo]
    # 该供应商凭证是否接受自定义 base_url（真相源：optional_keys 含 base_url）。
    # base_url 随凭证走、不进 fields，前端据此决定是否在密钥表单渲染 URL 输入。
    supports_base_url: bool
    # 凭证表单应渲染的 secret 字段（有序，真相源：registry required_keys ∩ secret_keys ∩ 凭证键）。
    secret_fields: list[CredentialSecretField]
    # 凭证「二选一」分组：前端据此校验「至少一组的字段全部填写」而非「全部字段都填写」
    # （真相源：registry credential_groups；空声明时 router 回退为 [全部 secret_fields]，
    # 与迁移前「全部必填」语义等价）。
    secret_field_groups: list[list[str]]


class ConnectivityCheckResponse(BaseModel):
    success: bool
    available_models: list[str]
    message: str


class CredentialResponse(BaseModel):
    id: int
    provider: str
    name: str
    api_key_masked: str | None = None
    credentials_filename: str | None = None
    base_url: str | None = None
    # 逐字段独立脱敏（不把两段当一个 secret）；除可灵外恒为 None（见 ADR 0037）。
    access_key_masked: str | None = None
    secret_key_masked: str | None = None
    is_active: bool
    created_at: str


class CredentialListResponse(BaseModel):
    credentials: list[CredentialResponse]


def _stripped(v: str | None) -> str | None:
    """Trim surrounding whitespace from credential string inputs.

    Pasted keys often carry stray leading/trailing whitespace or newlines that
    silently break auth; normalizing at the API boundary covers the frontend and
    any direct/third-party caller. Unset fields keep their None default (the
    validator runs only on provided values), so PATCH preserve-semantics — an
    omitted secret leaves the stored value untouched — are unaffected.
    """
    return v.strip() if isinstance(v, str) else v


_StrippedStr = Annotated[str, AfterValidator(_stripped)]


_StrippedOptStr = Annotated[str | None, AfterValidator(_stripped)]


class ProviderMultiplierResponse(BaseModel):
    """供应商倍率：``multiplier`` 是生效值，``default`` 是没有设置时的值。"""

    multiplier: float
    default: float


class ProviderMultiplierUpdate(BaseModel):
    """设置供应商倍率；``null`` 表示恢复默认值。"""

    multiplier: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None


class CreateCredentialRequest(BaseModel):
    name: _StrippedStr
    api_key: _StrippedOptStr = None
    base_url: _StrippedOptStr = None
    access_key: _StrippedOptStr = None
    secret_key: _StrippedOptStr = None


class UpdateCredentialRequest(BaseModel):
    name: _StrippedOptStr = None
    api_key: _StrippedOptStr = None
    base_url: _StrippedOptStr = None
    access_key: _StrippedOptStr = None
    secret_key: _StrippedOptStr = None
