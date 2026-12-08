import type {
ReferenceUnitCapability,
ReferenceUnitCapabilityMap,
ReferenceVideoUnit,ReferenceDurationPrecheck,
ReferenceGenerationRequestOptions,
ReferenceBatchAdmission,
ReferenceBatchGenerateRequest,
ReferenceBatchPreview,
ScriptPreview,
ReferenceUnitPromptPreview
} from "@/types";
import {
requestJson
} from "./client";


/** List video units for an episode on the reference-to-video path. */
export async function listReferenceVideoUnits(
  projectName: string,
  episode: number,
): Promise<{ units: ReferenceVideoUnit[]; unit_capabilities: ReferenceUnitCapabilityMap }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units`,
  );
}

/** Create a new video unit on the reference-to-video path. */
export async function addReferenceVideoUnit(
  projectName: string,
  episode: number,
  payload: {
    prompt: string;
    duration_seconds?: number;
    note?: string | null;
    /** 插在这个单元之后；缺省时追加到末尾。 */
    after_unit_id?: string;
  },
): Promise<{ unit: ReferenceVideoUnit; unit_capability: ReferenceUnitCapability }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

/** Patch body/duration/note on an existing unit. */
export async function patchReferenceVideoUnit(
  projectName: string,
  episode: number,
  unitId: string,
  patch: {
    prompt?: string;
    duration_seconds?: number;
    note?: string | null;
  },
): Promise<{ unit: ReferenceVideoUnit; unit_capability: ReferenceUnitCapability }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}`,
    { method: "PATCH", body: JSON.stringify(patch) },
  );
}

/** Delete a unit. Returns void on 204. */
export async function deleteReferenceVideoUnit(
  projectName: string,
  episode: number,
  unitId: string,
): Promise<void> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}`,
    { method: "DELETE" },
  );
}

/** 把单元 `unitId` 移到 `afterUnitId` 之后（`null` 移到最前），返回移动后的单元列表。 */
export async function moveReferenceVideoUnit(
  projectName: string,
  episode: number,
  unitId: string,
  afterUnitId: string | null,
): Promise<{ units: ReferenceVideoUnit[] }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}/move`,
    { method: "POST", body: JSON.stringify({ after_unit_id: afterUnitId }) },
  );
}

/**
 * 入队前的时长取档预检：申请秒数与请求时长基准不一致时需先向用户确认。
 *
 * 预检按请求时的项目、剧本与资产状态解析；worker 启动时重新投影当前状态。
 */
export async function precheckReferenceVideoDuration(
  projectName: string,
  episode: number,
  unitId: string,
  options?: { signal?: AbortSignal },
): Promise<ReferenceDurationPrecheck> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}/duration-precheck`,
    { signal: options?.signal },
  );
}

/**
 * 视频单元正文的读时派生预览：utterances + 降级可见性提示。
 *
 * 只读、不落盘——正文是唯一真相。提示文本由后端按请求语言渲染（含依赖项目当前
 * 视频模型能力的声音相关几条），前端不二次翻译。
 */
export async function previewReferenceScript(
  projectName: string,
  episode: number,
  prompt: string,
  options?: { signal?: AbortSignal },
): Promise<ScriptPreview> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/script-preview`,
    { method: "POST", body: JSON.stringify({ prompt }), signal: options?.signal },
  );
}

export async function previewReferenceUnitPrompt(
  projectName: string,
  episode: number,
  unitId: string,
  prompt: string,
  options?: { signal?: AbortSignal },
): Promise<ReferenceUnitPromptPreview> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}/prompt-preview`,
    { method: "POST", body: JSON.stringify({ prompt }), signal: options?.signal },
  );
}

/**
 * Enqueue generation; returns 202 with task_id.
 * @enqueue
 */
export async function generateReferenceVideoUnit(
  projectName: string,
  episode: number,
  unitId: string,
  options: ReferenceGenerationRequestOptions = {},
): Promise<{ task_id: string; deduped: boolean }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/${encodeURIComponent(unitId)}/generate`,
    { method: "POST", body: JSON.stringify(options) },
  );
}

/** 批量生成的准入预览：与提交同一份结论与预估费用，不建任务，供确认框列名单。 */
export async function previewReferenceVideoBatch(
  projectName: string,
  episode: number,
  payload: ReferenceBatchGenerateRequest,
  options: { signal?: AbortSignal } = {},
): Promise<ReferenceBatchPreview> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/generate-batch/preview`,
    { method: "POST", body: JSON.stringify(payload), signal: options.signal },
  );
}

/**
 * 批量生成的全有或全无准入：一次请求评估全部目标单元。
 *
 * 恒返回 200——`decision` 携带结局，只有 `admitted` 建了任务；
 * `confirmation_required` 与 `blocked` 一个任务也没建，须按结论再决定下一步。
 * @enqueue
 */
export async function generateReferenceVideoBatch(
  projectName: string,
  episode: number,
  payload: ReferenceBatchGenerateRequest,
): Promise<ReferenceBatchAdmission> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/reference-videos/episodes/${episode}/units/generate-batch`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}
