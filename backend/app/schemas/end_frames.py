"""HTTP schemas for end frames."""

from __future__ import annotations

from pydantic import BaseModel


class SelectEndFrameRequest(BaseModel):
    script_file: str
    source_path: str
