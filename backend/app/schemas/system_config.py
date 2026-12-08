"""HTTP schemas for system config."""

from __future__ import annotations

from datetime import date
from typing import Literal

from app.integrations.backends.generation_type_buckets import BucketDimension, GenerationTypeBucket
from pydantic import BaseModel

#: 引用处提示的状态：即将下线、已下线，以及引用的模型不在清单里、本地也没有已下线条目的「不可用」。
NoticeStatus = Literal["retiring", "discontinued", "unavailable"]


class LifecycleNotice(BaseModel):
    """引用处的下线提示：状态、关停日期、官方后继，以及每个引用位置可一键切换的目标。"""

    status: NoticeStatus
    shutdown_date: date | None
    #: 官方后继的条目引用（「模型厂商/官方模型名」）与条目名；没有登记后继时为 None。
    successor: str | None
    successor_name: str | None
    #: 引用位置（``default`` 为默认层，其余为该媒体类型的任务类型桶）→ 一键切换的目标 ``provider/model``；
    #: 同一供应商下没有对应到后继、且是该位置候选的供应商模型时为 None，只展示后继名称。
    switch_targets: dict[str, str | None]


class FilteredCandidate(BaseModel):
    """默认层里有、某个任务类型桶因能力不满足而没有列出的模型。"""

    option: str  # "provider_id/model_id"
    # 不满足的能力维度，键与能力接口同名；为空表示判定不出（调用端点已下线、调用通道没有声明能力）。
    unmet: list[BucketDimension]


class MediaCandidates(BaseModel):
    """单一 media_type 的候选：默认层全量 + 各任务类型桶过滤后的子集，以及各桶滤掉的模型与原因。"""

    default: list[str]
    buckets: dict[GenerationTypeBucket, list[str]]
    # 只收默认层里的模型：停用、已下线或低于最低应用版本的模型不在默认层，也就不在这里。
    filtered: dict[GenerationTypeBucket, list[FilteredCandidate]]


class ModelCandidatesResponse(BaseModel):
    image: MediaCandidates
    video: MediaCandidates
    # 供应商 id → 按请求语言成文的名字；与 options 同口径（同一条 translate_or 路径）。
    provider_names: dict[str, str]
    # "provider_id/model_id" → 按请求语言成文的模型名；键覆盖全部媒体类型的候选（含 options
    # 才用到的 text / audio），前端下拉据此显示译名。
    model_names: dict[str, str]
    # "provider_id/model_id" → 下线提示，收即将下线与已下线的供应商模型（含不在候选里的），以及设置与项目里引用的
    # 清单之外的模型（已下线或不可用），覆盖全部媒体类型；引用了它的下拉就地展示。
    lifecycle: dict[str, LifecycleNotice]


class SystemConfigPatchRequest(BaseModel):
    default_video_backend: str | None = None
    # 视频任务类型桶（docs/adr/0054）：i2v = 图生视频 / 宫格，r2v = 参考生视频；空值 = 回退默认层
    default_video_backend_i2v: str | None = None
    default_video_backend_r2v: str | None = None
    default_image_backend: str | None = None
    default_image_backend_t2i: str | None = None
    default_image_backend_i2i: str | None = None
    default_text_backend: str | None = None
    shared_text_backend: str | None = None
    import_agent_text_backend: bool = False
    default_audio_backend: str | None = None
    narration_voice: str | None = None
    narration_speed: float | None = None
    # 市场源 GitHub raw 代理前缀：空串 = 直连
    market_github_proxy_prefix: str | None = None
    video_generate_audio: bool | None = None
    video_poll_timeout_seconds: int | None = None
    anthropic_api_key: str | None = None
    anthropic_base_url: str | None = None
    anthropic_model: str | None = None
    anthropic_default_haiku_model: str | None = None
    anthropic_default_opus_model: str | None = None
    anthropic_default_sonnet_model: str | None = None
    claude_code_subagent_model: str | None = None
    agent_session_cleanup_delay_seconds: int | None = None
    agent_max_concurrent_sessions: int | None = None
    # 文本任务档位（docs/adr/0051）：调用点在代码里固定归档，这里只配置每档的 backend；
    # 各档未设置回退 default_text_backend。
    text_backend_simple: str | None = None
    text_backend_complex: str | None = None


class AutoBackendsResponse(BaseModel):
    """各用途在项目与全局各层都留空时自动选中的模型（``provider/model``）；没有可用供应商时为 None。"""

    t2i: str | None
    i2i: str | None
    i2v: str | None
    r2v: str | None
    text: str | None


class RecommendationChangeItem(BaseModel):
    """一处推荐变化：内置供应商在这个媒体类型下现在推荐 ``recommended``（``provider/model``）。

    ``current`` 是这个媒体类型的全局默认模型，没有设置时为 None。
    """

    media_type: str
    provider_id: str
    recommended: str
    current: str | None


class RecommendationChangesResponse(BaseModel):
    changes: list[RecommendationChangeItem]


class AcknowledgeRecommendationRequest(BaseModel):
    """处理一条推荐变化：``apply`` 为真时改用推荐模型作为这个媒体类型的全局默认模型，否则保留当前设置。"""

    media_type: Literal["text", "image", "video", "audio"]
    recommended: str
    apply: bool


class NarrationDefaultsResponse(BaseModel):
    """新建 TTS 项目的预填值；未配置任何音频供应商时 ``audio_backend`` 为 None。"""

    audio_backend: str | None
    narration_voice: str
    narration_speed: float | None


class TtsVoiceOption(BaseModel):
    id: str
    label: str


class TtsModelCapabilitiesResponse(BaseModel):
    supports_speed: bool
    # 该模型所用调用端点的音色表（同一供应商的不同端点音色不同）；设置页据此列出可选音色，音色仍可自由填写。
    voices: list[TtsVoiceOption]
