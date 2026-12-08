"""HTTP schemas for generate."""

from pydantic import BaseModel, ConfigDict, Field


class GenerateStoryboardRequest(BaseModel):
    prompt: str | dict
    script_file: str
    shot_range: str | None = None


class GenerateVideoRequest(BaseModel):
    # 旁白交付方式是项目配置，不影响视频请求；已删除的按请求交付字段按未知字段拒收。
    model_config = ConfigDict(extra="forbid")

    prompt: str | dict
    script_file: str
    duration_seconds: int | None = Field(default=None, gt=0)
    seed: int | None = None


class GenerateTtsRequest(BaseModel):
    script_file: str


class GenerateVoiceSampleRequest(BaseModel):
    text: str
    voice: str = ""
    voice_design: bool = False


class ConfirmVoiceSampleRequest(BaseModel):
    task_id: str


class EditImageRequest(BaseModel):
    resource_type: str
    resource_id: str
    instruction: str
    script_file: str | None = None
