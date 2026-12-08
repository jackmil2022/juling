"""已声明的 Agent 工具，以及由声明派生的工具名集合与迁移阻断集合。"""

from __future__ import annotations

from app.tools.asset_library import ASSET_LIBRARY_TOOLS
from app.tools.content_read import CONTENT_READ_TOOLS
from app.tools.declaration import AgentToolDeclaration, Blocked, ToolDeclaration
from app.tools.edit_timelines import EDIT_TIMELINE_TOOLS
from app.tools.episode_planning import EPISODE_PLANNING_TOOLS
from app.tools.final_cuts import FINAL_CUT_TOOLS
from app.tools.generation_batches import GENERATION_BATCH_TOOLS
from app.tools.grid_storyboards import GRID_STORYBOARD_TOOLS
from app.tools.image_review import IMAGE_REVIEW_TOOLS
from app.tools.jianying_drafts import JIANYING_DRAFT_TOOLS
from app.tools.media_generation import MEDIA_GENERATION_TOOLS
from app.tools.media_probe import PROBE_PROJECT_MEDIA
from app.tools.orientation import ORIENTATION_TOOLS
from app.tools.project_entry import PROJECT_ENTRY_TOOLS
from app.tools.project_trash import PROJECT_TRASH_TOOLS
from app.tools.repair_channel import REPAIR_CHANNEL_TOOLS
from app.tools.script_authoring import SCRIPT_AUTHORING_TOOLS
from app.tools.script_editing import SCRIPT_EDITING_TOOLS
from app.tools.video_review import VIDEO_REVIEW_TOOLS
from app.tools.video_versions import VIDEO_VERSION_TOOLS
from app.tools.workflow_completion import WORKFLOW_COMPLETION_TOOLS

AGENT_TOOLSET: tuple[AgentToolDeclaration, ...] = (
    *PROJECT_ENTRY_TOOLS,
    *ORIENTATION_TOOLS,
    *GENERATION_BATCH_TOOLS,
    *CONTENT_READ_TOOLS,
    *MEDIA_GENERATION_TOOLS,
    *GRID_STORYBOARD_TOOLS,
    *IMAGE_REVIEW_TOOLS,
    *ASSET_LIBRARY_TOOLS,
    *VIDEO_VERSION_TOOLS,
    *VIDEO_REVIEW_TOOLS,
    PROBE_PROJECT_MEDIA,
    *EDIT_TIMELINE_TOOLS,
    *FINAL_CUT_TOOLS,
    *JIANYING_DRAFT_TOOLS,
    *SCRIPT_AUTHORING_TOOLS,
    *REPAIR_CHANNEL_TOOLS,
    *SCRIPT_EDITING_TOOLS,
    *EPISODE_PLANNING_TOOLS,
    *WORKFLOW_COMPLETION_TOOLS,
    *PROJECT_TRASH_TOOLS,
)

# 工具 id 是短名（SDK 注册时另加 ``mcp__juling__`` 前缀）。前端显示名在 ``frontend/src/i18n/{zh,en,vi}/dashboard.ts``
# 的 ``tool_name_<id>`` 键下，工序行的摘要格式登记在 ``frontend/src/components/copilot/chat/juling-tool-summaries.ts``；
# ``tests/unit/test_frontend_mcp_tool_i18n.py`` 校验每个 id 在全部语言都有翻译，并且都登记了摘要格式。
JULING_MCP_TOOL_IDS: tuple[str, ...] = tuple(declaration.name for declaration in AGENT_TOOLSET)

# 项目迁移裁决为失败时在共享声明入口拒绝的工具，按各声明的迁移阻断策略派生。
MIGRATION_BLOCKED_TOOL_IDS: frozenset[str] = frozenset(
    declaration.name
    for declaration in AGENT_TOOLSET
    if isinstance(declaration, ToolDeclaration) and isinstance(declaration.migration, Blocked)
)

if len(set(JULING_MCP_TOOL_IDS)) != len(JULING_MCP_TOOL_IDS):
    raise RuntimeError("Agent 工具集中存在重名声明")

__all__ = ["AGENT_TOOLSET", "JULING_MCP_TOOL_IDS", "MIGRATION_BLOCKED_TOOL_IDS"]
