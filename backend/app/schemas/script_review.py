"""HTTP schemas for script review."""

from pydantic import BaseModel, ConfigDict, Field


class ConfirmScriptReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overwrite_revision: str | None = Field(
        default=None, description="认可覆盖的正式脚本版本，取自 script_overwrite.revision；该集尚无正式脚本时不必给"
    )
