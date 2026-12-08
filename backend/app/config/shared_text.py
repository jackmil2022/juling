"""Exact supplier/model selection shared by text generation and Agent chat."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.repository import SystemSettingRepository
from app.config.url_utils import ensure_openai_base_url
from app.integrations.custom_provider import make_provider_id, parse_provider_id
from app.models.custom_provider import CustomProvider, CustomProviderModel

SETTING = "shared_text_backend"
REQUEST_SUFFIXES = {"openai-chat": "/chat/completions", "openai-responses": "/responses"}


class SharedTextUnavailable(ValueError):
    """The shared selection is unusable. Callers must never try a different model."""

    def __init__(self) -> None:
        super().__init__("Shared text model unavailable. Check Settings > Default models.")


def standard_base_url(value: str) -> str | None:
    try:
        url = urlsplit(value.strip())
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or url.path.rstrip("/").endswith(tuple(REQUEST_SUFFIXES.values()))
            or any(ch.isspace() for ch in value.strip())
        ):
            return None
        if url.port == 0:
            return None
    except ValueError:
        return None
    return ensure_openai_base_url(value)


def supports_shared_text(base_url: str, api_key: str, endpoint: str, overrides: object) -> bool:
    return bool(endpoint in REQUEST_SUFFIXES and not overrides and api_key.strip() and standard_base_url(base_url))


@dataclass(frozen=True)
class SharedTextBackend:
    provider_id: str
    model: str
    base_url: str = field(repr=False)
    api_key: str = field(repr=False)
    endpoint: str
    multiplier: float = 1.0
    entry_binding: str | None = None

    @property
    def ref(self) -> str:
        return f"{self.provider_id}/{self.model}"

    @property
    def request_url(self) -> str:
        return self.base_url + REQUEST_SUFFIXES[self.endpoint]

    @property
    def fingerprint(self) -> str:
        value = (self.ref, self.request_url, self.api_key, self.multiplier, self.entry_binding)
        return sha256(repr(value).encode()).hexdigest()


async def get_shared_text_ref(session: AsyncSession) -> str:
    return await SystemSettingRepository(session).get(SETTING) or ""


async def resolve_shared_text(session: AsyncSession, ref: str) -> SharedTextBackend:
    from app.integrations.custom_provider.default_models import model_lifecycle

    provider_id, _, model_id = ref.partition("/")
    try:
        db_id = parse_provider_id(provider_id)
    except ValueError:
        raise SharedTextUnavailable() from None
    if db_id <= 0 or db_id > 2**63 - 1 or make_provider_id(db_id) != provider_id or not model_id:
        raise SharedTextUnavailable()
    query = (
        select(CustomProvider, CustomProviderModel)
        .join(CustomProviderModel, CustomProviderModel.provider_id == CustomProvider.id)
        .where(CustomProvider.id == db_id, CustomProviderModel.model_id == model_id)
    )
    row = (await session.execute(query)).one_or_none()
    if row is None:
        raise SharedTextUnavailable()
    provider, model = row
    base_url = standard_base_url(provider.base_url)
    if (
        not base_url
        or not provider.api_key.strip()
        or model.endpoint not in REQUEST_SUFFIXES
        or model.path_overrides
        or not model.is_enabled
        or model_lifecycle(model, "text").discontinued
    ):
        raise SharedTextUnavailable()
    return SharedTextBackend(
        provider_id, model_id, base_url, provider.api_key, model.endpoint, model.multiplier, model.entry_binding
    )
