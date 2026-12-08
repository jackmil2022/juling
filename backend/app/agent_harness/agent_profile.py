"""Resolve the Agent profile directory.

The source checkout keeps settings under ``backend/app/agent_harness/profile``
and Skills under ``skills``. Installed and custom profiles keep Skills under
``.claude/skills``.
Set ``JULING_PROFILE_DIR`` to select a custom profile.
"""

from __future__ import annotations

import os
from pathlib import Path

from app.config.env_init import PROJECT_ROOT

_PROFILE_SUBPATH = Path("app/agent_harness/profile")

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


def builtin_agent_profile_dir(project_root: Path = PROJECT_ROOT) -> Path:
    source = project_root / "backend" / _PROFILE_SUBPATH
    packaged = Path(__file__).resolve().parent / "profile"
    return packaged if not source.is_dir() and packaged.is_dir() else source


def agent_profile_dir(project_root: Path = PROJECT_ROOT) -> Path:
    override = os.getenv("JULING_PROFILE_DIR", "").strip()
    if override:
        profile = Path(override).expanduser().resolve()
        # Keep existing .env files that named the former built-in directory working.
        if profile != project_root / "agent" / "profile" or profile.is_dir():
            return profile
    return builtin_agent_profile_dir(project_root)


def agent_skills_dir(profile_dir: Path) -> Path:
    if profile_dir == PROJECT_ROOT / "backend" / _PROFILE_SUBPATH:
        return PROJECT_ROOT / "skills"
    return profile_dir / ".claude" / "skills"
