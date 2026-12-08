"""HTTP schemas for asset prompt preview."""

from pydantic import BaseModel


class AssetPromptPreviewRequest(BaseModel):
    description: str
