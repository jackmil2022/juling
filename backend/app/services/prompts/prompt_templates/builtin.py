"""从内置 Agent 技能加载生产提示词。"""

from app.agent_harness.agent_profile import agent_skills_dir, builtin_agent_profile_dir

from .engine import PromptTemplates

BUILTIN_SKILLS = agent_skills_dir(builtin_agent_profile_dir())
builtin_templates = PromptTemplates(BUILTIN_SKILLS)
