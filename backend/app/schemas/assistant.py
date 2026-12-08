"""HTTP schemas for assistant."""

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

MAX_IMAGE_SOURCE_BYTES = 5 * 1024 * 1024


# 前端把附图缩放重编码到这个预算之内；服务端合计上限按它折算，单张上限仍留 5 MB 作为
# 绕过前端时的兜底。合计按 5 × 1.5 MB 计，base64 约 10 MB，稳在 Messages API 的
# 32 MB 单请求上限（Bedrock 20 MB / Vertex 30 MB）之内。
MAX_RESIZED_IMAGE_SOURCE_BYTES = 3 * 1024 * 1024 // 2


# Base64 needs four characters for every three source bytes, rounded up to a full quartet.
MAX_IMAGE_BASE64_CHARS = 4 * ((MAX_IMAGE_SOURCE_BYTES + 2) // 3)


MAX_RESIZED_IMAGE_BASE64_CHARS = 4 * ((MAX_RESIZED_IMAGE_SOURCE_BYTES + 2) // 3)


MAX_IMAGES_PER_REQUEST = 5


MAX_IMAGES_TOTAL_BASE64_CHARS = MAX_IMAGES_PER_REQUEST * MAX_RESIZED_IMAGE_BASE64_CHARS


class ImageAttachment(BaseModel):
    data: str = Field(max_length=MAX_IMAGE_BASE64_CHARS)
    media_type: str

    @field_validator("data", mode="before")
    @classmethod
    def validate_data_size(cls, value: object) -> object:
        if isinstance(value, str) and len(value) > MAX_IMAGE_BASE64_CHARS:
            raise PydanticCustomError(
                "assistant_image_too_large", "assistant image exceeds the base64 character budget"
            )
        return value


class ImageRequest(BaseModel):
    images: list[ImageAttachment] = Field(default_factory=list, max_length=MAX_IMAGES_PER_REQUEST)

    @model_validator(mode="before")
    @classmethod
    def validate_total_image_size(cls, value: object) -> object:
        images = value.get("images", []) if isinstance(value, dict) else []
        total_chars = sum(
            len(image.get("data", ""))
            for image in images
            if isinstance(image, dict) and isinstance(image.get("data", ""), str)
        )
        if total_chars > MAX_IMAGES_TOTAL_BASE64_CHARS:
            raise PydanticCustomError(
                "assistant_images_total_too_large",
                "assistant images exceed the total base64 character budget",
            )
        return value


class SendRequest(ImageRequest):
    content: str = ""
    session_id: str | None = None
    # 请求侧幂等键：同键重试返回既有权威条目，不产生重复。
    client_key: str | None = Field(default=None, max_length=128)


class RewriteRequest(ImageRequest):
    # 锚点：被改写的那条用户消息在事件日志里的条目 uuid。
    anchor_entry_uuid: str = Field(min_length=1, max_length=256)
    content: str = ""
    client_key: str | None = Field(default=None, max_length=128)


class AnswerQuestionRequest(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)
