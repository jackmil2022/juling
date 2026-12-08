"""HTTP schemas for episode drafts."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN


class SaveDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: dict[str, Any] = Field(description="修改后的完整草稿正文")
    base_revision: str = Field(description="读取草稿时拿到的 revision")


class RepairDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_revision: str = Field(description="读取草稿时拿到的 revision")
    instructions: Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)] | None = Field(
        default=None, description="随修复传入的附加指令，不保存；空白视同未传"
    )
