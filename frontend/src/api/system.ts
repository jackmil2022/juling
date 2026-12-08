import type {
AutoBackendsResponse,
RecommendationChange,
RecommendationChangesResponse,
GetSystemConfigResponse,
GetSystemVersionResponse,
NarrationDefaultsResponse,
TtsModelCapabilitiesResponse,
PromptTemplateDetail,
PromptTemplateListResponse,
PromptTemplatePartial,
ModelCandidatesResponse,
OnboardingStatus,
SystemConfigPatch,
ApiKeyInfo,CreateApiKeyResponse
} from "@/types";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";


export async function getSystemConfig(options: { signal?: AbortSignal } = {}): Promise<GetSystemConfigResponse> {
  return requestJson("/system/config", { signal: options.signal });
}

/**
 * 任务类型桶下拉的候选数据源（docs/adr/0054）：默认层全量 + 每个桶按能力过滤后的模型列表。
 * 与 getSystemConfig 的 options 同口径（同样剔除 hidden 模型），过滤只加在桶层。
 */
export async function getModelCandidates(
  options: { signal?: AbortSignal } = {}
): Promise<ModelCandidatesResponse> {
  return requestJson("/system/config/model-candidates", { signal: options.signal });
}

/** 「自动选择」的实际模型：各用途在全部层留空时后端自动选中的模型，供应商配置变化后需重取。 */
export async function getAutoBackends(options: { signal?: AbortSignal } = {}): Promise<AutoBackendsResponse> {
  return requestJson("/system/config/auto-backends", { signal: options.signal });
}

/** 内置供应商的推荐模型与已知推荐不同的地方（docs/adr/0099）：在默认模型旁提示，由用户决定是否切换。 */
export async function getRecommendationChanges(
  options: { signal?: AbortSignal } = {},
): Promise<RecommendationChangesResponse> {
  return requestJson("/system/config/recommendation-changes", { signal: options.signal });
}

/**
 * 处理一条推荐变化：`apply` 为真时把推荐设为这个媒体类型的全局默认模型，否则保留当前设置；之后不再提示。
 * 推荐在提示之后又变了时 409。
 */
export async function acknowledgeRecommendation(change: RecommendationChange, apply: boolean): Promise<void> {
  await requestJson("/system/config/recommendation-changes/acknowledge", {
    method: "POST",
    body: JSON.stringify({ media_type: change.media_type, recommended: change.recommended, apply }),
  });
}

/** 新建 TTS 项目的预填值（全局默认的 TTS 模型、音色与语速）。 */
export async function getNarrationDefaults(
  options: { signal?: AbortSignal } = {},
): Promise<NarrationDefaultsResponse> {
  return requestJson("/system/narration-defaults", { signal: options.signal });
}

/** 所选 TTS 模型（provider/model）的能力：是否支持配音语速，以及它所用调用端点的音色表。 */
export async function getTtsModelCapabilities(
  backend: string,
  options: { signal?: AbortSignal } = {},
): Promise<TtsModelCapabilitiesResponse> {
  return requestJson(`/system/tts-model-capabilities?backend=${encodeURIComponent(backend)}`, {
    signal: options.signal,
  });
}

export async function getSystemVersion(): Promise<GetSystemVersionResponse> {
  return requestJson("/system/version");
}

export async function listPromptTemplates(
  options: { signal?: AbortSignal } = {}
): Promise<PromptTemplateListResponse> {
  return requestJson("/prompt-templates", { signal: options.signal });
}

/** 模版 id 自带 `/` 分层，逐段编码后保留分隔符。 */
export async function getPromptTemplate(
  templateId: string,
  options: { signal?: AbortSignal } = {}
): Promise<PromptTemplateDetail> {
  const path = templateId.split("/").map(encodeURIComponent).join("/");
  return requestJson(`/prompt-templates/${path}`, { signal: options.signal });
}

/** 片段名同样按 `/` 分层，编码方式与模版 id 一致。 */
export async function getPromptPartial(
  name: string,
  options: { signal?: AbortSignal } = {}
): Promise<PromptTemplatePartial> {
  const path = name.split("/").map(encodeURIComponent).join("/");
  return requestJson(`/prompt-templates/partials/${path}`, { signal: options.signal });
}

export async function getOnboardingStatus(
  options: { signal?: AbortSignal } = {}
): Promise<OnboardingStatus> {
  return requestJson("/onboarding/status", { signal: options.signal });
}

export async function markOnboardingSeen(): Promise<OnboardingStatus> {
  return requestJson("/onboarding/seen", { method: "POST" });
}

export async function downloadDiagnostics(): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(
    `${API_BASE}/system/logs/download`,
    withAuth("/system/logs/download", { method: "GET" }),
  );
  await throwIfNotOk(response, `HTTP ${response.status}`);
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^";]+)"?/);
  const filename = match?.[1] ?? "juling-diagnostics.zip";
  const blob = await response.blob();
  return { blob, filename };
}

export async function updateSystemConfig(
  patch: SystemConfigPatch,
): Promise<GetSystemConfigResponse> {
  return requestJson("/system/config", {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

/** 列出所有 API Key（不含完整 key）。 */
export async function listApiKeys(options: { signal?: AbortSignal } = {}): Promise<ApiKeyInfo[]> {
  return requestJson("/api-keys", { signal: options.signal });
}

/** 创建新 API Key，返回含完整 key 的响应（仅此一次）。 */
export async function createApiKey(name: string, expiresDays?: number): Promise<CreateApiKeyResponse> {
  return requestJson("/api-keys", {
    method: "POST",
    body: JSON.stringify({ name, expires_days: expiresDays ?? null }),
  });
}

/** 删除（吊销）指定 API Key。 */
export async function deleteApiKey(keyId: number): Promise<void> {
  return requestJson(`/api-keys/${keyId}`, { method: "DELETE" });
}
