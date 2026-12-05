"""从内置 Agent 技能加载生产提示词。"""

from lib.agent.agent_profile import builtin_agent_profile_dir

from .engine import PromptTemplates

BUILTIN_SKILLS = builtin_agent_profile_dir() / ".claude" / "skills"
builtin_templates = PromptTemplates(BUILTIN_SKILLS)
