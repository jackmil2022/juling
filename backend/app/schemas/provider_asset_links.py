"""HTTP schemas for provider asset links."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.project.provider_asset_links import ContentVersionInfo, LinkResponse


class UploadRequest(BaseModel):
    resource_type: str = Field(min_length=1, max_length=64)
    resource_id: str = Field(min_length=1, max_length=512)
    account_id: int


class ImportRequest(UploadRequest):
    asset_id: str = Field(min_length=1, max_length=256)


class ImportResponse(BaseModel):
    content_version: ContentVersionInfo
    link: LinkResponse
