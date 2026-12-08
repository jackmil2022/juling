"""HTTP schemas for reference videos."""

from __future__ import annotations

from app.services.script.reference_video.request_projection import ReferenceRequestOptions
from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class ScriptPreviewRequest(BaseModel):
    prompt: str = ""


class AddUnitRequest(BaseModel):
    # extra="forbid"：正文是单元的唯一真相，参考图执行期才派生。旧客户端仍带着
    # ``references`` 调用时要拿到 422 而不是被静默丢弃——被丢弃的话它会以为自己
    # 指定的参考图生效了。
    model_config = ConfigDict(extra="forbid")

    prompt: str
    duration_seconds: int | None = Field(default=None, ge=1)
    note: str | None = None
    #: 新单元插在这个单元之后；缺省时追加到末尾。
    after_unit_id: str | None = Field(default=None, min_length=1)


class GenerateUnitRequest(BaseModel):
    # 旁白交付方式是项目配置，不影响视频请求；已删除的按请求交付字段按未知字段拒收。
    model_config = ConfigDict(extra="forbid")

    confirmed_request_duration_seconds: int | None = Field(default=None, gt=0)

    def projection_options(self) -> ReferenceRequestOptions:
        return ReferenceRequestOptions(confirmed_request_duration_seconds=self.confirmed_request_duration_seconds)


class GenerateUnitsBatchRequest(BaseModel):
    """批量视频生成请求。

    ``unit_ids`` 省略时只补齐缺失项；指定 id 则重新生成对应单元。
    ``confirmed_request_durations`` 为用户在聚合确认中接受的时长档位。
    """

    model_config = ConfigDict(extra="forbid")

    unit_ids: list[str] | None = None
    confirmed_request_durations: dict[str, PositiveInt] = Field(default_factory=dict)


class PatchUnitRequest(BaseModel):
    # extra="forbid" 同 ``AddUnitRequest``。
    model_config = ConfigDict(extra="forbid")

    prompt: str | None = None
    duration_seconds: int | None = Field(default=None, ge=1)
    note: str | None = None


class MoveUnitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: 移到这个单元之后；为 null 时移到最前。
    after_unit_id: str | None = Field(min_length=1)


class UnitPromptPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str
