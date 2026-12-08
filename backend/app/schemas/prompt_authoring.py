"""HTTP schemas for prompt authoring."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN

_Instructions = Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)]


class PromptAuthoringInstructions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: _Instructions | None = Field(default=None, description="附加指令原文；空白视同清除")


class AuthorPromptsRequest(PromptAuthoringInstructions):
    entry_ids: list[Annotated[str, Field(min_length=1)]] | None = Field(
        default=None, min_length=1, description="编写范围（分镜 / 单元 id）；省略时为全部待编写条目，给出时至少一条"
    )
    rewrite: bool = Field(default=False, description="显式重写范围内条目的全部视觉层；省略时补缺")
    overwrite_revision: str | None = Field(
        default=None, description="认可覆盖的正式脚本版本，取自 prompt_overwrite.revision"
    )
