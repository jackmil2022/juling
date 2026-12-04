"""Resolve the Agent profile directory.

Default: ``<PROJECT_ROOT>/agent/profile``. Set ``JULING_PROFILE_DIR``
when the runtime profile lives outside the source tree (e.g. read-only
installations that ship the profile at a fixed path).
"""

from __future__ import annotations

import os
from pathlib import Path

from lib.infra.env_init import PROJECT_ROOT

SKILL_AGENT_PATHS = {
    name: f".claude/skills/{skill}/agents/{name}.md"
    for skill, names in (
        ("h3-prompt-writing", (
            "create-episode-script", "normalize-drama-script", "split-narration-segments", "split-reference-video-units",
        )),
        ("generate-assets", ("generate-assets", "review-images")),
        ("video-production", ("review-footage",)),
    )
    for name in names
}


def agent_profile_dir() -> Path:
    override = os.getenv("JULING_PROFILE_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return PROJECT_ROOT / "agent" / "profile"
