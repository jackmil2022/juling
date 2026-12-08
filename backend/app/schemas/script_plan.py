"""HTTP schemas for script plan."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.services.project.text_generation import MAX_INSTRUCTIONS_LEN

_Instructions = Annotated[str, Field(max_length=MAX_INSTRUCTIONS_LEN)]


class ScriptPlanInstructions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: _Instructions | None = Field(default=None, description="附加指令原文；空白视同清除")
