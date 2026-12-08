import type {
UsageAgentSessionDetail,
UsageAgentSessionPage,
UsageRecordDetail,
UsageRecordPage,
UsageSummary
} from "@/types";
import {
requestJson
} from "./client";
import type {
UsageRecordsQuery,
UsageSessionsQuery,
UsageSummaryQuery
} from "./types";


/**
 * 获取使用记录的一页（keyset 分页，按 started_at 倒序）。
 * 有任务代表的 pending 调用由服务端排除，不会出现在结果里。
 */
export async function getUsageRecords(
  query: UsageRecordsQuery = {},
  options: { signal?: AbortSignal } = {}
): Promise<UsageRecordPage> {
  const params = new URLSearchParams();
  // 端点试跑记录的 project_name 是空串，不能按真值判断。
  if (query.projectName !== undefined) params.append("project_name", query.projectName);
  if (query.providers?.length) params.append("provider", query.providers.join(","));
  if (query.models?.length) params.append("model", query.models.join(","));
  if (query.mediaTypes?.length) params.append("media_type", query.mediaTypes.join(","));
  if (query.statuses?.length) params.append("status", query.statuses.join(","));
  if (query.segmentIds?.length) params.append("segment_id", query.segmentIds.join(","));
  if (query.since) params.append("since", query.since);
  if (query.until) params.append("until", query.until);
  if (query.limit !== undefined) params.append("limit", String(query.limit));
  if (query.cursor) params.append("cursor", query.cursor);
  if (query.view) params.append("view", query.view);
  const search = params.toString();
  return requestJson(`/usage/records${search ? "?" + search : ""}`, {
    signal: options.signal,
  });
}

/**
 * 获取 Agent 会话列表的一页（keyset 分页）：按 session_id 聚合，每个会话一行，
 * 按最近一轮的时间倒序。
 */
export async function getUsageSessions(
  query: UsageSessionsQuery = {},
  options: { signal?: AbortSignal } = {}
): Promise<UsageAgentSessionPage> {
  const params = new URLSearchParams();
  if (query.projectName !== undefined) params.append("project_name", query.projectName);
  if (query.providers?.length) params.append("provider", query.providers.join(","));
  if (query.models?.length) params.append("model", query.models.join(","));
  if (query.since) params.append("since", query.since);
  if (query.until) params.append("until", query.until);
  if (query.limit !== undefined) params.append("limit", String(query.limit));
  if (query.cursor) params.append("cursor", query.cursor);
  const search = params.toString();
  return requestJson(`/usage/sessions${search ? "?" + search : ""}`, {
    signal: options.signal,
  });
}

/** 获取一个 Agent 会话的明细：按时间每条记录一行。 */
export async function getUsageSession(
  sessionId: string,
  options: { signal?: AbortSignal } = {}
): Promise<UsageAgentSessionDetail> {
  return requestJson(`/usage/sessions/${encodeURIComponent(sessionId)}`, {
    signal: options.signal,
  });
}

/** 获取单条使用记录的详情（比列表多 prompt、inputs、供应商原始响应）。 */
export async function getUsageRecord(
  recordId: number,
  options: { signal?: AbortSignal } = {}
): Promise<UsageRecordDetail> {
  return requestJson(`/usage/records/${recordId}`, { signal: options.signal });
}

/** 一次取回总览所需的全部聚合：KPI、日桶趋势、三维构成、需要关注与筛选候选值。 */
export async function getUsageSummary(
  query: UsageSummaryQuery = {},
  options: { signal?: AbortSignal } = {}
): Promise<UsageSummary> {
  const params = new URLSearchParams();
  if (query.projectName !== undefined) params.append("project_name", query.projectName);
  if (query.provider) params.append("provider", query.provider);
  if (query.model) params.append("model", query.model);
  if (query.mediaType) params.append("media_type", query.mediaType);
  if (query.since) params.append("since", query.since);
  if (query.until) params.append("until", query.until);
  if (query.tz) params.append("tz", query.tz);
  if (query.view) params.append("view", query.view);
  const search = params.toString();
  return requestJson(`/usage/summary${search ? "?" + search : ""}`, {
    signal: options.signal,
  });
}
