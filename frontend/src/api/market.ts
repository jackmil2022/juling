import type {
CustomEndpointInfo,
MarketEntryAggregate,
MarketSubmission,
MarketSubmissionDiagnostic,
MarketSubmissionDraft,
MarketEntryListResponse,
MarketEntryDetail,
MarketEntryInstallation,
OfficialServiceState,
MarketSourceInfo,
MarketSourceListResponse
} from "@/types";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";


export async function listMarketSources(
  options: { signal?: AbortSignal } = {},
): Promise<MarketSourceListResponse> {
  return requestJson("/market/sources", { signal: options.signal });
}

/** 添加即抓取一次；地址不被接受、已添加或抓取失败时抛错，不落库。 */
export async function addMarketSource(body: {
  address: string;
  display_name?: string;
}): Promise<MarketSourceInfo> {
  return requestJson("/market/sources", { method: "POST", body: JSON.stringify(body) });
}

export async function updateMarketSource(
  id: number,
  patch: { display_name?: string; is_enabled?: boolean },
): Promise<MarketSourceInfo> {
  return requestJson(`/market/sources/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
}

/** 官方市场源返回 409。 */
export async function deleteMarketSource(id: number): Promise<void> {
  return requestJson(`/market/sources/${id}`, { method: "DELETE" });
}

/** ids 须是全部市场源 id 的全排列。 */
export async function reorderMarketSources(ids: number[]): Promise<MarketSourceListResponse> {
  return requestJson("/market/sources/order", { method: "PUT", body: JSON.stringify({ ids }) });
}

/** 刷新失败不抛错：结果落在返回行的 status / last_error 上。 */
export async function refreshMarketSource(id: number): Promise<MarketSourceInfo> {
  return requestJson(`/market/sources/${id}/refresh`, { method: "POST" });
}

/**
 * 刷新全部启用源，逐源返回刷新过的行。
 * @param staleOnly - 打开市场页时的自动刷新：只刷距上次成功刷新超过 1 小时的源。
 */
export async function refreshMarketSources(
  options: { staleOnly?: boolean; signal?: AbortSignal } = {},
): Promise<MarketSourceListResponse> {
  const query = options.staleOnly ? "?stale_only=true" : "";
  return requestJson(`/market/refresh${query}`, { method: "POST", signal: options.signal });
}

/** 所有启用源缓存快照里的条目，按源顺序、源内按名称排列；只读快照，不触发抓取。 */
export async function listMarketEntries(
  options: { type?: string; signal?: AbortSignal } = {},
): Promise<MarketEntryListResponse> {
  const query = new URLSearchParams({ type: options.type ?? "endpoint" });
  return requestJson(`/market/entries?${query}`, { signal: options.signal });
}

export async function getMarketEntry(sourceId: number, slug: string, options: { signal?: AbortSignal } = {}): Promise<MarketEntryDetail> {
  return requestJson(`/market/sources/${sourceId}/entries/${encodeURIComponent(slug)}`, options);
}

export async function getMarketEntryDefinition(sourceId: number, slug: string, options: { signal?: AbortSignal } = {}): Promise<{ definition: unknown; entry_matches_definition: boolean; definition_digest: string | null }> {
  return requestJson(`/market/sources/${sourceId}/entries/${encodeURIComponent(slug)}/definition`, options);
}

/** `definitionDigest` 取自确认页加载的定义；服务端重新抓取后内容不同即 409 拒装。 */
export async function installMarketEntry(sourceId: number, slug: string, definitionDigest: string, overwriteEndpointId?: number): Promise<{ endpoint: CustomEndpointInfo; installation: MarketEntryInstallation }> {
  return requestJson(`/market/sources/${sourceId}/entries/${encodeURIComponent(slug)}/install`, {
    method: "POST", body: JSON.stringify({ definition_digest: definitionDigest, overwrite_endpoint_id: overwriteEndpointId }),
  });
}

/**
 * 经后端代理取条目 icon。接口走会话鉴权，`<img>` 带不上凭证，故取回 Blob；
 * 地址带上条目版本，条目升版即绕过浏览器缓存。
 */
export async function getMarketEntryIcon(
  sourceId: number,
  slug: string,
  version: string,
  options: { signal?: AbortSignal } = {},
): Promise<Blob> {
  const url = `/market/sources/${sourceId}/entries/${encodeURIComponent(slug)}/icon?v=${encodeURIComponent(version)}`;
  const response = await fetch(`${API_BASE}${url}`, withAuth(url, { signal: options.signal }));
  await throwIfNotOk(response, i18n.t("errors:market_icon_load_failed"));
  return response.blob();
}

// 前端只与本地服务端通信；官方服务的调用全部由本地服务端代理，关闭时本地服务端零出站。
export async function getOfficialService(options: { signal?: AbortSignal } = {}): Promise<OfficialServiceState> {
  return requestJson("/official-service", { signal: options.signal });
}

export async function updateOfficialService(patch: {
  enabled?: boolean;
  notice_seen?: boolean;
}): Promise<OfficialServiceState> {
  return requestJson("/official-service", { method: "PATCH", body: JSON.stringify(patch) });
}

/** 删除实例标识；下次请求官方服务时生成新的。 */
export async function resetOfficialInstanceId(): Promise<OfficialServiceState> {
  return requestJson("/official-service/instance-id/reset", { method: "POST" });
}

/** 启用的官方市场源条目的安装量与评分；官方服务关闭或取不回时抛错。 */
export async function listMarketEntryAggregates(
  options: { signal?: AbortSignal } = {},
): Promise<{ items: MarketEntryAggregate[] }> {
  return requestJson("/market/entries/aggregates?type=endpoint", { signal: options.signal });
}

/** 1–5 星；官方服务没有本实例的安装记录时抛出 409。 */
export async function rateMarketEntry(sourceId: number, slug: string, stars: number): Promise<void> {
  return requestJson(`/market/sources/${sourceId}/entries/${encodeURIComponent(slug)}/rating`, {
    method: "PUT",
    body: JSON.stringify({ stars }),
  });
}

/** 与官方服务预检同口径的本地校验，不出站；只报错误。 */
export async function checkMarketSubmission(
  draft: MarketSubmissionDraft,
  options: { signal?: AbortSignal } = {},
): Promise<{ diagnostics: MarketSubmissionDiagnostic[] }> {
  return requestJson("/market/submissions/check", {
    method: "POST",
    body: JSON.stringify(draft),
    signal: options.signal,
  });
}

/** 把端点已保存的定义分享到官方市场；PR 未合并时再次提交进入同一 PR。 */
export async function createMarketSubmission(
  draft: MarketSubmissionDraft & { github_username: string | null },
): Promise<MarketSubmission> {
  return requestJson("/market/submissions", { method: "POST", body: JSON.stringify(draft) });
}

/** 本地记录的分享提交，调用时向官方服务刷新一次状态；官方服务关闭时抛出 409。 */
export async function listMarketSubmissions(
  options: { signal?: AbortSignal } = {},
): Promise<{ submissions: MarketSubmission[] }> {
  return requestJson("/market/submissions", { signal: options.signal });
}
