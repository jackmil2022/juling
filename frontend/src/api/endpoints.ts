import type {
ComfyuiInferResponse,
ComfyuiMediaType,
CustomEndpointInfo,EndpointDefinition,
EndpointValidateResponse,
EndpointTestParameters,
EndpointTestCredentials,
EndpointTestAssets,
EndpointPreviewResponse,
EndpointStageReport,
EndpointTestStage,
TrialRunInfo,
TrialRunModelRef,CostEstimateResponse
} from "@/types";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";


function endpointTestRequest(
  body: unknown,
  assets: EndpointTestAssets = {},
  signal?: AbortSignal,
): RequestInit {
  const files = Object.entries(assets).flatMap(([source, items]) =>
    (items ?? []).map((file) => [source, file] as const),
  );
  if (files.length === 0) return { method: "POST", body: JSON.stringify(body), signal };
  const form = new FormData();
  form.append("payload", JSON.stringify(body));
  for (const [source, file] of files) form.append(source, file);
  return { method: "POST", headers: {}, body: form, signal };
}

// 导入导出零封套：请求体与导出文件都是 definition 原样 JSON，不加封套字段。
export async function listCustomEndpoints(
  options: { signal?: AbortSignal } = {},
): Promise<{ endpoints: CustomEndpointInfo[] }> {
  return requestJson("/custom-endpoints", { signal: options.signal });
}

export async function createCustomEndpoint(definition: unknown): Promise<CustomEndpointInfo> {
  return requestJson("/custom-endpoints", { method: "POST", body: JSON.stringify(definition) });
}

export async function updateCustomEndpoint(id: number, definition: unknown): Promise<CustomEndpointInfo> {
  return requestJson(`/custom-endpoints/${id}`, { method: "PUT", body: JSON.stringify(definition) });
}

export async function deleteCustomEndpoint(id: number): Promise<void> {
  return requestJson(`/custom-endpoints/${id}`, { method: "DELETE" });
}

/**
 * 无状态校验：保存、导入与诊断卡共用同一校验器，永远返回 200，判定在 body 里。
 * @param excludeId - 覆盖既有定义时排除自身，避免把自己判成重复血统。
 */
export async function validateCustomEndpoint(
  definition: unknown,
  options: { excludeId?: number; mediaType?: ComfyuiMediaType; signal?: AbortSignal } = {},
): Promise<EndpointValidateResponse> {
  const params = new URLSearchParams();
  if (options.excludeId !== undefined) params.set("exclude_id", String(options.excludeId));
  if (options.mediaType !== undefined) params.set("media_type", options.mediaType);
  const query = params.size === 0 ? "" : `?${params.toString()}`;
  return requestJson(`/custom-endpoints/validate${query}`, {
    method: "POST",
    body: JSON.stringify(definition),
    signal: options.signal,
  });
}

/**
 * 推断一份 workflow 的节点绑定候选；载荷带既有节点绑定时同时做重导入重匹配。
 *
 * 服务端不留状态：结果只用来渲染绑定编辑器，用户确认后才经创建或整份替换接口落盘
 * （`docs/adr/0082`）。`mediaType` 只在载荷是原始 API workflow 时生效——端点定义
 * 自己带着这一项。
 */
export async function inferComfyuiBindings(
  payload: unknown,
  options: { mediaType?: ComfyuiMediaType; signal?: AbortSignal } = {},
): Promise<ComfyuiInferResponse> {
  const query = options.mediaType === undefined ? "" : `?media_type=${options.mediaType}`;
  return requestJson(`/custom-endpoints/comfyui/infer${query}`, {
    method: "POST",
    body: JSON.stringify(payload),
    signal: options.signal,
  });
}

/** 内置声明式端点的定义原样 JSON，供「复制为我的」；Python 实现的内置端点 404。 */
export async function getBuiltinEndpointDefinition(key: string, options: { signal?: AbortSignal } = {}): Promise<EndpointDefinition> {
  return requestJson(`/custom-providers/endpoints/${encodeURIComponent(key)}/definition`, { signal: options.signal });
}

export async function previewEndpointRequest(
  body: {
    definition: unknown;
    parameters: EndpointTestParameters;
    credentials?: EndpointTestCredentials;
  },
  options: { signal?: AbortSignal; assets?: EndpointTestAssets } = {},
): Promise<EndpointPreviewResponse> {
  return requestJson(
    "/custom-endpoints/preview-request",
    endpointTestRequest(body, options.assets, options.signal),
  );
}

export async function checkEndpointResponse(
  body: { definition: unknown; stage: EndpointTestStage; response_body: unknown },
  options: { signal?: AbortSignal } = {},
): Promise<EndpointStageReport> {
  return requestJson("/custom-endpoints/check-response", {
    method: "POST",
    body: JSON.stringify(body),
    signal: options.signal,
  });
}

/** 测试连接：真实调用一次生成，产生费用。definition 与 model_ref 互斥且必居其一。 */
export async function createTrialRun(body: {
  definition?: unknown;
  model_ref?: TrialRunModelRef;
  parameters: EndpointTestParameters;
  credentials?: EndpointTestCredentials;
}, assets: EndpointTestAssets = {}): Promise<TrialRunInfo> {
  return requestJson("/custom-endpoints/trial-runs", endpointTestRequest(body, assets));
}

export async function getTrialRun(
  runId: string,
  options: { signal?: AbortSignal } = {},
): Promise<TrialRunInfo> {
  return requestJson(`/custom-endpoints/trial-runs/${encodeURIComponent(runId)}`, {
    signal: options.signal,
  });
}

export async function getTrialRunArtifact(
  runId: string,
  options: { signal?: AbortSignal } = {},
): Promise<Blob> {
  const endpoint = `/custom-endpoints/trial-runs/${encodeURIComponent(runId)}/artifact`;
  const response = await fetch(`${API_BASE}${endpoint}`, withAuth(endpoint, { signal: options.signal }));
  await throwIfNotOk(response, `HTTP ${response.status}`);
  return response.blob();
}

export async function cancelTrialRun(runId: string): Promise<void> {
  return requestJson(`/custom-endpoints/trial-runs/${encodeURIComponent(runId)}/cancel`, {
    method: "POST",
  });
}

/**
 * 获取项目费用估算。
 * @param projectName - 项目名称
 */
export async function getCostEstimate(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<CostEstimateResponse> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/cost-estimate`, {
    signal: options.signal,
  });
}
