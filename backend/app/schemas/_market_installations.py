"""HTTP schemas for market installations."""

from typing import Literal

from pydantic import BaseModel


class EntryInstallationResponse(BaseModel):
    endpoint_id: int
    endpoint_key: str
    endpoint_display_name: str
    installed_version: str
    #: 条目就在眼前，市场轴只会是 current / update_available。
    state: Literal["current", "update_available"]
    modified: bool


class EndpointInstallationResponse(BaseModel):
    source_key: str
    source_id: int | None
    source_display_name: str | None
    #: 来源已删除时为空。
    source_enabled: bool | None
    slug: str
    installed_version: str
    installed_at: str
    state: Literal["current", "update_available", "unavailable"]
    modified: bool
