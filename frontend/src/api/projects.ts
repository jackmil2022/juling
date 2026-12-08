import type {
ProjectData,
ProjectSummary,ExportDiagnostics,ImportFailureDiagnostics,
EpisodeScript,VideoCapabilities
} from "@/types";
import type {
DeletedProjectListing
} from "@/types/file-view";
import i18n from "@/i18n";
import {
API_BASE,requestJson
} from "./client";
import type {
AgentProfileStatus,CreateProjectPayload,SuccessResponse,VideoCapabilitiesQuery
} from "./types";


export function normalizeDiagnosticsBucket(value: unknown): { code: string; message: string; location?: string }[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .filter(
      (item): item is { code: string; message: string; location?: string } =>
        Boolean(item)
        && typeof item === "object"
        && typeof (item as { code?: unknown }).code === "string"
        && typeof (item as { message?: unknown }).message === "string"
    )
    .map((item) => ({
      code: item.code,
      message: item.message,
      ...(typeof item.location === "string" ? { location: item.location } : {}),
    }));
}

export function normalizeImportFailureDiagnostics(value: unknown): ImportFailureDiagnostics {
  const payload = (value && typeof value === "object") ? value as Record<string, unknown> : {};
  return {
    blocking: normalizeDiagnosticsBucket(payload.blocking),
    auto_fixable: normalizeDiagnosticsBucket(payload.auto_fixable),
    warnings: normalizeDiagnosticsBucket(payload.warnings),
  };
}

function normalizeExportDiagnostics(value: unknown): ExportDiagnostics {
  const payload = (value && typeof value === "object") ? value as Record<string, unknown> : {};
  return {
    blocking: normalizeDiagnosticsBucket(payload.blocking),
    auto_fixed: normalizeDiagnosticsBucket(payload.auto_fixed),
    warnings: normalizeDiagnosticsBucket(payload.warnings),
  };
}

function videoCapabilitiesQuery(options: VideoCapabilitiesQuery): string {
  const params = new URLSearchParams();
  if (options.videoBackend) params.set("video_backend", options.videoBackend);
  if (options.resolution !== undefined) params.set("resolution", options.resolution ?? "");
  if (options.usesReferenceImages !== undefined) {
    params.set("uses_reference_images", String(options.usesReferenceImages));
  }
  return params.size > 0 ? `?${params.toString()}` : "";
}

export async function listProjects(options: { signal?: AbortSignal } = {}): Promise<{ projects: ProjectSummary[] }> {
  return requestJson("/projects", { signal: options.signal });
}

export async function createProject(
  payload: CreateProjectPayload,
): Promise<{ success: boolean; name: string; project: ProjectData }> {
  return requestJson("/projects", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getProject(
  name: string,
  options: { signal?: AbortSignal } = {}
): Promise<{
  project: ProjectData;
  scripts: Record<string, EpisodeScript>;
  asset_fingerprints?: Record<string, number>;
}> {
  return requestJson(`/projects/${encodeURIComponent(name)}`, { signal: options.signal });
}

export async function updateProject(
  name: string,
  updates: Partial<ProjectData> & { clear_style_image?: boolean }
): Promise<{ success: boolean; project: ProjectData }> {
  if ("content_mode" in updates) {
    throw new Error(i18n.t("errors:content_mode_immutable"));
  }
  return requestJson(`/projects/${encodeURIComponent(name)}`, {
    method: "PATCH",
    body: JSON.stringify(updates),
  });
}

export async function getAgentProfileStatus(
  name: string,
  options: { signal?: AbortSignal } = {}
): Promise<AgentProfileStatus> {
  return requestJson(`/projects/${encodeURIComponent(name)}/agent-profile`, { signal: options.signal });
}

export async function resetAgentProfile(name: string): Promise<AgentProfileStatus> {
  return requestJson(`/projects/${encodeURIComponent(name)}/agent-profile/reset`, {
    method: "POST",
  });
}

export async function deleteProject(name: string): Promise<SuccessResponse> {
  return requestJson(`/projects/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}

export async function listDeletedProjects(options: { signal?: AbortSignal } = {}): Promise<DeletedProjectListing> {
  return requestJson("/deleted-projects", { signal: options.signal });
}

/** 整体恢复已删除项目；原名被占用时服务端加后缀，返回恢复后的项目名。 */
export async function restoreDeletedProject(id: string): Promise<{ name: string }> {
  return requestJson(`/deleted-projects/${encodeURIComponent(id)}/restore`, { method: "POST" });
}

export async function purgeDeletedProject(id: string): Promise<{ success: boolean }> {
  return requestJson(`/deleted-projects/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/**
 * 项目上下文的视频模型能力。`videoBackend` 为表单里未保存的候选模型（缺省按已落盘配置解析）；
 * `resolution` / `usesReferenceImages` 是时长联动约束的求值上下文：缺省（undefined）由服务端
 * 按项目已保存档位与生成模式求值，`resolution: null` 表示表单里显式选了「自动」（发空串，
 * 服务端不回退到已保存档位）。收窄规则只在服务端，响应的 `duration_constraints` 已算好。
 */
export async function getVideoCapabilities(
  name: string,
  options: VideoCapabilitiesQuery = {}
): Promise<VideoCapabilities> {
  return requestJson(
    `/projects/${encodeURIComponent(name)}/video-capabilities${videoCapabilitiesQuery(options)}`,
    { signal: options.signal },
  );
}

/** 无项目上下文（创建向导）的视频模型能力，按候选模型解析；参数语义同 getVideoCapabilities。 */
export async function getModelVideoCapabilities(
  videoBackend: string,
  options: Omit<VideoCapabilitiesQuery, "videoBackend"> = {}
): Promise<VideoCapabilities> {
  return requestJson(`/providers/video-capabilities${videoCapabilitiesQuery({ ...options, videoBackend })}`, {
    signal: options.signal,
  });
}

export async function requestExportToken(
  projectName: string,
  scope: "full" | "current" = "full"
): Promise<{ download_token: string; expires_in: number; diagnostics: ExportDiagnostics }> {
  const payload = await requestJson<{
    download_token: string;
    expires_in: number;
    diagnostics?: unknown;
  }>(
    `/projects/${encodeURIComponent(projectName)}/export/token?scope=${encodeURIComponent(scope)}`,
    {
      method: "POST",
    }
  );
  return {
    download_token: payload.download_token,
    expires_in: payload.expires_in,
    diagnostics: normalizeExportDiagnostics(payload.diagnostics),
  };
}

export function getExportDownloadUrl(
  projectName: string,
  downloadToken: string,
  scope: "full" | "current" = "full"
): string {
  return `${API_BASE}/projects/${encodeURIComponent(projectName)}/export?download_token=${encodeURIComponent(downloadToken)}&scope=${encodeURIComponent(scope)}`;
}
