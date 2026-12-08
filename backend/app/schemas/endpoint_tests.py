"""HTTP schemas for endpoint tests."""

from __future__ import annotations

from typing import Any, Literal

from app.integrations.custom_provider.endpoint_test import EndpointTestParameters
from pydantic import BaseModel


class TestParametersInput(BaseModel):
    """调用参数，与 ``VideoGenerationRequest`` 同名。刻意没有 seed（产品界面无处设置）。"""

    model: str
    prompt: str = ""
    duration_seconds: int = 5
    aspect_ratio: str = "9:16"
    resolution: str | None = None
    generate_audio: bool = True

    def to_parameters(self) -> EndpointTestParameters:
        return EndpointTestParameters(
            model=self.model,
            prompt=self.prompt,
            duration_seconds=self.duration_seconds,
            aspect_ratio=self.aspect_ratio,
            resolution=self.resolution,
            generate_audio=self.generate_audio,
        )


class TestCredentialsInput(BaseModel):
    """凭证两版：``provider_id`` 读库，或内联 ``base_url`` + ``api_key``。"""

    provider_id: str | None = None
    base_url: str | None = None
    api_key: str | None = None


class ModelRefInput(BaseModel):
    """模型行引用：``provider_id`` 取规范形（内置如 ``kling``，自定义如 ``custom-3``）。"""

    provider_id: str
    model_id: str


class PreviewRequestInput(BaseModel):
    definition: Any
    parameters: TestParametersInput
    credentials: TestCredentialsInput | None = None


class CheckResponseInput(BaseModel):
    definition: Any
    stage: Literal["submit", "poll", "result"]
    #: 供应商响应体原样。字符串按 JSON 试解析，解析不了就按原始字符串验证。
    response_body: Any = None


class TrialRunInput(BaseModel):
    definition: Any = None
    model_ref: ModelRefInput | None = None
    parameters: TestParametersInput
    credentials: TestCredentialsInput | None = None


class PreviewedRequestResponse(BaseModel):
    method: str
    url: str
    headers: dict[str, str]
    body: Any = None


class PreviewResponse(BaseModel):
    """渲染后的各节请求，外加「这份请求是怎么算出来的」。

    ``conversions`` 的形状由定义的 ``kind`` 决定：声明式端点的请求全部来自模板直填、没有可说明
    的换算，为 null；ComfyUI 端点给出尺寸 / 帧数 / 种子的换算与这次改图删掉的节点。
    """

    submit: PreviewedRequestResponse
    poll: PreviewedRequestResponse
    result: PreviewedRequestResponse | None = None
    conversions: dict[str, Any] | None = None


class TrialRunResponse(BaseModel):
    id: str
    status: str
    provider: str
    model: str
    #: 这一笔产的是视频还是图像；读侧据此决定产物按播放器还是按图展示。
    media_type: str = "video"
    created_at: float
    finished_at: float | None = None
    api_call_id: int | None = None
    provider_job_id: str | None = None
    stages: dict[str, str] = {}
    request: dict[str, Any] | None = None
    submit_response: Any = None
    poll_responses: list[Any] = []
    result_response: Any = None
    extractions: dict[str, Any] = {}
    video_url: str | None = None
    duration_seconds: int | None = None
    error: str | None = None
    #: ``error`` 背后那个稳定失败码。读侧据它分流：失败码有对照表与排查方向可给，裸异常文本没有。
    error_code: str | None = None
    #: 这条失败码该让用户去做什么（``GenerationAction``），与生成失败在项目页给出的是同一份判定。
    error_action: str | None = None
    has_artifact: bool = False
