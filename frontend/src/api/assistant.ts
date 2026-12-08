import type {
SessionMeta,
ImagePayload,
EntriesResponse,
AcceptedMessageResponse,
QueuedMessageWithdrawal,
QueuedMessageResendResponse,
QueuedMessageWithdrawalResponse,
QueuedMessageSendNowResponse,
SkillInfo
} from "@/types";
import { openSseStream,type SseStreamHandle } from "@/utils/sse-stream";
import {
API_BASE,parseSseJson,
requestJson,
sseErrorHandler,
sseHeaders
} from "./client";
import type {
AssistantEntriesStreamOptions,SuccessResponse
} from "./types";


/** Build the project-scoped assistant base path. */
function assistantBase(projectName: string): string {
  return `/projects/${encodeURIComponent(projectName)}/assistant`;
}

export async function listAssistantSessions(
  projectName: string,
  status: string | null = null,
  options: { signal?: AbortSignal } = {}
): Promise<{ sessions: SessionMeta[] }> {
  const params = new URLSearchParams();
  if (status) params.append("status", status);
  const query = params.toString();
  return requestJson(
    `${assistantBase(projectName)}/sessions${query ? "?" + query : ""}`,
    { signal: options.signal }
  );
}

export async function getAssistantSession(
  projectName: string,
  sessionId: string,
  options: { signal?: AbortSignal } = {}
): Promise<{ session: SessionMeta }> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}`,
    { signal: options.signal }
  );
}

/** 冷读会话事件日志（after 为 seq 游标，-1 表示从头）。 */
export async function listAssistantEntries(
  projectName: string,
  sessionId: string,
  after: number = -1,
  options: { signal?: AbortSignal } = {}
): Promise<EntriesResponse> {
  const query = after >= 0 ? `?after=${after}` : "";
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/entries${query}`,
    { signal: options.signal }
  );
}

export async function sendAssistantMessage(
  projectName: string,
  content: string,
  sessionId?: string | null,
  images?: ImagePayload[],
  clientKey?: string
): Promise<AcceptedMessageResponse> {
  return requestJson(`${assistantBase(projectName)}/sessions/send`, {
    method: "POST",
    body: JSON.stringify({
      content,
      session_id: sessionId || undefined,
      images: images || [],
      client_key: clientKey || undefined,
    }),
  });
}

/**
 * 改写会话中某条历史用户消息：服务端分叉出新会话并在其上重跑。
 *
 * `sessionId` 是被改写的原会话，响应里的 `session_id` 是承接改写的新会话。
 * 运行中的会话由端点自动中断，调用方不必先停止。
 *
 * `images` 是锚点消息的图片附件，随改写后的文本一同进入分支会话的首条输入，
 * 形态与发送端点一致。
 */
export async function rewriteAssistantMessage(
  projectName: string,
  sessionId: string,
  anchorEntryUuid: string,
  content: string,
  images?: ImagePayload[],
  clientKey?: string
): Promise<AcceptedMessageResponse & { origin_session_id: string | null }> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/rewrite`,
    {
      method: "POST",
      body: JSON.stringify({
        anchor_entry_uuid: anchorEntryUuid,
        content,
        images: images || [],
        client_key: clientKey || undefined,
      }),
    }
  );
}

/**
 * 编辑或删除一条排队消息：服务端先向 Agent 撤回，撤回成功才移出排队。
 * 编辑且撤回成功时响应带回消息内容；Agent 已接收时 `outcome` 为 `accepted`。
 */
export async function withdrawQueuedMessage(
  projectName: string,
  sessionId: string,
  messageId: string,
  intent: QueuedMessageWithdrawal
): Promise<QueuedMessageWithdrawalResponse> {
  const path = `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/queued-messages/${encodeURIComponent(messageId)}`;
  return intent === "edit"
    ? requestJson(`${path}/edit`, { method: "POST" })
    : requestJson(path, { method: "DELETE" });
}

export async function resendQueuedMessage(
  projectName: string,
  sessionId: string,
  messageId: string
): Promise<QueuedMessageResendResponse> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/queued-messages/${encodeURIComponent(messageId)}/resend`,
    { method: "POST" }
  );
}

/**
 * 立即发送一条排队消息：服务端先向 Agent 撤回，撤回成功以 now 优先级重新送入，Agent 打断当前轮先处理它。
 * Agent 已接收时 `outcome` 为 `accepted`，不再重发。
 */
export async function sendQueuedMessageNow(
  projectName: string,
  sessionId: string,
  messageId: string
): Promise<QueuedMessageSendNowResponse> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/queued-messages/${encodeURIComponent(messageId)}/send-now`,
    { method: "POST" }
  );
}

export async function interruptAssistantSession(
  projectName: string,
  sessionId: string
): Promise<SuccessResponse> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/interrupt`,
    {
      method: "POST",
    }
  );
}

export async function answerAssistantQuestion(
  projectName: string,
  sessionId: string,
  questionId: string,
  answers: Record<string, string>
): Promise<SuccessResponse> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/questions/${encodeURIComponent(questionId)}/answer`,
    {
      method: "POST",
      body: JSON.stringify({ answers }),
    }
  );
}

/** entry 流 SSE URL（after 为 seq 游标；断线续传由流式客户端的 Last-Event-ID 承担）。 */
export function getAssistantEntriesStreamUrl(
  projectName: string,
  sessionId: string,
  after: number = -1
): string {
  const base = `${API_BASE}${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}/entries/stream`;
  return after >= 0 ? `${base}?after=${after}` : base;
}

/** 订阅会话 entry 流；事件 id 即 seq，断线后自动带 Last-Event-ID 重建续传。 */
export function openAssistantEntriesStream(options: AssistantEntriesStreamOptions): SseStreamHandle {
  return openSseStream({
    url: getAssistantEntriesStreamUrl(options.projectName, options.sessionId, options.after ?? -1),
    headers: sseHeaders,
    onMessage(message) {
      const payload = parseSseJson(message.data, "session");
      if (payload) options.onEvent(message.event, payload);
    },
    onError: sseErrorHandler(options.onError),
  });
}

export async function listAssistantSkills(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<{ skills: SkillInfo[] }> {
  return requestJson(
    `${assistantBase(projectName)}/skills`,
    { signal: options.signal }
  );
}

export async function deleteAssistantSession(
  projectName: string,
  sessionId: string
): Promise<SuccessResponse> {
  return requestJson(
    `${assistantBase(projectName)}/sessions/${encodeURIComponent(sessionId)}`,
    {
      method: "DELETE",
    }
  );
}
