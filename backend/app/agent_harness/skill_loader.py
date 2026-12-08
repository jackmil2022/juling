"""Discover Skills exposed to the Agent composer."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.agent_harness.agent_profile import agent_profile_dir, agent_skills_dir
from app.agent_harness.profile_frontmatter import FrontmatterError, parse_profile_metadata
from app.agent_harness.profile_manifest import VALID_CONTENT_MODES

logger = logging.getLogger(__name__)


# Lucide icon hint for each user-invocable skill. The display name is
# **not** stored here — the frontend resolves it from i18n
# ``dashboard:skill_name_<id>`` (single source of truth for skill labels
# lives in ``frontend/src/i18n/{zh,en,vi}/dashboard.ts``).
_SKILL_ICONS: dict[str, str] = {
    "video-production": "clapperboard",
    "video-workflow": "clapperboard",
    "generate-video": "film",
    "generate-assets": "images",
}

def list_available_skills() -> list[dict[str, str]]:
    """List available skills."""
    source_roots = {
        "agent": agent_skills_dir(agent_profile_dir()),
    }

    skills: list[dict[str, str]] = []
    seen_keys: set[str] = set()

    for scope, root in source_roots.items():
        if not root.exists() or not root.is_dir():
            continue
        try:
            directories = sorted(root.iterdir())
        except OSError:
            continue

        for skill_dir in directories:
            if not skill_dir.is_dir():
                continue
            skill_file = _resolve_skill_entry_file(skill_dir)
            if skill_file is None:
                continue

            try:
                metadata = _load_skill_metadata(skill_file, skill_dir.name)
            except OSError:
                continue

            if metadata is None:
                continue

            if not metadata["user_invocable"]:
                continue

            key = f"{scope}:{metadata['name']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            skill_entry: dict[str, Any] = {
                "name": metadata["name"],
                "description": metadata["description"],
                "scope": scope,
                "path": str(skill_file),
            }
            icon = _SKILL_ICONS.get(metadata["name"])
            if icon:
                skill_entry["icon"] = icon
            skills.append(skill_entry)

    return skills

def _resolve_skill_entry_file(skill_dir: Path) -> Path | None:
    # profile 端的 content_mode 变体（SKILL.narration.md / SKILL.drama.md）只在 sync
    # 进项目目录时才会被物化为 SKILL.md；列表接口直接扫 profile 时必须自己识别变体，
    # 否则只提供变体的技能永远拿不到。
    #
    # 用 is_file 严格筛文件、按 sorted(VALID_CONTENT_MODES) 显式枚举有效模式、
    # 校验 common/variant 互斥、变体完整，且所有变体的 name/user-invocable 一致。
    # 非法形态 warning 后返回 None，避免列表随机暴露某个 mode 的破损配置。
    variants = [skill_dir / f"SKILL.{mode}.md" for mode in sorted(VALID_CONTENT_MODES)]
    existing = [v for v in variants if v.is_file()]
    common = skill_dir / "SKILL.md"
    if common.is_file():
        if existing:
            logger.warning("skill %s 同时存在 common 与 content_mode 变体，跳过", skill_dir.name)
            return None
        return common
    if not existing:
        return None
    if len(existing) != len(variants):
        missing = [path.name for path in variants if path not in existing]
        logger.warning("skill %s 的 content_mode 变体不完整，缺少 %s，跳过", skill_dir.name, missing)
        return None
    try:
        metadata = [_load_skill_metadata(v, skill_dir.name) for v in existing]
    except OSError:
        return None
    if any(item is None for item in metadata):
        return None
    identities = {(item["name"], item["user_invocable"]) for item in metadata if item is not None}
    if len(identities) > 1:
        logger.warning(
            "skill %s 各 content_mode 变体的 name 或 user-invocable 不一致，跳过；"
            "请保证所有 SKILL.<mode>.md frontmatter 身份一致",
            skill_dir.name,
        )
        return None
    return existing[0]

def _load_skill_metadata(skill_file: Path, fallback_name: str) -> dict[str, Any] | None:
    """Load skill metadata from SKILL.md frontmatter.

    Parsed fields: name, description, user-invocable.
    """
    try:
        content = skill_file.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        logger.warning("invalid skill encoding in %s: %s; skipping", skill_file, exc)
        return None
    if content.lstrip().startswith("---"):
        try:
            metadata = parse_profile_metadata(skill_file)
        except FrontmatterError as exc:
            logger.warning("invalid skill frontmatter in %s: %s; skipping", skill_file, exc)
            return None
        return {
            "name": metadata.name,
            "description": metadata.description,
            "user_invocable": metadata.user_invocable,
        }

    # Keep legacy body-only Skills readable; shipped profile files are required
    # to have YAML frontmatter by the static profile lint.
    name = fallback_name
    description = ""
    user_invocable = True
    for line in content.splitlines():
        text = line.strip()
        if text and not text.startswith("#"):
            description = text
            break

    return {
        "name": name,
        "description": description,
        "user_invocable": user_invocable,
    }
