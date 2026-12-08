import type {
ImportConflictPolicy,
ImportProjectResponse,FinalCutStatus,
JianyingDraftStatus,
JianyingVersion,
RenderOptions,
RenderSubmission,
SubtitleMode,
ImportFailureDiagnostics
} from "@/types";
import type {
PresentationReadModel,
PresentationRequestOptions,
PresentationResourceType,
} from "@/types/presentation";
import type {
WorkflowMigrationReport
} from "@/types/workflow";
import type {
EditTimelinePreviewMedia,
EditTimelineReadout,
EditTimelineSummary,ProjectBgm,
TimelineAudioAnalysis,
TimelineNarration,
TimelineClipOperation,
TimelineSubtitle
} from "@/types/edit-timeline";
import i18n from "@/i18n";
import {
API_BASE,
handleUnauthorized,requestJson,throwIfNotOk,
withAuth
} from "./client";
import {
type ImportErrorPayload
} from "./errors";
import { normalizeDiagnosticsBucket,normalizeImportFailureDiagnostics } from "./projects";
import { postFileUpload } from "./upload";

function presentationEndpoint(
  projectName: string,
  resourceType: PresentationResourceType,
  resourceId: string,
  options: PresentationRequestOptions,
  suffix = "",
): string {
  const query = new URLSearchParams({ variant: options.variant ?? "post_production" });
  if (options.videoVersion !== undefined) query.set("video_version", String(options.videoVersion));
  if (options.audioVersion !== undefined) query.set("audio_version", String(options.audioVersion));
  return `/projects/${encodeURIComponent(projectName)}/presentations/${resourceType}/${encodeURIComponent(resourceId)}${suffix}?${query.toString()}`;
}

/** 按当前脚本机械新建一条剪辑时间线（整段使用、全部硬切）；显示名在集内重名时 409，本集没有可用视频时 422。 */
export async function createEditTimeline(projectName: string, episode: number, name: string): Promise<EditTimelineReadout> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/edit-timelines`, {
    method: "POST",
    body: JSON.stringify({ from: "script", name }),
  });
}

function editTimelinePath(projectName: string, timelineId: string): string {
  return `/projects/${encodeURIComponent(projectName)}/edit-timelines/${encodeURIComponent(timelineId)}`;
}

/** 成片现状；旁白版本省略时按项目默认，字幕省略时烧入。 */
export async function getFinalCutStatus(
  projectName: string,
  timelineId: string,
  options: { narration?: TimelineNarration; subtitles?: SubtitleMode; signal?: AbortSignal } = {}
): Promise<FinalCutStatus> {
  const query = new URLSearchParams();
  if (options.narration) query.set("narration", options.narration);
  if (options.subtitles) query.set("subtitles", options.subtitles);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return requestJson(`${editTimelinePath(projectName, timelineId)}/final-cut${suffix}`, {
    signal: options.signal,
  });
}

/**
 * 入队渲染成片（最新修订）。组件经 actions/render 调用。
 * @enqueue
 */
export async function renderFinalCut(
  projectName: string,
  timelineId: string,
  options: Partial<RenderOptions> = {}
): Promise<RenderSubmission> {
  return requestJson(`${editTimelinePath(projectName, timelineId)}/final-cut`, {
    method: "POST",
    body: JSON.stringify(options),
  });
}

/** 剪映草稿现状；旁白版本省略时按项目默认。 */
export async function getJianyingDraftStatus(
  projectName: string,
  timelineId: string,
  options: { narration?: TimelineNarration; signal?: AbortSignal } = {}
): Promise<JianyingDraftStatus> {
  const suffix = options.narration ? `?${new URLSearchParams({ narration: options.narration }).toString()}` : "";
  return requestJson(`${editTimelinePath(projectName, timelineId)}/jianying-draft${suffix}`, {
    signal: options.signal,
  });
}

/**
 * 入队导出剪映草稿（最新修订，旁白版本省略时按项目默认）。组件经 actions/render 调用。
 * @enqueue
 */
export async function exportJianyingDraft(
  projectName: string,
  timelineId: string,
  options: { narration?: TimelineNarration } = {}
): Promise<RenderSubmission> {
  return requestJson(`${editTimelinePath(projectName, timelineId)}/jianying-draft`, {
    method: "POST",
    body: JSON.stringify(options),
  });
}

/** 已登记剪映草稿的下载地址：本机草稿目录与剪映版本在下载时代入。 */
export function getJianyingDraftDownloadUrl(
  projectName: string,
  timelineId: string,
  draftPath: string,
  downloadToken: string,
  jianyingVersion: JianyingVersion,
  narration?: TimelineNarration
): string {
  const query = new URLSearchParams({
    draft_path: draftPath,
    download_token: downloadToken,
    jianying_version: jianyingVersion,
    ...(narration ? { narration } : {}),
  });
  return `${API_BASE}${editTimelinePath(projectName, timelineId)}/jianying-draft/download?${query.toString()}`;
}

export async function getPresentation(
  projectName: string,
  resourceType: PresentationResourceType,
  resourceId: string,
  options: PresentationRequestOptions = {},
): Promise<PresentationReadModel> {
  const endpoint = presentationEndpoint(projectName, resourceType, resourceId, options);
  return requestJson(endpoint, { signal: options.signal });
}

export async function downloadPresentationBundle(
  projectName: string,
  resourceType: PresentationResourceType,
  resourceId: string,
  options: PresentationRequestOptions = {},
): Promise<{ blob: Blob; filename: string }> {
  const endpoint = presentationEndpoint(projectName, resourceType, resourceId, options, "/bundle");
  const response = await fetch(`${API_BASE}${endpoint}`, withAuth(endpoint));
  await throwIfNotOk(response, `HTTP ${response.status}`);
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = disposition.match(/filename="?([^";]+)"?/)?.[1] ?? `${resourceId}_presentation.zip`;
  return { blob: await response.blob(), filename };
}

/** 一集的剪辑时间线列表，按创建顺序排列。 */
export async function listEditTimelines(
  projectName: string,
  episode: number,
  options: { signal?: AbortSignal } = {},
): Promise<{ timelines: EditTimelineSummary[] }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/edit-timelines?episode=${episode}`,
    { signal: options.signal },
  );
}

/** 剪辑时间线最新修订的读取结果。 */
export async function getEditTimeline(
  projectName: string,
  timelineId: string,
  options: { signal?: AbortSignal } = {},
): Promise<EditTimelineReadout> {
  return requestJson(
    editTimelinePath(projectName, timelineId),
    { signal: options.signal },
  );
}

export function editTimelineClip(projectName: string, timelineId: string, baseRevision: number, operation: TimelineClipOperation): Promise<{ revision: number; base_revision: number }> {
  return requestJson(`${editTimelinePath(projectName, timelineId)}/clips`, {
    method: "POST", body: JSON.stringify({ base_revision: baseRevision, operation }),
  });
}

export function replaceTimelineSubtitles(projectName: string, timelineId: string, baseRevision: number, subtitles: TimelineSubtitle[]): Promise<{ revision: number }> {
  return requestJson(`${editTimelinePath(projectName, timelineId)}/subtitles`, {
    method: "PUT", body: JSON.stringify({ base_revision: baseRevision, subtitles }),
  });
}

export function restoreEditTimeline(projectName: string, timelineId: string, revision: number, expectedRevision: number): Promise<{ revision: number }> {
  return requestJson(`${editTimelinePath(projectName, timelineId)}/restore`, {
    method: "POST", body: JSON.stringify({ revision, expected_revision: expectedRevision }),
  });
}

/** 重命名剪辑时间线：只改显示名，不产生修订。 */
export async function renameEditTimeline(
  projectName: string,
  timelineId: string,
  name: string,
): Promise<EditTimelineSummary> {
  return requestJson(
    editTimelinePath(projectName, timelineId),
    { method: "PATCH", body: JSON.stringify({ name }) },
  );
}

/** 删除剪辑时间线及其成片与剪映草稿；仍有渲染任务在排队或执行时服务端拒绝。 */
export async function deleteEditTimeline(projectName: string, timelineId: string): Promise<void> {
  await requestJson(
    editTimelinePath(projectName, timelineId),
    { method: "DELETE" },
  );
}

/** 剪辑时间线最新修订的预览素材层：各视频单元的旁白配音与字幕条目。 */
export async function getEditTimelinePreviewMedia(
  projectName: string,
  timelineId: string,
  options: { signal?: AbortSignal } = {},
): Promise<EditTimelinePreviewMedia> {
  return requestJson(
    `${editTimelinePath(projectName, timelineId)}/preview-media`,
    { signal: options.signal },
  );
}

export async function getTimelineAudioAnalysis(projectName: string, path: string, signal: AbortSignal): Promise<TimelineAudioAnalysis> {
  const query = new URLSearchParams({ path });
  return requestJson(`/projects/${encodeURIComponent(projectName)}/timeline-audio?${query}`, { signal });
}

export function getTimelineAudioStemUrl(projectName: string, key: string, kind: "dialogue" | "sfx"): string {
  return `${API_BASE}/timeline-audio/${encodeURIComponent(projectName)}/${key}/${kind}.wav`;
}

/** 上传一首 BGM：服务端实测响度并登记为项目级素材，各集的剪辑时间线都能用。 */
export async function uploadBgm(projectName: string, file: File): Promise<{ success: boolean; bgm: ProjectBgm }> {
  return postFileUpload(`/projects/${encodeURIComponent(projectName)}/upload/bgm`, file);
}

/**
 * 导入项目 ZIP。导入包升级时有调整或没能带入的内容、且未带 `confirmReport` 时，服务端以 409 拒绝并
 * 不留下任何项目数据：抛出的错误带 `confirmation_required` 与 `migration_report`，用户确认后带上
 * `confirmReport` 重新提交。
 */
export async function importProject(
  file: File,
  conflictPolicy: ImportConflictPolicy = "prompt",
  options: { confirmReport?: boolean } = {},
): Promise<ImportProjectResponse> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("conflict_policy", conflictPolicy);
  if (options.confirmReport) formData.append("confirm_report", "true");

  const response = await fetch(
    `${API_BASE}/projects/import`,
    withAuth("/projects/import", {
      method: "POST",
      body: formData,
    })
  );

  if (!response.ok) {
    handleUnauthorized(response);

    const payload = await response
      .json()
      .catch(() => ({ detail: response.statusText, errors: [], warnings: [] })) as ImportErrorPayload;
    const detail = typeof payload.detail === "string" ? payload.detail : i18n.t("errors:import_failed");
    const error = new Error(detail) as Error & {
      status?: number;
      detail?: string;
      errors?: string[];
      warnings?: string[];
      conflict_project_name?: string;
      confirmation_required?: boolean;
      migration_report?: WorkflowMigrationReport;
      migration_report_episodes?: { episode: number; title: string }[];
      diagnostics?: ImportFailureDiagnostics;
    };
    error.status = response.status;
    error.detail = detail;
    error.errors = Array.isArray(payload.errors) ? payload.errors : [];
    error.warnings = Array.isArray(payload.warnings) ? payload.warnings : [];
    if (typeof payload.conflict_project_name === "string") {
      error.conflict_project_name = payload.conflict_project_name;
    }
    if (payload.confirmation_required === true && payload.migration_report) {
      error.confirmation_required = true;
      error.migration_report = payload.migration_report as WorkflowMigrationReport;
      error.migration_report_episodes = Array.isArray(payload.episodes)
        ? (payload.episodes as { episode: number; title: string }[])
        : [];
    }
    error.diagnostics = normalizeImportFailureDiagnostics(payload.diagnostics);
    throw error;
  }

  const payload = await response.json() as ImportProjectResponse & { diagnostics?: { auto_fixed?: unknown[]; warnings?: unknown[] } };
  return {
    ...payload,
    diagnostics: {
      auto_fixed: normalizeDiagnosticsBucket(payload?.diagnostics?.auto_fixed),
      warnings: normalizeDiagnosticsBucket(payload?.diagnostics?.warnings),
    },
  };
}
