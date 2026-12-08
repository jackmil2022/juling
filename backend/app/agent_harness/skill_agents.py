"""从项目技能目录读取子智能体定义，转换为 Claude SDK 注册参数。"""

import logging
from dataclasses import fields
from pathlib import Path
from typing import Any

from claude_agent_sdk import AgentDefinition

from app.agent_harness.agent_profile import SKILL_AGENT_PATHS
from app.agent_harness.profile_frontmatter import FrontmatterError, read_profile_document
from app.utils.path_safety import safe_join
from app.agent_harness.agent_access_policy import AgentAccessPolicy

logger = logging.getLogger(__name__)
_SDK_FIELDS = {field.name for field in fields(AgentDefinition)} - {"description", "prompt"}


def _list_field(value: Any, key: str) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return [entry.strip() for entry in value.split(",") if entry.strip()]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise FrontmatterError(f"{key} 须为字符串或字符串列表")


def load_skill_agents(project_dir: Path) -> dict[str, AgentDefinition]:
    agents: dict[str, AgentDefinition] = {}
    for name, rel in SKILL_AGENT_PATHS.items():
        try:
            path = safe_join(project_dir, rel, require_file=True)
            header, prompt = read_profile_document(path)
            description = header.get("description")
            if header.get("name") != name or not isinstance(description, str) or not description.strip():
                raise FrontmatterError(f"需要名称 {name!r} 和非空的 description")
            if not prompt.strip():
                raise FrontmatterError("角色正文为空")

            ignored = header.keys() - _SDK_FIELDS - {"name", "description"}
            if ignored:
                logger.warning("子智能体 %s 的部分字段不受当前 SDK 支持：%s", rel, sorted(map(str, ignored)))
            kwargs = {key: header[key] for key in _SDK_FIELDS & header.keys()}
            for key in ("tools", "disallowedTools", "skills"):
                if key in kwargs:
                    kwargs[key] = _list_field(kwargs[key], key)
            if "generate-script" in (skills := kwargs.get("skills") or []):
                skill_root = project_dir / ".claude" / "skills"
                if not (skill_root / "generate-script/SKILL.md").is_file() and (
                    skill_root / "h3-prompt-writing/SKILL.md"
                ).is_file():
                    kwargs["skills"] = list(
                        dict.fromkeys("h3-prompt-writing" if skill == "generate-script" else skill for skill in skills)
                    )
            allowed = AgentAccessPolicy.READ_ONLY_SUBAGENT_TOOLS.get(name)
            if allowed is not None:
                tools = kwargs.get("tools")
                kwargs["tools"] = sorted(allowed) if tools is None else [tool for tool in tools if tool in allowed]

            agents[name] = AgentDefinition(description=description.strip(), prompt=prompt.strip(), **kwargs)
        except FileNotFoundError:
            # 项目主动删除过的定义不会注册，也不会回退到内置定义。
            continue
        except (OSError, ValueError) as exc:
            logger.warning("跳过无法加载的项目子智能体 %s：%s", rel, exc)
    return agents
