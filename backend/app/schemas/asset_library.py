"""HTTP schemas for asset library."""

from __future__ import annotations

from typing import Annotated

from app.services.asset_library.bindings import BindingStatus, CredentialType
from app.services.asset_library.sites import DEFAULT_PROJECT_NAME, AssetLibrarySite
from pydantic import AfterValidator, BaseModel, Field


def _strip(value: str | None) -> str | None:
    return value.strip() if isinstance(value, str) else value


_Name = Annotated[str, AfterValidator(_strip), Field(min_length=1, max_length=128)]


_Secret = Annotated[str, AfterValidator(_strip), Field(max_length=2048)]


class SiteInfo(BaseModel):
    id: str
    regions: list[str]


class AccountResponse(BaseModel):
    id: int
    site: str
    name: str
    region: str
    project_name: str
    access_key_id_masked: str
    secret_access_key_masked: str
    created_at: str


class AccountListResponse(BaseModel):
    sites: list[SiteInfo]
    default_project_name: str
    accounts: list[AccountResponse]


class CreateAccountRequest(BaseModel):
    site: AssetLibrarySite
    name: _Name
    region: str | None = None
    project_name: _Name = DEFAULT_PROJECT_NAME
    access_key_id: _Secret
    secret_access_key: _Secret


class UpdateAccountRequest(BaseModel):
    """省略的字段保持不变；两个密钥字段留空表示保留已保存的值。"""

    name: _Name | None = None
    site: AssetLibrarySite | None = None
    region: str | None = None
    project_name: _Name | None = None
    access_key_id: _Secret | None = None
    secret_access_key: _Secret | None = None


class BindingInfo(BaseModel):
    account_id: int
    status: BindingStatus


class BindableCredentialResponse(BaseModel):
    credential_type: CredentialType
    credential_id: int
    provider: str
    name: str
    api_key_masked: str | None
    endpoint: str
    binding: BindingInfo | None


class BindingListResponse(BaseModel):
    credentials: list[BindableCredentialResponse]


class ConfirmBindingRequest(BaseModel):
    account_id: int
