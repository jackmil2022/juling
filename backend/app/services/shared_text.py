"""Validate both execution paths before saving the shared model reference."""

from __future__ import annotations

import asyncio
import ssl
from contextlib import aclosing
from dataclasses import replace
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent_harness.credential_tiers import tier_models
from app.integrations.backends.text_backends.base import TextGenerationRequest
from app.integrations.backends.text_backends.factory import create_shared_text_backend
from app.config.repository import SystemSettingRepository
from app.config.shared_text import (
    REQUEST_SUFFIXES,
    SETTING,
    SharedTextBackend,
    SharedTextUnavailable,
    get_shared_text_ref,
    resolve_shared_text,
    standard_base_url,
)
from app.models.custom_provider import CustomProviderModel
from app.db.repositories.agent_credential_repo import AgentCredentialRepository
from app.db.repositories.custom_provider_repo import CustomProviderRepository
from app.services.episode.episode_planner import DramaPlanDraft
from app.utils.api_errors import ConflictError, UnprocessableError
from app.agent_harness.providers.openai_bridge import complete


async def agent_candidate(session: AsyncSession) -> tuple[str, SharedTextBackend] | None:
    active = await AgentCredentialRepository(session).get_active()
    if active is None or active.protocol != "openai" or not active.api_key.strip():
        return None
    model = tier_models(active, await SystemSettingRepository(session).get_all())["model"]
    if not model or len(model) > 128:
        return None
    base_url = active.base_url.strip().rstrip("/")
    endpoint = next((key for key, suffix in REQUEST_SUFFIXES.items() if base_url.endswith(suffix)), "openai-chat")
    base = standard_base_url(base_url.removesuffix(REQUEST_SUFFIXES[endpoint]))
    if not base:
        return None
    return active.display_name, SharedTextBackend("", model, base, active.api_key, endpoint)


async def _probe_chat(selection: SharedTextBackend) -> None:
    stream = await complete(
        selection.request_url,
        selection.api_key,
        {"model": selection.model, "messages": [{"role": "user", "content": "Reply with OK."}],
         "max_tokens": 512, "stream": True},
    )
    seen_text = False
    finished = False
    async with aclosing(stream) as events:
        async for chunk in events:
            if isinstance(chunk, bytes):
                chunk = chunk.decode()
            if "text_delta" in chunk:
                seen_text = True
            if "message_stop" in chunk:
                finished = True
    if not (seen_text and finished):
        raise ValueError("Incomplete Agent stream")


async def _probe_planning(selection: SharedTextBackend) -> None:
    async with aclosing(create_shared_text_backend(selection)) as backend:
        result = await backend.generate(
            TextGenerationRequest(
                prompt='Plan one episode for this story: "Lee arrived home and found an open door." '
                'Use the exact end_anchor "found an open door." and include one story beat.',
                response_schema=DramaPlanDraft,
                max_output_tokens=1024,
            )
        )
    sample = DramaPlanDraft.model_validate_json(result.text)
    if len(sample.episodes) != 1 or sample.episodes[0].end_anchor != "found an open door.":
        raise ValueError("Invalid episode sample")


async def _probe(selection: SharedTextBackend, stage: Literal["chat", "planning"]) -> None:
    try:
        async with asyncio.timeout(20):
            if stage == "chat":
                await _probe_chat(selection)
            else:
                await _probe_planning(selection)
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        reason = f"HTTP {status}" if isinstance(status, int) and 400 <= status <= 599 else type(exc).__name__
        cause: BaseException | None = exc
        seen: set[int] = set()
        while cause is not None and id(cause) not in seen:
            seen.add(id(cause))
            if isinstance(cause, ssl.SSLCertVerificationError):
                reason = "TLS certificate verification"
                break
            cause = cause.__cause__ or cause.__context__
        raise UnprocessableError(f"shared_text_{stage}_probe_failed", reason=reason) from None


async def _reuse_import(session: AsyncSession, selection: SharedTextBackend) -> SharedTextBackend:
    repo = CustomProviderRepository(session)
    for provider in await repo.list_providers():
        if (
            provider.discovery_format != "openai"
            or standard_base_url(provider.base_url) != selection.base_url
            or provider.api_key != selection.api_key
        ):
            continue
        candidate = replace(selection, provider_id=provider.provider_id)
        if await repo.get_model_by_ids(provider.id, selection.model) is None:
            return candidate
        stored = await resolve_shared_text(session, candidate.ref)
        if stored.endpoint != selection.endpoint:
            raise SharedTextUnavailable()
        return stored
    return selection


async def set_shared_text(session: AsyncSession, ref: str, *, import_agent: bool) -> bool:
    """Return whether a supplier/model was added. The caller commits the settings patch."""
    settings = SystemSettingRepository(session)
    previous = await get_shared_text_ref(session)
    if not ref and not import_agent:
        if previous:
            await settings.set(SETTING, "")
        return False

    async def load() -> tuple[str, SharedTextBackend]:
        try:
            if not import_agent:
                return "", await resolve_shared_text(session, ref)
            candidate = await agent_candidate(session)
            if candidate is None:
                raise UnprocessableError("shared_text_no_agent_candidate")
            name, selection = candidate
            return name, await _reuse_import(session, selection)
        except SharedTextUnavailable:
            raise UnprocessableError("shared_text_unavailable") from None

    name, selection = await load()
    if not import_agent and selection.ref == previous:
        return False
    # Release the DB snapshot while calls run. Recheck the selected credentials and reference before persisting.
    await session.rollback()
    outcomes = await asyncio.gather(_probe(selection, "chat"), _probe(selection, "planning"), return_exceptions=True)
    for outcome in outcomes:
        if isinstance(outcome, BaseException):
            raise outcome
    if await get_shared_text_ref(session) != previous or await load() != (name, selection):
        raise ConflictError("shared_text_changed")

    repo = CustomProviderRepository(session)
    model_fields = {"model_id": selection.model, "display_name": selection.model, "endpoint": selection.endpoint}
    created = False
    if not selection.provider_id:
        provider = await repo.create_provider(name, "openai", selection.base_url, selection.api_key, [model_fields])
        selection = replace(selection, provider_id=provider.provider_id)
        created = True
    elif import_agent:
        provider_id = int(selection.provider_id.removeprefix("custom-"))
        if await repo.get_model_by_ids(provider_id, selection.model) is None:
            session.add(CustomProviderModel(provider_id=provider_id, **model_fields))
            await session.flush()
            created = True
    await settings.set(SETTING, selection.ref)
    return created
