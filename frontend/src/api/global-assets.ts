import type { Asset,AssetType,AssetCreatePayload,AssetListPage,AssetUpdatePayload } from "@/types/asset";
import i18n from "@/i18n";
import {
API_BASE,
handleUnauthorized,requestJson,withAuth
} from "./client";


export async function listAssets(
  params: { type?: AssetType; q?: string; limit?: number; offset?: number } = {},
  options: RequestInit = {},
) {
  const usp = new URLSearchParams();
  if (params.type) usp.set("type", params.type);
  if (params.q) usp.set("q", params.q);
  if (params.limit) usp.set("limit", String(params.limit));
  if (params.offset) usp.set("offset", String(params.offset));
  return requestJson<AssetListPage>(`/assets?${usp.toString()}`, options);
}

export async function getAsset(id: string) {
  return requestJson<{ asset: Asset }>(`/assets/${encodeURIComponent(id)}`);
}

export async function createAsset(payload: AssetCreatePayload & { image?: File }) {
  const form = new FormData();
  form.append("type", payload.type);
  form.append("name", payload.name);
  form.append("description", payload.description ?? "");
  form.append("voice_style", payload.voice_style ?? "");
  if (payload.image) form.append("image", payload.image);
  const endpoint = "/assets";
  const url = `${API_BASE}${endpoint}`;
  const response = await fetch(url, withAuth(endpoint, { method: "POST", body: form }));
  if (!response.ok) {
    handleUnauthorized(response);
    const error = (await response.json().catch(() => ({ detail: response.statusText }))) as {
      detail?: string;
    };
    throw new Error(typeof error.detail === "string" ? error.detail : i18n.t("errors:request_failed"));
  }
  return response.json() as Promise<{ asset: Asset }>;
}

export async function updateAsset(id: string, patch: AssetUpdatePayload) {
  return requestJson<{ asset: Asset }>(`/assets/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function replaceAssetImage(id: string, image: File) {
  const form = new FormData();
  form.append("image", image);
  const endpoint = `/assets/${encodeURIComponent(id)}/image`;
  const url = `${API_BASE}${endpoint}`;
  const response = await fetch(url, withAuth(endpoint, { method: "POST", body: form }));
  if (!response.ok) {
    handleUnauthorized(response);
    const error = (await response.json().catch(() => ({ detail: response.statusText }))) as {
      detail?: string;
    };
    throw new Error(typeof error.detail === "string" ? error.detail : i18n.t("errors:request_failed"));
  }
  return response.json() as Promise<{ asset: Asset }>;
}

export async function deleteAsset(id: string): Promise<void> {
  return requestJson(`/assets/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export async function addAssetFromProject(payload: {
  project_name: string;
  resource_type: AssetType;
  resource_id: string;
  override_name?: string;
  overwrite?: boolean;
}) {
  return requestJson<{ asset: Asset }>(`/assets/from-project`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function applyAssetsToProject(payload: {
  asset_ids: string[];
  target_project: string;
  conflict_policy: "skip" | "overwrite" | "rename";
}) {
  return requestJson<{
    succeeded: Array<{ id: string; name: string }>;
    skipped: Array<{ id: string; name: string }>;
    failed: Array<{ id: string; reason: string }>;
  }>(`/assets/apply-to-project`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getGlobalAssetUrl(path: string | null, fp?: string | null): string | null {
  if (!path) return null;
  const parts = path.split("/");
  if (parts.length < 3 || parts[0] !== "global_assets") return null;
  const type = parts[1];
  const filename = parts.slice(2).join("/");
  const qs = fp ? `?fp=${encodeURIComponent(fp)}` : "";
  return `${API_BASE}/global-assets/${type}/${filename}${qs}`;
}
