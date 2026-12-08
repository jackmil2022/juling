import type {
FileViewListing,
RestoreResult,
TrashListing,
TrashRecord
} from "@/types/file-view";
import type {
EpisodeNextStep,WorkflowPlan,
WorkflowPlanRequest,
WorkflowStatus
} from "@/types/workflow";
import type {
EpisodeEditOverview
} from "@/types/edit-timeline";
import type {
AdoptSourceFileTarget,
CreateEpisodeBody,
EpisodeDeletionResponse,EpisodesView,
ManualSplitAction,
ManualSplitResponse,
ReplanAdoptionResponse,
ReplanPreview,
StopEpisodePlanningResponse,
SourceFileChangeResponse,
SourceKind,
SourceKindChangeResult
} from "@/types/episodes-view";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";
import {
ConflictError
} from "./errors";
import type {
ShotUploadResult,
SuccessResponse
} from "./types";
import { postFileUpload } from "./upload";

/** 项目文件缩略图的可选宽度，与服务端 `?w=` 的档位一致；其它宽度服务端会向上取档。 */
export type FileUrlWidth = 160 | 320 | 640 | 1280;

export interface FileUrlOptions {
  /** 请求服务端缩略图的目标宽度（WebP、等比）；省略即原图。 */
  width?: FileUrlWidth;
}

/** 列出项目目录（`path` 为空串时是项目根）的直接子项，大目录按需逐级展开。 */
export async function getFileView(
  projectName: string,
  path: string,
  options: { signal?: AbortSignal } = {}
): Promise<FileViewListing> {
  const query = new URLSearchParams({ path }).toString();
  return requestJson(`/projects/${encodeURIComponent(projectName)}/file-view?${query}`, { signal: options.signal });
}

/** 读取单个文件的原始内容，用于预览与下载；鉴权接口，所以取 Blob 而不是给出可直接打开的地址。 */
export async function getFileViewContent(
  projectName: string,
  path: string,
  options: { download?: boolean; signal?: AbortSignal } = {}
): Promise<Blob> {
  const query = new URLSearchParams({ path, ...(options.download ? { download: "true" } : {}) }).toString();
  const url = `/projects/${encodeURIComponent(projectName)}/file-view/content?${query}`;
  const response = await fetch(`${API_BASE}${url}`, withAuth(url, { signal: options.signal }));
  await throwIfNotOk(response, i18n.t("errors:file_view_load_failed"));
  return response.blob();
}

/** 把一个未引用文件或非当前的历史版本移进项目回收站；其余角色由服务端拒绝。 */
export async function deleteFileViewEntry(projectName: string, path: string): Promise<{ record: TrashRecord }> {
  const query = new URLSearchParams({ path }).toString();
  return requestJson(`/projects/${encodeURIComponent(projectName)}/file-view?${query}`, { method: "DELETE" });
}

export async function getTrash(projectName: string, options: { signal?: AbortSignal } = {}): Promise<TrashListing> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/trash`, { signal: options.signal });
}

export async function restoreTrashRecord(projectName: string, recordId: string): Promise<RestoreResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/trash/${encodeURIComponent(recordId)}/restore`,
    { method: "POST" },
  );
}

/** 下载删除记录里的一个被删文件（降级恢复后只能下载的结构文件）。 */
export async function downloadTrashRecordFile(projectName: string, recordId: string, path: string): Promise<Blob> {
  const query = new URLSearchParams({ path }).toString();
  const url = `/projects/${encodeURIComponent(projectName)}/trash/${encodeURIComponent(recordId)}/files?${query}`;
  const response = await fetch(`${API_BASE}${url}`, withAuth(url));
  await throwIfNotOk(response, i18n.t("errors:file_view_load_failed"));
  return response.blob();
}

export async function purgeTrashRecord(projectName: string, recordId: string): Promise<{ success: boolean }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/trash/${encodeURIComponent(recordId)}`, {
    method: "DELETE",
  });
}

export async function emptyTrash(projectName: string): Promise<{ purged: number }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/trash`, { method: "DELETE" });
}

export async function uploadFile(
  projectName: string,
  uploadType: string,
  file: File,
  name: string | null = null,
  options: {
    onConflict?: "fail" | "replace" | "rename";
    /** 仅 source：whole_source 登记为整本源文的文件，episode 在播出顺序末尾登记一集自带原文的集。 */
    role?: "whole_source" | "episode";
    /** 仅 source 的 whole_source：登记后文件在整本源文清单里的下标，缺省接在末尾。 */
    insertAt?: number;
    /** 仅 source：剧情演绎项目这份原文的源文件类型，缺省为小说。 */
    sourceKind?: SourceKind;
    /**
     * 仅 source 的 whole_source：确认过的受影响集清单的版本。插入或覆盖整本源文文件波及切出集时，
     * 不带它的上传不写入，返回 `status=confirmation_required`、受影响集清单与 `revision`。
     */
    revision?: string;
    signal?: AbortSignal;
  } = {}
): Promise<{
  success: boolean;
  path?: string;
  /** 整本源文文件的插入或覆盖：是否已执行，以及受影响集清单。 */
  status?: SourceFileChangeResponse["status"];
  impact?: SourceFileChangeResponse["impact"];
  revision?: string;
  url?: string;
  filename?: string;
  /** role=episode：新登记的集 ID。 */
  episode?: number;
  normalized?: boolean;
  original_kept?: boolean;
  original_filename?: string;
  used_encoding?: string | null;
  chapter_count?: number;
}> {
  const formData = new FormData();
  formData.append("file", file);

  const qsParts: string[] = [];
  if (name) qsParts.push(`name=${encodeURIComponent(name)}`);
  if (uploadType === "source" && options.onConflict) {
    qsParts.push(`on_conflict=${encodeURIComponent(options.onConflict)}`);
  }
  if (uploadType === "source" && options.role) {
    qsParts.push(`role=${encodeURIComponent(options.role)}`);
  }
  if (uploadType === "source" && options.insertAt !== undefined) {
    qsParts.push(`insert_at=${options.insertAt}`);
  }
  if (uploadType === "source" && options.sourceKind) {
    qsParts.push(`source_kind=${options.sourceKind}`);
  }
  if (uploadType === "source" && options.revision) {
    qsParts.push(`revision=${encodeURIComponent(options.revision)}`);
  }
  const qs = qsParts.join("&");
  const url = `/projects/${encodeURIComponent(projectName)}/upload/${uploadType}${qs ? "?" + qs : ""}`;

  const response = await fetch(`${API_BASE}${url}`, withAuth(url, {
    method: "POST",
    body: formData,
    signal: options.signal,
  }));

  if (response.status === 409) {
    let detail: { existing?: string; suggested_name?: string; message?: string } | null = null;
    try {
      const body = (await response.json()) as { detail?: { existing?: string; suggested_name?: string; message?: string } };
      detail = body?.detail ?? null;
    } catch {
      /* ignore */
    }
    // 后端 SourceLoader 的 ConflictError 必然携带 existing + suggested_name；
    // 若 detail 缺字段则视为协议异常，抛通用错误（带文件名标识）而非手搓 fallback —
    // 避免前端"猜"一个可能与后端命名规则不一致的 suggested_name 误导用户
    if (!detail?.existing || !detail?.suggested_name) {
      throw new Error(i18n.t("errors:upload_conflict_incomplete", { filename: file.name }));
    }
    throw new ConflictError(
      detail.existing,
      detail.suggested_name,
      detail.message ?? "conflict",
    );
  }

  await throwIfNotOk(response, i18n.t("errors:upload_failed"));
  return (await response.json()) as {
    success: boolean;
    path?: string;
    status?: SourceFileChangeResponse["status"];
    impact?: SourceFileChangeResponse["impact"];
    revision?: string;
    url: string;
    filename?: string;
    normalized?: boolean;
    original_kept?: boolean;
    original_filename?: string;
    used_encoding?: string | null;
    chapter_count?: number;
  };
}

/** 上传参考图或分镜视频，替换该分镜的 AI 生成资产（参考图生视频，含多宫格参考图）。 */
export async function uploadShotMedia(
  projectName: string,
  scriptFile: string,
  shotId: string,
  kind: "storyboard" | "video",
  file: File
): Promise<ShotUploadResult> {
  const url =
    `/projects/${encodeURIComponent(projectName)}/shots/${encodeURIComponent(shotId)}` +
    `/upload/${kind}?script_file=${encodeURIComponent(scriptFile)}`;
  return postFileUpload<ShotUploadResult>(url, file);
}

export async function deleteStoryboardImage(projectName: string, shotId: string, scriptFile: string, shotRange?: string): Promise<SuccessResponse> {
  const query = new URLSearchParams({ script_file: scriptFile });
  if (shotRange) query.set("shot_range", shotRange);
  return requestJson(`/projects/${encodeURIComponent(projectName)}/shots/${encodeURIComponent(shotId)}/storyboard-image?${query}`, { method: "DELETE" });
}

/** 上传视频单元的成片视频。 */
export async function uploadReferenceUnitVideo(
  projectName: string,
  episode: number,
  unitId: string,
  file: File
): Promise<ShotUploadResult> {
  const url =
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}` +
    `/units/${encodeURIComponent(unitId)}/upload-video`;
  return postFileUpload<ShotUploadResult>(url, file);
}

/**
 * 取本次请求的权威工作流计划。无副作用：不入队、不写项目，
 * `confirmed_request_durations` 只作用于这一次求解。
 */
export async function getWorkflowPlan(
  projectName: string,
  request: WorkflowPlanRequest = {},
  options: { signal?: AbortSignal } = {}
): Promise<WorkflowPlan> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/workflow-plan`, {
    method: "POST",
    body: JSON.stringify(request),
    signal: options.signal,
  });
}

/** 项目层的制作状态：不指定集时，下一步取账本顺序中第一个未完成的集或项目层动作。 */
export async function getWorkflowStatus(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<WorkflowStatus> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/workflow-status`, {
    signal: options.signal,
  });
}

/** 账本顺序中每一集建议的下一步。 */
export async function getEpisodeNextSteps(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<{ episodes: EpisodeNextStep[] }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/workflow-status/episodes`, {
    signal: options.signal,
  });
}

/** 一集的剪辑概况：剪辑时间线条数、最近修改那条的问题数、成片已落后的几条。 */
export async function getEpisodeEditOverview(
  projectName: string,
  episode: number,
  options: { signal?: AbortSignal } = {}
): Promise<EpisodeEditOverview> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/edit-overview`, {
    signal: options.signal,
  });
}

/**
 * 重跑项目数据升级链，与 Agent 的 retry_project_migration 同一服务命令。
 * 仍失败时 422，`diagnostic.reason` 是失败原文，`diagnostic.details` 是结构化明细。
 */
export async function retryProjectMigration(projectName: string): Promise<{ success: boolean }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/migration/retry`, {
    method: "POST",
  });
}

/**
 * 记下用户已看过 `migratedAt` 那一份升级报告：之后制作状态不再给出它。没有待确认的报告时同样成功。
 * 盘上已换成另一份报告时不确认，`acknowledged` 为假。
 */
export async function acknowledgeMigrationReport(
  projectName: string,
  migratedAt: string,
): Promise<{ success: boolean; acknowledged: boolean }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/migration-report/acknowledge`, {
    method: "POST",
    body: JSON.stringify({ migrated_at: migratedAt }),
  });
}

/**
 * 项目文件地址。
 *
 * `cacheBust` 必填：带版本（通常是 assetFingerprints 里的 mtime_ns）的地址按 immutable 长缓存，
 * 文件改了换版本才会重新下载；资源确实没有版本时显式传 null，走服务端的协商缓存。
 * `options.width` 请求服务端缩略图（只对位图生效，原图不比目标宽时服务端直接回原图）。
 */
export function getFileUrl(
  projectName: string,
  path: string,
  cacheBust: number | string | null,
  options: FileUrlOptions = {}
): string {
  // 引导演示的占位图是现算的内联 SVG（data: URI），直接用，不要再包一层项目路径。
  // 只放行 data: —— 目前没有第二种自带协议的图源，多放行的协议只是没人用的入口。
  if (path.startsWith("data:")) {
    return path;
  }
  const base = `${API_BASE}/files/${encodeURIComponent(projectName)}/${path}`;
  const params: string[] = [];
  if (cacheBust != null && cacheBust !== "") {
    params.push(`v=${encodeURIComponent(String(cacheBust))}`);
  }
  if (options.width != null) {
    params.push(`w=${options.width}`);
  }
  return params.length ? `${base}?${params.join("&")}` : base;
}

/**
 * 获取 source 文件内容
 */
export async function getSourceContent(
  projectName: string,
  filename: string,
  options: { signal?: AbortSignal } = {}
): Promise<string> {
  const url = `/projects/${encodeURIComponent(projectName)}/source/${encodeURIComponent(filename)}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, { signal: options.signal })
  );
  await throwIfNotOk(response, i18n.t("errors:file_content_load_failed"));
  return response.text();
}

/** 「分集」视图：整本源文按集分段、每集体量与首尾句、source/ 里没有登记的文件。 */
export async function getEpisodesView(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<EpisodesView> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes-view`, {
    signal: options.signal,
  });
}

/**
 * 手工切分，直接写入分集账本。波及有产物的集、合并会并入未切分的原文（或 `dryRun`）时返回确认清单、不写入；
 * 确认后把清单里的集 ID 放进 `confirmEpisodes`、并入体量放进 `confirmMergedUnits` 重新提交。
 */
export async function manualSplit(
  projectName: string,
  action: ManualSplitAction,
  options: { confirmEpisodes?: number[]; confirmMergedUnits?: number; dryRun?: boolean } = {}
): Promise<ManualSplitResponse> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes-view/manual-split`, {
    method: "POST",
    body: JSON.stringify({
      ...action,
      confirm_episodes: options.confirmEpisodes ?? [],
      ...(options.confirmMergedUnits ? { confirm_merged_units: options.confirmMergedUnits } : {}),
      dry_run: options.dryRun ?? false,
    }),
  });
}

/** 从这一集开始重新规划的范围：会被替换的切出集与其中已开始制作的集。不发起，不写入。 */
export async function previewEpisodeReplan(projectName: string, episode: number): Promise<ReplanPreview> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episode-replan`, {
    method: "POST",
    body: JSON.stringify({ episode, dry_run: true }),
  });
}

/**
 * 采纳新的分集方案。不带 `revision` 时只返回服务端成文的后果；带上 `revision` 才采纳，
 * 后果在两次调用之间变了时再次返回确认。`deleteRetired` 把保留为无原文的集连同产物一起删除。
 */
export async function adoptEpisodeReplan(
  projectName: string,
  candidateId: string,
  options: { revision?: string | null; deleteRetired?: boolean } = {}
): Promise<ReplanAdoptionResponse> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episode-replan/adopt`, {
    method: "POST",
    body: JSON.stringify({
      candidate_id: candidateId,
      revision: options.revision ?? null,
      delete_retired: options.deleteRetired ?? false,
    }),
  });
}

/** 放弃新的分集方案，分集账本不变。 */
export async function discardEpisodeReplan(projectName: string, candidateId: string): Promise<void> {
  await requestJson(`/projects/${encodeURIComponent(projectName)}/episode-replan/discard`, {
    method: "POST",
    body: JSON.stringify({ candidate_id: candidateId }),
  });
}

/** 新建一集：插在 `after` 之后，缺省放在播出顺序末尾；带原文时是自带原文的集。返回新集 ID。 */
export async function createEpisode(projectName: string, body: CreateEpisodeBody): Promise<{ episode: number }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** 调整播出顺序：把这一集移到 `after` 之后，`after` 为 null 时移到最前。切出集之间违背源文顺序时 409。 */
export async function moveEpisode(projectName: string, episode: number, after: number | null): Promise<void> {
  await requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/move`, {
    method: "POST",
    body: JSON.stringify({ after }),
  });
}

/**
 * 删除一集。不带 `revision` 时只返回服务端成文的丢失清单；带上清单的 `revision` 才删除，
 * 清单在两次调用之间变了时再次返回确认。
 */
export async function deleteEpisode(
  projectName: string,
  episode: number,
  revision: string | null = null
): Promise<EpisodeDeletionResponse> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/delete`, {
    method: "POST",
    body: JSON.stringify({ revision }),
  });
}

/** 停止分集规划：取消排队中的窗口，执行中的那一窗照常完成，已切出的集保留。 */
export async function stopEpisodePlanning(projectName: string): Promise<StopEpisodePlanningResponse> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episode-planning/stop`, { method: "POST" });
}

/** 处置 source/ 里没有登记的文件：加入整本源文，或用作一集的原文（原文件随即删除）。 */
export async function adoptSourceFile(
  projectName: string,
  filename: string,
  target: AdoptSourceFileTarget
): Promise<{ success: boolean; target: string; episode?: number }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/adopt`,
    { method: "POST", body: JSON.stringify(target) }
  );
}

/**
 * 改整本源文文件的源文件类型（只对剧情演绎开放）。会让已开始制作的集的脚本规划判 stale 时，
 * 不带 `confirm` 不写入，返回 `needs_confirmation` 与这些集。
 */
export async function setSourceFileKind(
  projectName: string,
  filename: string,
  sourceKind: SourceKind,
  confirm = false
): Promise<SourceKindChangeResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/source-kind`,
    { method: "PUT", body: JSON.stringify({ source_kind: sourceKind, confirm }) }
  );
}

/**
 * 整本源文文件的编辑、替换、调序与删除。不带 `revision` 时，波及切出集的改动不写入，返回服务端成文的
 * 受影响集清单与 `revision`；带上它重新提交才执行，清单在两次调用之间变了时再次返回确认。没有受影响的集时直接执行。
 */
export async function editSourceFile(
  projectName: string,
  filename: string,
  text: string,
  revision: string | null = null
): Promise<SourceFileChangeResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/text`,
    { method: "PUT", body: JSON.stringify({ text, revision }) }
  );
}

/** 用上传的文件替换整本源文文件：保留位置与文件名；`sourceKind` 缺省时类型不变。确认协议同 `editSourceFile`。 */
export async function replaceSourceFile(
  projectName: string,
  filename: string,
  file: File,
  options: { sourceKind?: SourceKind; revision?: string | null } = {}
): Promise<SourceFileChangeResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (options.sourceKind) formData.append("source_kind", options.sourceKind);
  if (options.revision) formData.append("revision", options.revision);
  const url = `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/replace`;
  const response = await fetch(`${API_BASE}${url}`, withAuth(url, { method: "POST", body: formData }));
  await throwIfNotOk(response, i18n.t("errors:file_replace_failed"));
  return (await response.json()) as SourceFileChangeResponse;
}

/** 把整本源文文件上移或下移一位，其中的切出集整块跟着走。确认协议同 `editSourceFile`。 */
export async function moveSourceFile(
  projectName: string,
  filename: string,
  direction: "up" | "down",
  revision: string | null = null
): Promise<SourceFileChangeResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/move`,
    { method: "POST", body: JSON.stringify({ direction, revision }) }
  );
}

/** 按文件在 剧灵 之外的改动更新分集账本：以快照为旧文本重映射触及它的切出集。确认协议同 `editSourceFile`。 */
export async function acceptExternalSourceChange(
  projectName: string,
  filename: string,
  revision: string | null = null
): Promise<SourceFileChangeResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/accept-external`,
    { method: "POST", body: JSON.stringify({ revision }) }
  );
}

/** 删除整本源文文件：等同于删掉它的全部文字，再移出整本源文。确认协议同 `editSourceFile`。 */
export async function deleteWholeSourceFile(
  projectName: string,
  filename: string,
  revision: string | null = null
): Promise<SourceFileChangeResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/source-files/${encodeURIComponent(filename)}/delete`,
    { method: "POST", body: JSON.stringify({ revision }) }
  );
}

/**
 * 删除 source 文件
 */
export async function deleteSourceFile(
  projectName: string,
  filename: string
): Promise<SuccessResponse> {
  const url = `/projects/${encodeURIComponent(projectName)}/source/${encodeURIComponent(filename)}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, {
      method: "DELETE",
    })
  );
  await throwIfNotOk(response, i18n.t("errors:file_delete_failed"));
  return response.json() as Promise<SuccessResponse>;
}

/**
 * 删除角色参考音频样本（清空字段并移除文件）
 */
export async function deleteCharacterReferenceAudio(
  projectName: string,
  characterName: string
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/characters/${encodeURIComponent(characterName)}/reference-audio`,
    { method: "DELETE" }
  );
}
