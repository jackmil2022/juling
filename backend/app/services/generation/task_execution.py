"""Persist application-observed stages independently of provider and agent payloads."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.db import safe_session_factory
from app.db.base import utc_now
from app.models.task import TaskExecutionEvent
from app.services.project.project_change_hints import emit_project_change_batch

logger = logging.getLogger(__name__)

TaskLink = Callable[[str, str | None], None]
observe_task_link: ContextVar[TaskLink | None] = ContextVar("observe_task_link", default=None)


@dataclass(slots=True)
class _Execution:
    task_id: str
    project_name: str
    stage: str | None = None
    pending: deque[tuple[str, datetime]] = field(default_factory=deque)
    writer: asyncio.Task[None] | None = None


_execution: ContextVar[_Execution | None] = ContextVar("task_execution", default=None)
_writers: set[asyncio.Task[None]] = set()


@contextmanager
def observe_execution(task: Mapping[str, Any]) -> Iterator[None]:
    token = _execution.set(_Execution(str(task["task_id"]), str(task["project_name"])))
    try:
        yield
    finally:
        _execution.reset(token)


def report_stage(stage: str) -> None:
    """Capture the boundary without adding a cancellation point to provider or artifact work."""
    execution = _execution.get()
    if execution is None or execution.stage == stage or len(execution.pending) >= 128:
        return
    execution.stage = stage
    execution.pending.append((stage, utc_now()))
    if execution.writer is None or execution.writer.done():
        execution.writer = asyncio.create_task(_persist_stages(execution))
        _writers.add(execution.writer)
        execution.writer.add_done_callback(_writers.discard)


async def _persist_stages(execution: _Execution) -> None:
    while execution.pending:
        pending = list(execution.pending)
        execution.pending.clear()
        try:
            async with asyncio.timeout(0.5), safe_session_factory() as session:
                session.add_all(
                    TaskExecutionEvent(task_id=execution.task_id, stage=stage, occurred_at=occurred_at)
                    for stage, occurred_at in pending
                )
                await session.commit()
            emit_project_change_batch(execution.project_name, [{
                "entity_type": "task",
                "entity_id": execution.task_id,
                "action": "task_execution_updated",
                "label": execution.task_id,
                "focus": None,
                "important": False,
            }])
        except Exception:
            logger.warning("记录任务阶段失败 task_id=%s", execution.task_id, exc_info=True)
