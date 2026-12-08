import type { AgentMemoryOverview,AgentMemoryScope } from "@/types/agent-memory";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";


/** 记忆接口的路径前缀：用户记忆不带 user_id（服务端从当前登录用户派生）。 */
function agentMemoryBase(scope: AgentMemoryScope): string {
  return scope.level === "user"
    ? "/agent/memory"
    : `/projects/${encodeURIComponent(scope.projectName)}/agent-memory`;
}

/**
 * 用户记忆与项目记忆的接口形状完全一致，只有路径前缀不同；两级共用同一组方法，
 * 调用点（同一个文件柜组件）因此只换 scope，不换调用。
 */
export async function getAgentMemory(
  scope: AgentMemoryScope,
  options: { signal?: AbortSignal } = {}
): Promise<AgentMemoryOverview> {
  return requestJson(agentMemoryBase(scope), { signal: options.signal });
}

/** 记忆正文是含 frontmatter 的 Markdown 原文，按 text/plain 收发，不做任何解析。 */
export async function getAgentMemoryFile(
  scope: AgentMemoryScope,
  filename: string,
  options: { signal?: AbortSignal } = {}
): Promise<string> {
  const url = `${agentMemoryBase(scope)}/files/${encodeURIComponent(filename)}`;
  const response = await fetch(`${API_BASE}${url}`, withAuth(url, { signal: options.signal }));
  await throwIfNotOk(response, i18n.t("errors:memory_file_load_failed"));
  return response.text();
}

/** 纯覆盖写入：新建与保存走同一个 PUT，服务端无冲突检测。 */
export async function saveAgentMemoryFile(
  scope: AgentMemoryScope,
  filename: string,
  content: string
): Promise<{ name: string }> {
  const url = `${agentMemoryBase(scope)}/files/${encodeURIComponent(filename)}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, {
      method: "PUT",
      headers: { "Content-Type": "text/plain" },
      body: content,
    })
  );
  await throwIfNotOk(response, i18n.t("errors:memory_file_save_failed"));
  return response.json() as Promise<{ name: string }>;
}

export async function deleteAgentMemoryFile(
  scope: AgentMemoryScope,
  filename: string
): Promise<{ name: string }> {
  return requestJson(`${agentMemoryBase(scope)}/files/${encodeURIComponent(filename)}`, {
    method: "DELETE",
  });
}

export async function clearAgentMemory(scope: AgentMemoryScope): Promise<{ cleared: boolean }> {
  return requestJson(`${agentMemoryBase(scope)}/clear`, { method: "POST" });
}
