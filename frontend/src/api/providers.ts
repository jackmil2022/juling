import type {
AssetLibraryAccount,
AssetLibraryAccountList,
AssetLibraryBindableCredential,
AssetLibraryBindingStatus,
AssetLibraryCredentialType,
CreateAssetLibraryAccountPayload,
NewImageTarget,
SavedObjectStorageConnection,
ObjectStorageCleanupResult,
ObjectStorageSettings,
ProviderAssetImportResult,
ProviderAssetLink,
ProviderAssetLinkPanel,
ProviderAssetPage,
SaveObjectStorageConnectionPayload,
UpdateAssetLibraryAccountPayload,ProviderInfo,
CatalogEntryHit,
CatalogSearchResponse,
NewCatalogEntry,
NewEntryHints,
MediaType,
ProviderConfigDetail,
ConnectivityCheckResult,
ProviderCredential,CustomProviderInfo,
CustomProviderCreateRequest,
CustomProviderFullUpdateRequest,
ProviderMultiplierInfo,
ProviderModelItem,
ProviderModelsResponse,
FetchProviderModelsResponse,
AddProviderModelRequest,
AddProviderModelResponse,
ProviderModelDetail,
ProviderModelReferences,
ProviderModelSettingsUpdate,
CatalogEntryKey,
DiscoverModelsResponse,
EndpointDescriptor,AnthropicDiscoverRequest,
AnthropicDiscoverResponse
} from "@/types";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";
import { encodePath } from "./paths";

/** 按名称与媒体类型搜索模型目录中的条目；名称留空列出全部。 */
export async function searchCatalogEntries(
  query: { q?: string; mediaType?: MediaType } = {},
  options: { signal?: AbortSignal } = {}
): Promise<CatalogSearchResponse> {
  const params = new URLSearchParams();
  if (query.q) params.set("q", query.q);
  if (query.mediaType) params.set("media_type", query.mediaType);
  const qs = params.toString();
  return requestJson(`/catalog/entries${qs ? `?${qs}` : ""}`, { signal: options.signal });
}

/** 手动填写新条目前的提示：目录里是否已有同名模型，以及视频模型按名字预设预填的可选时长。 */
export async function getNewEntryHints(
  query: { name: string; mediaType: MediaType },
  options: { signal?: AbortSignal } = {}
): Promise<NewEntryHints> {
  const params = new URLSearchParams({ name: query.name, media_type: query.mediaType });
  return requestJson(`/catalog/new-entry-hints?${params}`, { signal: options.signal });
}

/** 目录中找不到的模型，手动填写新建条目并立即写入；Sheet 里的「手动填写」随保存写入，不走这个接口。 */
export async function createCatalogEntry(entry: NewCatalogEntry): Promise<CatalogEntryHit> {
  return requestJson("/catalog/entries", { method: "POST", body: JSON.stringify(entry) });
}

/** 获取所有 provider 列表及状态。 */
export async function getProviders(
  options: { signal?: AbortSignal } = {}
): Promise<{ providers: ProviderInfo[] }> {
  return requestJson("/providers", { signal: options.signal });
}

/** 获取指定 provider 的配置详情（含字段列表）。 */
export async function getProviderConfig(
  id: string,
  options: { signal?: AbortSignal } = {}
): Promise<ProviderConfigDetail> {
  return requestJson(`/providers/${encodeURIComponent(id)}/config`, { signal: options.signal });
}

/** 更新指定 provider 的配置字段。 */
export async function patchProviderConfig(
  id: string,
  patch: Record<string, string | null>
): Promise<void> {
  return requestJson(`/providers/${encodeURIComponent(id)}/config`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

/** 读取供应商倍率。自定义供应商的 id 写作 `custom-<数据库 id>`。 */
export async function getProviderMultiplier(
  id: string,
  options: { signal?: AbortSignal } = {}
): Promise<ProviderMultiplierInfo> {
  return requestJson(`/providers/${encodeURIComponent(id)}/multiplier`, { signal: options.signal });
}

/** 设置供应商倍率；null 表示恢复默认值。只影响之后结算的调用。 */
export async function setProviderMultiplier(id: string, multiplier: number | null): Promise<ProviderMultiplierInfo> {
  return requestJson(`/providers/${encodeURIComponent(id)}/multiplier`, {
    method: "PUT",
    body: JSON.stringify({ multiplier }),
  });
}

/** 供应商的全部供应商模型，带启用状态、状态标记与价格摘要；内置与自定义供应商共用。 */
export async function listProviderModels(
  id: string,
  options: { signal?: AbortSignal } = {}
): Promise<ProviderModelsResponse> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models`, { signal: options.signal });
}

/** 获取模型：调用供应商的模型列表接口，返回全部模型与对应结果；已添加的模型由界面排除。 */
export async function discoverProviderModels(
  id: string,
  options: { signal?: AbortSignal } = {}
): Promise<FetchProviderModelsResponse> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models/discover`, {
    method: "POST",
    signal: options.signal,
  });
}

/** 按 ID 添加模型：内置供应商对上官方收录的模型即启用它，对不上的作为用户添加的模型。 */
export async function addProviderModel(id: string, body: AddProviderModelRequest): Promise<AddProviderModelResponse> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** 启用或停用一个供应商模型，立即生效；停用时同时取消默认。 */
export async function setProviderModelEnabled(id: string, modelId: string, enabled: boolean): Promise<ProviderModelItem> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models/enabled`, {
    method: "PUT",
    body: JSON.stringify({ model_id: modelId, enabled }),
  });
}

/** 读取单个供应商模型：列表行、供应商设置、对应条目与「这个供应商支持的参数」。 */
export async function getProviderModel(
  id: string,
  modelId: string,
  options: { signal?: AbortSignal } = {}
): Promise<ProviderModelDetail> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models/${encodePath(modelId)}`, {
    signal: options.signal,
  });
}

/** 保存供应商模型 Sheet 的供应商设置，返回保存后的 Sheet 内容。 */
export async function updateProviderModel(
  id: string,
  modelId: string,
  settings: ProviderModelSettingsUpdate
): Promise<ProviderModelDetail> {
  return requestJson(`/providers/${encodeURIComponent(id)}/models/${encodePath(modelId)}`, {
    method: "PATCH",
    body: JSON.stringify(settings),
  });
}

/** 恢复官方数据：丢弃模型信息的用户修改，所有使用这个模型的供应商一起生效，不能撤销。 */
export async function restoreCatalogEntry(key: CatalogEntryKey): Promise<void> {
  await requestJson("/catalog/entries/restore-official", { method: "POST", body: JSON.stringify(key) });
}

/** 从供应商移除用户负责的模型。 */
export async function removeProviderModel(id: string, modelId: string): Promise<void> {
  await requestJson(`/providers/${encodeURIComponent(id)}/models/${encodePath(modelId)}`, { method: "DELETE" });
}

/** 引用这个供应商模型的全局设置项与项目，移除前提示用。 */
export async function getProviderModelReferences(
  id: string,
  modelId: string,
  options: { signal?: AbortSignal } = {}
): Promise<ProviderModelReferences> {
  const params = new URLSearchParams({ model_id: modelId });
  return requestJson(`/providers/${encodeURIComponent(id)}/model-references?${params}`, { signal: options.signal });
}

/** 测试指定 provider 的连接。 */
export async function checkProviderConnectivity(id: string, credentialId?: number): Promise<ConnectivityCheckResult> {
  const params = credentialId != null ? `?credential_id=${credentialId}` : "";
  return requestJson(`/providers/${encodeURIComponent(id)}/test${params}`, {
    method: "POST",
  });
}

export async function getObjectStorageConnection(options: { signal?: AbortSignal } = {}): Promise<ObjectStorageSettings> {
  return requestJson("/object-storage/connection", { signal: options.signal });
}

export async function saveNewImageTarget(target: NewImageTarget): Promise<{ target: NewImageTarget }> {
  return requestJson("/object-storage/new-image-target", { method: "PUT", body: JSON.stringify({ target }) });
}

export async function saveObjectStorageConnection(data: SaveObjectStorageConnectionPayload): Promise<SavedObjectStorageConnection> {
  return requestJson("/object-storage/connection", { method: "PUT", body: JSON.stringify(data) });
}

export async function deleteObjectStorageConnection(deleteRemoteObjects = true): Promise<ObjectStorageCleanupResult> {
  return requestJson(`/object-storage/connection?delete_remote_objects=${deleteRemoteObjects}`, { method: "DELETE" });
}

export async function checkObjectStorageConnection(): Promise<{ success: boolean }> {
  return requestJson("/object-storage/connection/test", { method: "POST" });
}

export async function listAssetLibraryAccounts(options: { signal?: AbortSignal } = {}): Promise<AssetLibraryAccountList> {
  return requestJson("/asset-library/accounts", { signal: options.signal });
}

export async function createAssetLibraryAccount(data: CreateAssetLibraryAccountPayload): Promise<AssetLibraryAccount> {
  return requestJson("/asset-library/accounts", { method: "POST", body: JSON.stringify(data) });
}

export async function updateAssetLibraryAccount(
  accountId: number,
  data: UpdateAssetLibraryAccountPayload,
): Promise<AssetLibraryAccount> {
  return requestJson(`/asset-library/accounts/${accountId}`, { method: "PATCH", body: JSON.stringify(data) });
}

export async function deleteAssetLibraryAccount(accountId: number): Promise<void> {
  return requestJson(`/asset-library/accounts/${accountId}`, { method: "DELETE" });
}

export async function listAssetLibraryBindings(
  options: { signal?: AbortSignal } = {},
): Promise<{ credentials: AssetLibraryBindableCredential[] }> {
  return requestJson("/asset-library/bindings", { signal: options.signal });
}

/** 按推理凭证与账号的当前内容确认绑定；首次绑定、改绑与重新确认都走这里。 */
export async function confirmAssetLibraryBinding(
  credentialType: AssetLibraryCredentialType,
  credentialId: number,
  accountId: number,
): Promise<{ account_id: number; status: AssetLibraryBindingStatus }> {
  return requestJson(`/asset-library/bindings/${credentialType}/${credentialId}`, {
    method: "PUT",
    body: JSON.stringify({ account_id: accountId }),
  });
}

export async function deleteAssetLibraryBinding(credentialType: AssetLibraryCredentialType, credentialId: number): Promise<void> {
  return requestJson(`/asset-library/bindings/${credentialType}/${credentialId}`, { method: "DELETE" });
}

export async function listProviderAssets(
  accountId: number,
  params: { page: number; pageSize: number },
  options: { signal?: AbortSignal } = {},
): Promise<ProviderAssetPage> {
  const query = new URLSearchParams({ page: String(params.page), page_size: String(params.pageSize) });
  return requestJson(`/asset-library/accounts/${accountId}/assets?${query.toString()}`, { signal: options.signal });
}

/** 图片当前选中版本在各个素材库范围里的关联与入库状态。 */
export async function getProviderAssetLinks(
  projectName: string,
  resourceType: string,
  resourceId: string,
  options: { signal?: AbortSignal } = {},
): Promise<ProviderAssetLinkPanel> {
  const query = new URLSearchParams({ resource_type: resourceType, resource_id: resourceId });
  return requestJson(`/projects/${encodeURIComponent(projectName)}/provider-asset-links?${query.toString()}`, {
    signal: options.signal,
  });
}

/** 把图片当前选中的版本上传到素材库账号；立即返回入库任务，之后按状态轮询。 */
export async function uploadToProviderAssetLibrary(
  projectName: string,
  body: { resource_type: string; resource_id: string; account_id: number },
): Promise<ProviderAssetLink> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/provider-asset-links`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** 从素材库选择一张可用的图片：取回原图保存为新版本，并为这个版本建立关联。 */
export async function importProviderAsset(
  projectName: string,
  body: { resource_type: string; resource_id: string; account_id: number; asset_id: string },
): Promise<ProviderAssetImportResult> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/provider-asset-links/import`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** 解除关联：只解除当前关系，不删除 剧灵 图片或供应商素材。 */
export async function unlinkProviderAsset(projectName: string, linkId: number): Promise<void> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/provider-asset-links/${linkId}`, {
    method: "DELETE",
  });
}

export async function refreshProviderAssetLink(projectName: string, linkId: number): Promise<ProviderAssetLink> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/provider-asset-links/${linkId}/refresh`, {
    method: "POST",
  });
}

export async function listCredentials(providerId: string, options: { signal?: AbortSignal } = {}): Promise<{ credentials: ProviderCredential[] }> {
  return requestJson(`/providers/${encodeURIComponent(providerId)}/credentials`, { signal: options.signal });
}

export async function createCredential(
  providerId: string,
  data: { name: string; api_key?: string; base_url?: string; access_key?: string; secret_key?: string },
): Promise<ProviderCredential> {
  return requestJson(`/providers/${encodeURIComponent(providerId)}/credentials`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function updateCredential(
  providerId: string,
  credId: number,
  data: { name?: string; api_key?: string; base_url?: string; access_key?: string; secret_key?: string },
): Promise<void> {
  return requestJson(
    `/providers/${encodeURIComponent(providerId)}/credentials/${credId}`,
    { method: "PATCH", body: JSON.stringify(data) },
  );
}

export async function deleteCredential(providerId: string, credId: number): Promise<void> {
  return requestJson(
    `/providers/${encodeURIComponent(providerId)}/credentials/${credId}`,
    { method: "DELETE" },
  );
}

export async function activateCredential(providerId: string, credId: number): Promise<void> {
  return requestJson(
    `/providers/${encodeURIComponent(providerId)}/credentials/${credId}/activate`,
    { method: "POST" },
  );
}

export async function uploadVertexCredential(name: string, file: File): Promise<ProviderCredential> {
  const formData = new FormData();
  formData.append("file", file);
  const url = `/providers/gemini-vertex/credentials/upload?name=${encodeURIComponent(name)}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, { method: "POST", body: formData }),
  );
  await throwIfNotOk(response, i18n.t("errors:credential_upload_failed"));
  return response.json() as Promise<ProviderCredential>;
}

export async function listCustomProviders(
  options: { signal?: AbortSignal } = {}
): Promise<{ providers: CustomProviderInfo[] }> {
  return requestJson("/custom-providers", { signal: options.signal });
}

export async function listEndpointCatalog(): Promise<{ endpoints: EndpointDescriptor[] }> {
  return requestJson("/custom-providers/endpoints");
}

export async function createCustomProvider(data: CustomProviderCreateRequest): Promise<CustomProviderInfo> {
  return requestJson("/custom-providers", { method: "POST", body: JSON.stringify(data) });
}

export async function getCustomProvider(id: number, options: { signal?: AbortSignal } = {}): Promise<CustomProviderInfo> {
  return requestJson(`/custom-providers/${id}`, { signal: options.signal });
}

export async function updateCustomProvider(id: number, data: Partial<Omit<CustomProviderCreateRequest, "discovery_format" | "models" | "image_max_workers" | "video_max_workers" | "audio_max_workers">>): Promise<void> {
  return requestJson(`/custom-providers/${id}`, { method: "PATCH", body: JSON.stringify(data) });
}

export async function fullUpdateCustomProvider(id: number, data: CustomProviderFullUpdateRequest): Promise<CustomProviderInfo> {
  return requestJson(`/custom-providers/${id}`, { method: "PUT", body: JSON.stringify(data) });
}

export async function deleteCustomProvider(id: number): Promise<void> {
  return requestJson(`/custom-providers/${id}`, { method: "DELETE" });
}

export async function discoverModels(
  data: { discovery_format: string; base_url: string; api_key: string },
  options: { signal?: AbortSignal } = {}
): Promise<DiscoverModelsResponse> {
  return requestJson("/custom-providers/discover", {
    method: "POST",
    body: JSON.stringify(data),
    signal: options.signal,
  });
}

export async function checkCustomConnectivity(data: { discovery_format: string; base_url: string; extra_base_urls?: string[]; api_key: string }): Promise<{ success: boolean; message: string }> {
  return requestJson("/custom-providers/test", { method: "POST", body: JSON.stringify(data) });
}

export async function checkCustomConnectivityById(id: number): Promise<{ success: boolean; message: string }> {
  return requestJson(`/custom-providers/${id}/test`, { method: "POST" });
}

export async function discoverAnthropicModels(
  data: AnthropicDiscoverRequest,
  options: { signal?: AbortSignal } = {},
): Promise<AnthropicDiscoverResponse> {
  return requestJson("/custom-providers/discover-anthropic", {
    method: "POST",
    body: JSON.stringify(data),
    signal: options.signal,
  });
}
