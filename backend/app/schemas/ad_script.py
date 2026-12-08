"""HTTP schemas for ad script."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN


class AdScriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)] | None = Field(
        default=None, description="附加指令原文；只随本次生成，不保存"
    )
    regenerate: bool = Field(default=False, description="整份重做，替换已有的正式脚本")
    overwrite_revision: str | None = Field(
        default=None, description="认可覆盖的正式脚本版本，取自 script_overwrite.revision"
    )
