import type {
TaskItem,
TaskStats,ProjectChangeBatchPayload,
ProjectEventSnapshotPayload,
ProjectDeletedPayload,
AssistantSessionResumedPayload,EpisodeItemRef
} from "@/types";
import { openSseStream,type SseStreamHandle } from "@/utils/sse-stream";
import {
API_BASE,parseSseJson,
requestJson,
sseErrorHandler,
sseHeaders
} from "./client";
import type {
ProjectEventStreamOptions,TaskListFilters
} from "./types";


export async function getTask(taskId: string): Promise<TaskItem> {
  const { task } = await requestJson<{ task: TaskItem }>(`/tasks/${encodeURIComponent(taskId)}`);
  return task;
}

export async function getTaskExecution(taskId: string, after: number, signal: AbortSignal) {
  return requestJson<import("@/types/task").TaskExecution>(
    `/tasks/${encodeURIComponent(taskId)}/execution?after=${after}`, { signal },
  );
}

export async function listTasks(
  filters: TaskListFilters = {}
): Promise<{ items: TaskItem[]; total: number; page: number; page_size: number }> {
  const params = new URLSearchParams();
  if (filters.projectName) params.append("project_name", filters.projectName);
  if (filters.status) params.append("status", filters.status);
  if (filters.taskType) params.append("task_type", filters.taskType);
  if (filters.source) params.append("source", filters.source);
  if (filters.page) params.append("page", String(filters.page));
  if (filters.pageSize) params.append("page_size", String(filters.pageSize));
  const query = params.toString();
  return requestJson(`/tasks${query ? "?" + query : ""}`);
}

export async function listProjectTasks(
  projectName: string,
  filters: Omit<TaskListFilters, "projectName"> = {}
): Promise<{ items: TaskItem[]; total: number; page: number; page_size: number }> {
  const params = new URLSearchParams();
  if (filters.status) params.append("status", filters.status);
  if (filters.taskType) params.append("task_type", filters.taskType);
  if (filters.source) params.append("source", filters.source);
  if (filters.page) params.append("page", String(filters.page));
  if (filters.pageSize) params.append("page_size", String(filters.pageSize));
  const query = params.toString();
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/tasks${query ? "?" + query : ""}`
  );
}

export async function getTaskStats(
  projectName: string | null = null
): Promise<{ stats: TaskStats }> {
  const params = new URLSearchParams();
  if (projectName) params.append("project_name", projectName);
  const query = params.toString();
  return requestJson(`/tasks/stats${query ? "?" + query : ""}`);
}

export async function cancelPreview(
  taskId: string,
  options: { signal?: AbortSignal } = {},
): Promise<{
  task: {
    task_id: string;
    task_type: string;
    resource_id: string;
    resource_ref?: EpisodeItemRef | null;
    status: string;
  };
  cascaded: { task_id: string; task_type: string; resource_id: string; resource_ref?: EpisodeItemRef | null }[];
}> {
  return requestJson(`/tasks/${encodeURIComponent(taskId)}/cancel-preview`, {
    signal: options.signal,
  });
}

export async function cancelTask(
  taskId: string
): Promise<{
  cancelled: TaskItem[];
  skipped_terminal: TaskItem[];
}> {
  return requestJson(`/tasks/${encodeURIComponent(taskId)}/cancel`, {
    method: "POST",
  });
}

export async function retryTaskDownload(taskId: string): Promise<{ task: TaskItem }> {
  return requestJson(`/tasks/${encodeURIComponent(taskId)}/retry-download`, {
    method: "POST",
  });
}

export async function cancelAllPreview(
  projectName: string,
  options: { signal?: AbortSignal } = {},
): Promise<{ queued_count: number }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/tasks/cancel-all-preview`, {
    signal: options.signal,
  });
}

export async function cancelAllQueued(
  projectName: string
): Promise<{ cancelled_count: number; skipped_running_count: number }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/tasks/cancel-all`,
    { method: "POST" }
  );
}

/** 订阅项目事件流；断线后自动重建，重建后服务端重新下发 snapshot。 */
export function openProjectEventStream(options: ProjectEventStreamOptions): SseStreamHandle {
  const url = `${API_BASE}/projects/${encodeURIComponent(options.projectName)}/events/stream`;
  return openSseStream({
    url,
    headers: sseHeaders,
    onMessage(message) {
      const payload = parseSseJson(message.data, "project event");
      if (!payload) return;
      switch (message.event) {
        case "snapshot":
          options.onSnapshot?.(payload as unknown as ProjectEventSnapshotPayload);
          break;
        case "changes":
          options.onChanges?.(payload as unknown as ProjectChangeBatchPayload);
          break;
        case "project_deleted":
          options.onProjectDeleted?.(payload as unknown as ProjectDeletedPayload);
          break;
        case "assistant_session_resumed":
          options.onAssistantSessionResumed?.(payload as unknown as AssistantSessionResumedPayload);
          break;
        default:
          break;
      }
    },
    onError: sseErrorHandler(options.onError),
  });
}
