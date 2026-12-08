"""Request models for the project API."""

from typing import Annotated, Literal

from app.agent_harness.profile_manifest import ContentMode
from app.services.speech.narration_config import POST_PRODUCTION, NarrationDelivery
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _reject_bool_speech_rate(value: object) -> object:
    """布尔不是语速：Pydantic 非严格模式会把 JSON ``true`` 折成 1.0、``false`` 折成 0.0。

    真相源与数据校验器都把 bool 判为脏值，写入侧若放行，落库后的 1.0 已无从辨认原本是布尔，
    而 0.0 又会被当成「未填」跳过写入——同一类输入两种结局。在进入区间校验前直接拒。
    """
    if isinstance(value, bool):
        raise ValueError("speech rate must be a number, not a boolean")
    return value


#: 创建 / PATCH 请求上的口播语速估算字段类型，两个模型共用同一把布尔守卫。
SpeechRateOverride = Annotated[float | None, BeforeValidator(_reject_bool_speech_rate)]


class CreateProjectRequest(BaseModel):
    name: str | None = None
    title: str | None = None
    style: str | None = ""  # 保留但不再是用户入口
    content_mode: ContentMode | None = "narration"
    aspect_ratio: str | None = "9:16"
    default_duration: int | None = None
    # 单集目标时长（秒）：可选软偏好，非 ad 项目适用；区间校验在 _validated_episode_target_duration。
    episode_target_duration: int | None = None
    # 仅 content_mode=ad：目标总时长（秒）。UI 给四档（15/30/60/90，默认 60），
    # 数据层不硬枚举，任意正整数合法。
    target_duration: int | None = Field(default=None, gt=0)
    # 仅 content_mode=ad：创作诉求短文本（可空，不走 source_loader）
    brief: str | None = None
    # 生成模式：创建时必须显式选择 storyboard 或 reference_video；缺失或旧 grid 值由
    # Pydantic 校验返回 422。创建后不可更改（PATCH 模型结构上无此字段）。
    generation_mode: Literal["storyboard", "reference_video"]
    # 宫格分镜开关：只改变参考图的生产方式，不是独立生成模式；仅 storyboard 生成模式有意义，
    # 创建后可经项目 PATCH 随时切换。ad 项目拒绝开启。
    grid_storyboard: bool = False
    # 口播语速估算（阅读单位 / 秒）项目级覆盖：空 = 回退 app.services.speech.speech_rate 的语言默认。
    # 与 TTS 的 narration_speed（供应商配音倍率）无关，两者不联动。
    speech_rate_units_per_second: SpeechRateOverride = None
    style_template_id: str | None = None
    video_backend: str | None = None
    # 视频任务类型桶（docs/adr/0054）项目级覆盖：i2v = 图生视频 / 宫格，r2v = 参考生视频；
    # 空值 = 回退项目默认（video_backend）与全局层
    video_provider_i2v: str | None = None
    video_provider_r2v: str | None = None
    # 图片任务类型桶（docs/adr/0054）项目级覆盖 + 项目默认模型：t2i = 文生图，i2i = 图生图；
    # 桶为空 = 回退项目默认（default_image_backend）与全局层
    image_provider_t2i: str | None = None
    image_provider_i2i: str | None = None
    default_image_backend: str | None = None
    # 文本任务档位（docs/adr/0051）项目级覆盖 + 项目默认模型；空值 = 继承全局
    text_backend_simple: str | None = None
    text_backend_complex: str | None = None
    default_text_backend: str | None = None
    model_settings: dict[str, dict[str, str | None]] | None = None
    # 旁白交付方式（docs/adr/0089）：必填的项目配置，缺省后期配音。选 TTS 配音时省略的模型、音色、
    # 配音语速以全局默认预填；写入后成为项目快照，不再继承全局默认。显式 null 语速 = 不传语速。
    narration_delivery: NarrationDelivery = POST_PRODUCTION
    audio_backend: str | None = None
    narration_voice: str | None = None
    narration_speed: float | None = None


class EpisodePatch(BaseModel):
    """单集更新请求体。仅包含可写字段；未声明字段会被忽略。"""

    model_config = ConfigDict(extra="ignore")
    episode: int
    script_file: str | None = None


class UpdateProjectRequest(BaseModel):
    title: str | None = None
    style: str | None = None
    aspect_ratio: str | None = None
    default_duration: int | None = None
    # 单集目标时长（秒）：显式 null 清除该偏好；ad 项目对字段出现本身即拒绝
    episode_target_duration: int | None = None
    # 仅 ad 项目：目标总时长（秒），任意正整数合法，不可清空
    target_duration: int | None = Field(default=None, gt=0)
    # 仅 ad 项目：创作诉求短文本；显式 null 清为空字符串
    brief: str | None = None
    # 生成模式创建即定、不可变，PATCH 结构上无 generation_mode 字段；宫格开关随时可切
    grid_storyboard: bool | None = None
    video_backend: str | None = None
    video_provider_i2v: str | None = None
    video_provider_r2v: str | None = None
    image_provider_t2i: str | None = None
    image_provider_i2i: str | None = None
    default_image_backend: str | None = None
    video_generate_audio: bool | None = None
    # 角色声音绑定方式：prompt（默认，voice_style 提示词软约束）/ reference_audio（挂角色参考音频）
    character_voice_binding: str | None = None
    # 旁白交付方式（docs/adr/0089）：随时可改，不让任何已有产物过期；不可清空
    narration_delivery: NarrationDelivery | None = None
    # 旁白配音（TTS）快照：模型（provider/model）/ 音色 / 配音语速，不继承全局默认。
    # TTS 配音项目的模型与音色不可清空；语速 null = 不向供应商传语速
    audio_backend: str | None = None
    narration_voice: str | None = None
    narration_speed: float | None = None
    # 口播语速估算（阅读单位 / 秒）项目级覆盖；null = 清除、回退语言默认
    speech_rate_units_per_second: SpeechRateOverride = None
    # 文本任务档位（docs/adr/0051）项目级覆盖 + 项目默认模型；空值 = 清除、继承全局
    text_backend_simple: str | None = None
    text_backend_complex: str | None = None
    default_text_backend: str | None = None
    style_template_id: str | None = None
    clear_style_image: bool | None = None
    episodes: list[EpisodePatch] | None = None
    model_settings: dict[str, dict[str, str | None]] | None = None
