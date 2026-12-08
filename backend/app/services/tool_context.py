"""Shared request context and result types for REST, MCP, and embedded tools."""

from __future__ import annotations

import functools
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.config.resolver import ConfigResolver
from app.db import async_session_factory
from app.services.generation.generation_queue import GenerationQueue, get_generation_queue
from app.services.project.project_manager import ProjectManager
from app.services.project.workflow_planner import WorkflowPlanner
from app.services.tasks.media_submission import BatchWaiter


@dataclass(frozen=True, slots=True)
class ToolRequest[RequestT]:
    value: RequestT


@dataclass(frozen=True, slots=True)
class ProjectScope:
    project_name: str
    data_root: Path


@dataclass(frozen=True, slots=True)
class CallerContext:
    """调用方身份与宿主。

    ``source`` 决定长任务阻塞还是即返：``embedded`` 由 ``batch_waiter`` 入队并等到批次终态，
    ``mcp`` 与 Web 的 ``webui`` 提交后立即返回批次句柄、不需要等待器。
    """

    user_id: str
    source: Literal["embedded", "mcp", "webui"]
    batch_waiter: BatchWaiter | None = None

    def waiting_with(self, **options: Any) -> CallerContext:
        """给等待器绑定额外选项（如 ``on_enqueued`` / ``stop_on_failure``）；没有等待器时原样返回。"""
        if self.batch_waiter is None:
            return self
        return replace(self, batch_waiter=functools.partial(self.batch_waiter, **options))


@dataclass(frozen=True, slots=True)
class Services:
    projects: ProjectManager
    workflow_planner: WorkflowPlanner
    capabilities: ConfigResolver
    queue: GenerationQueue = field(default_factory=get_generation_queue)
    #: 读写数据库记录（如供应商素材关联）的会话工厂。
    sessions: async_sessionmaker[AsyncSession] = field(default_factory=lambda: async_session_factory)

    @classmethod
    def defaults(cls, projects: ProjectManager) -> Services:
        """生产缺省协作者：该项目管理器的工作流规划器、读数据库的配置解析器、全局生成队列与会话工厂。"""
        return cls(
            projects=projects,
            workflow_planner=WorkflowPlanner(projects),
            capabilities=ConfigResolver(async_session_factory),
        )


@dataclass(frozen=True, slots=True)
class ToolProblem:
    code: str
    detail: str
    action: str | None = None
    params: dict[str, Any] | None = None

    def model_dump(self, *, mode: str = "python") -> dict[str, Any]:
        del mode
        payload: dict[str, Any] = {"code": self.code, "detail": self.detail}
        if self.action is not None:
            payload["action"] = self.action
        if self.params is not None:
            payload["params"] = self.params
        return payload


@dataclass(frozen=True, slots=True)
class ToolOutcome[ResultT]:
    value: ResultT | None = None
    problem: ToolProblem | None = None


class NoArguments(BaseModel):
    """不带参数的工具请求。"""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ToolMessage(BaseModel):
    message: str


def _unexpected(name: str, exc: BaseException) -> ToolProblem:
    return ToolProblem("internal_error", f"{name} 失败: {exc}")
