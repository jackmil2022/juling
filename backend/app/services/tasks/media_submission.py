"""Submit media batches and optionally wait for embedded Agent results."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from app.services.generation.generation_batch import GenerationBatchReadModel, build_generation_batch_admission
from app.services.generation.generation_queue import GenerationQueue, cleanup_fresh_generation_batch
from app.services.generation.generation_queue_client import BatchTaskResult, TaskSpec, submit_generation_batch
from app.services.generation.generation_result import GenerationBatchResult, GenerationTargetState


type BatchWaiter = Callable[..., Awaitable[tuple[list[BatchTaskResult], list[BatchTaskResult]]]]


@dataclass(frozen=True, slots=True)
class MediaGenerationSubmission:
    batch: GenerationBatchReadModel
    successes: list[BatchTaskResult] | None = None
    failures: list[BatchTaskResult] | None = None


async def submit_media_generation(
    *,
    project_name: str,
    source: Literal["embedded", "mcp", "webui"],
    user_id: str,
    queue: GenerationQueue,
    batch_waiter: BatchWaiter | None,
    operation: str,
    preflight: GenerationBatchResult,
    pending_ids: list[str],
    specs: list[TaskSpec],
    states: dict[str, GenerationTargetState] | None = None,
    admission: dict[str, dict[str, Any]] | None = None,
    dependencies: Mapping[str, str] | None = None,
) -> MediaGenerationSubmission:
    """提交一批媒体生成：远程调用方即返批次句柄，内嵌调用方经 ``batch_waiter`` 等到批次终态。

    ``dependencies`` 记下批内先后：某单元要等同批另一单元的任务成功后才执行（其 ``TaskSpec``
    经 ``dependency_resource_id`` 指向那个单元），前置失败时它不提交给供应商。
    """
    requested, blocked = build_generation_batch_admission(
        preflight=preflight,
        pending_ids=pending_ids,
        states=states,
        admission=admission,
        dependencies=dependencies,
    )
    if source != "embedded":
        batch, _enqueued, _enqueue_failures = await submit_generation_batch(
            project_name=project_name,
            operation=operation,
            requested=requested,
            blocked=blocked,
            specs=specs,
            source=source,
            user_id=user_id,
            queue=queue,
        )
        return MediaGenerationSubmission(batch=batch)
    batch_id = await queue.create_generation_batch(
        project_name=project_name,
        operation=operation,
        requested=requested,
        blocked=blocked,
        source=source,
        user_id=user_id,
    )
    try:
        waiter = batch_waiter
        if waiter is None:
            raise ValueError("embedded media generation requires a batch waiter")
        if specs:
            successes, failures = await waiter(
                project_name=project_name,
                specs=specs,
                batch_id=batch_id,
                queue=queue,
                user_id=user_id,
            )
        else:
            successes, failures = [], []
        settled = await queue.get_generation_batch(
            project_name=project_name,
            batch_id=batch_id,
            user_id=user_id,
        )
        return MediaGenerationSubmission(batch=settled, successes=successes, failures=failures)
    except BaseException as failure:
        await cleanup_fresh_generation_batch(
            queue,
            project_name=project_name,
            batch_id=batch_id,
            user_id=user_id,
            failure=failure,
        )
        raise
