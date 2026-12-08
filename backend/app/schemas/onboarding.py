"""HTTP schemas for onboarding."""

from __future__ import annotations

from pydantic import BaseModel


class OnboardingStatusResponse(BaseModel):
    seen: bool
