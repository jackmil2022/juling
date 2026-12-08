"""剧灵 Agent 会话的 in-process MCP server。

工具 handler 跑在服务端主进程（不在 Agent sandbox 内），因此能读 剧灵 数据库、调用供应商 HTTP，
而不必在 ``filesystem.denyRead`` / 网络白名单上开口子。每个会话以自己的项目建一个 server；工具全部来自
Agent 工具集声明，由内嵌 adapter 暴露。
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from claude_agent_sdk import McpSdkServerConfig

from app.db.base import DEFAULT_USER_ID
from app.services.generation.generation_queue_client import batch_enqueue_and_wait
from app.services.generation.task_execution import TaskLink
from app.services.project.project_manager import ProjectManager
from app.tools.ad_story_setting import SUBMIT_AD_STORY_SETTING
from app.mcp_server.embedded import embedded_server
from app.tools.toolset import AGENT_TOOLSET
from app.services.tool_context import CallerContext, ProjectScope, Services


def build_juling_mcp_server(
    *,
    project_name: str,
    data_root: Path,
    user_id: str = DEFAULT_USER_ID,
    resolve_task_link: Callable[[str, dict[str, Any]], TaskLink | None] | None = None,
) -> McpSdkServerConfig:
    """以会话项目构建暴露全部 剧灵 工具的 in-process MCP server；生成类工具等到批次终态再返回。"""
    return embedded_server(
        (*AGENT_TOOLSET, SUBMIT_AD_STORY_SETTING),
        name="juling",
        version="1.0.0",
        scope=ProjectScope(project_name=project_name, data_root=data_root),
        caller=CallerContext(user_id=user_id, source="embedded", batch_waiter=batch_enqueue_and_wait),
        services=Services.defaults(ProjectManager(data_root)),
        resolve_task_link=resolve_task_link,
    )


__all__ = ["build_juling_mcp_server"]
