import type {
CharacterDerivativeStatus
} from "@/types";
import type {
AssetRegenerationImpact,
AssetSheetBatchPreview,
AssetSheetBatchScope,
AssetSheetBatchSubmitted,
AssetSheetStatusRow,
AssetSheetType,
} from "@/types/asset-sheet";
import type {
StoryboardBatchKind,
StoryboardBatchPreview,
StoryboardBatchSubmitted,
} from "@/types/storyboard-batch";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";
import type {
AssetCreateResult,
AssetDeletionPreview,
AssetMergeResult,
AssetRenameResult,MergeableAssetType,
ProjectAssetType,ShotUploadResult,
SuccessResponse
} from "./types";
import { postFileUpload } from "./upload";

/** asset_type → REST 路径段（与后端 spec.subdir 对齐）。 */
export const ASSET_TYPE_PATH: Record<ProjectAssetType, string> = {
  character: "characters",
  scene: "scenes",
  prop: "props",
  product: "products",
};

/** 角色衍生资产图在版本与图片编辑端点上的资源类型名（与后端 `backend/lib/project/resource_paths` 一致）。 */
export const CHARACTER_DERIVATIVE_RESOURCE_TYPE = "character_derivatives";

/** 衍生的复合资源 id：本体名与衍生名各占一段，与后端的落盘、队列与版本口径一致。 */
export function derivativeResourceId(characterName: string, derivativeName: string): string {
  return `${characterName}/${derivativeName}`;
}

/** 角色衍生子资源的路径前缀；衍生挂在角色条目下，两段名字各自编码。 */
function derivativesPath(projectName: string, charName: string): string {
  return `/projects/${encodeURIComponent(projectName)}/characters/${encodeURIComponent(charName)}/derivatives`;
}

export async function addCharacter(
  projectName: string,
  name: string,
  description: string,
  voiceStyle: string = ""
): Promise<AssetCreateResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/characters`,
    {
      method: "POST",
      body: JSON.stringify({
        name,
        description,
        voice_style: voiceStyle,
      }),
    }
  );
}

export async function updateCharacter(
  projectName: string,
  charName: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/characters/${encodeURIComponent(charName)}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

/**
 * 衍生是挂在角色下的子身份（换装、变身、易容），名字只在该角色内唯一，脚本中写作
 * `@[角色/衍生]`。以下四个方法只做登记；资产图的读取、生成与上传见本节末尾三个方法，版本与
 * 图片编辑复用通用端点（资源类型 `character_derivatives` / `character_derivative`）。
 */
export async function addCharacterDerivative(
  projectName: string,
  charName: string,
  name: string,
  description: string
): Promise<SuccessResponse> {
  return requestJson(
    derivativesPath(projectName, charName),
    {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }
  );
}

export async function updateCharacterDerivative(
  projectName: string,
  charName: string,
  derivativeName: string,
  description: string
): Promise<SuccessResponse> {
  return requestJson(
    `${derivativesPath(projectName, charName)}/${encodeURIComponent(derivativeName)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ description }),
    }
  );
}

export async function renameCharacterDerivative(
  projectName: string,
  charName: string,
  derivativeName: string,
  newName: string
): Promise<SuccessResponse> {
  return requestJson(
    `${derivativesPath(projectName, charName)}/${encodeURIComponent(derivativeName)}/rename`,
    {
      method: "POST",
      body: JSON.stringify({ new_name: newName }),
    }
  );
}

export async function deleteCharacterDerivative(
  projectName: string,
  charName: string,
  derivativeName: string
): Promise<SuccessResponse> {
  return requestJson(
    `${derivativesPath(projectName, charName)}/${encodeURIComponent(derivativeName)}`,
    {
      method: "DELETE",
    }
  );
}

/**
 * 读该角色名下每个衍生的资产图与过期标记。过期是产物清单与规范状态的一次比对（要读文件、
 * 算指纹），不随项目数据下发，故单独按需取。
 */
export async function getCharacterDerivativeSheets(
  projectName: string,
  charName: string,
  options?: { signal?: AbortSignal }
): Promise<{ success: boolean; derivatives: Record<string, CharacterDerivativeStatus> }> {
  return requestJson(derivativesPath(projectName, charName), { signal: options?.signal });
}

/**
 * 提交一次衍生资产图生成。指令由衍生自己的外观变化描述加固定守卫构成，请求体没有 prompt。
 * @enqueue
 */
export async function generateCharacterDerivative(
  projectName: string,
  charName: string,
  derivativeName: string
): Promise<{ success: boolean; task_id: string; deduped: boolean; message: string }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/character/${encodeURIComponent(charName)}/derivatives/${encodeURIComponent(derivativeName)}`,
    { method: "POST" }
  );
}

/**
 * 上传一张图替换衍生资产图，成为该衍生的当前版本并进入版本历史。上传的图是成品：
 * 不需要本体资产图，本体资产图重生成或改外观变化都不让它过期。
 */
export async function uploadCharacterDerivativeSheet(
  projectName: string,
  charName: string,
  derivativeName: string,
  file: File
): Promise<ShotUploadResult> {
  return postFileUpload<ShotUploadResult>(
    `${derivativesPath(projectName, charName)}/${encodeURIComponent(derivativeName)}/upload`,
    file
  );
}

/** 项目里每张资产图（含衍生）按产物清单判定的状态与是否缺描述。 */
export async function getAssetSheetStatus(
  projectName: string,
  options?: { signal?: AbortSignal }
): Promise<{ assets: AssetSheetStatusRow[] }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/asset-sheets/status`, {
    signal: options?.signal,
  });
}

/** 规划一批但不建任务：要生成的名单、跳过项与能算出时的预估费用。 */
export async function previewAssetSheetBatch(
  projectName: string,
  scope: AssetSheetBatchScope,
  options?: { signal?: AbortSignal }
): Promise<AssetSheetBatchPreview> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/asset-sheets/batch/preview`, {
    method: "POST",
    body: JSON.stringify(scope),
    signal: options?.signal,
  });
}

/**
 * 提交一批，立即返回成员任务；整批终态由调用方按任务跟踪。
 * @enqueue
 */
export async function submitAssetSheetBatch(
  projectName: string,
  scope: AssetSheetBatchScope
): Promise<AssetSheetBatchSubmitted> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/asset-sheets/batch`, {
    method: "POST",
    body: JSON.stringify(scope),
  });
}

/** 规划一集的参考图或分镜视频批量但不建任务：名单、跳过项与能算出时的预估费用。 */
export async function previewStoryboardBatch(
  projectName: string,
  episode: number,
  kind: StoryboardBatchKind,
  options: { signal?: AbortSignal } = {}
): Promise<StoryboardBatchPreview> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/${kind}/batch/preview`,
    { method: "POST", signal: options.signal }
  );
}

/**
 * 提交一集的参考图或分镜视频批量；分镜视频整批准入未通过时不建任务，返回结论。
 * @enqueue
 */
export async function submitStoryboardBatch(
  projectName: string,
  episode: number,
  kind: StoryboardBatchKind
): Promise<StoryboardBatchSubmitted> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/${kind}/batch`, {
    method: "POST",
  });
}

/** 重生这张资产图会让多少件现行产物转为过期。 */
export async function getAssetRegenerationImpact(
  projectName: string,
  assetType: AssetSheetType,
  name: string,
  derivativeName?: string,
  options?: { signal?: AbortSignal },
): Promise<AssetRegenerationImpact> {
  const query = derivativeName ? `?${new URLSearchParams({ derivative_name: derivativeName })}` : "";
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/asset-sheets/${assetType}/${encodeURIComponent(name)}/regeneration-impact${query}`,
    { signal: options?.signal },
  );
}

export async function addProjectScene(
  projectName: string,
  name: string,
  description: string
): Promise<AssetCreateResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/scenes`,
    {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }
  );
}

export async function updateProjectScene(
  projectName: string,
  sceneName: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/scenes/${encodeURIComponent(sceneName)}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

export async function addProjectProp(
  projectName: string,
  name: string,
  description: string
): Promise<AssetCreateResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/props`,
    {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }
  );
}

export async function updateProjectProp(
  projectName: string,
  propName: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/props/${encodeURIComponent(propName)}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

export async function addProjectProduct(
  projectName: string,
  name: string,
  description: string,
  brand?: string,
  sellingPoints?: string[]
): Promise<AssetCreateResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/products`,
    {
      method: "POST",
      body: JSON.stringify({
        name,
        description,
        ...(brand ? { brand } : {}),
        ...(sellingPoints?.length ? { selling_points: sellingPoints } : {}),
      }),
    }
  );
}

export async function updateProjectProduct(
  projectName: string,
  productName: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/products/${encodeURIComponent(productName)}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

export async function removeProductReferenceImage(
  projectName: string,
  productName: string,
  path: string
): Promise<SuccessResponse> {
  const params = new URLSearchParams({ path });
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/products/${encodeURIComponent(productName)}/reference-images?${params}`,
    { method: "DELETE" }
  );
}

/**
 * 级联重命名项目内资产。`dryRun: true` 只返回影响预览（将更新的集数/引用处数/文件数），
 * 预览与执行共用后端同一套扫描逻辑，确认框数字与实际执行一致。
 */
export async function renameProjectAsset(
  projectName: string,
  assetType: ProjectAssetType,
  name: string,
  newName: string,
  options: { dryRun?: boolean; signal?: AbortSignal } = {}
): Promise<AssetRenameResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/${ASSET_TYPE_PATH[assetType]}/${encodeURIComponent(name)}/rename`,
    {
      method: "POST",
      body: JSON.stringify({ new_name: newName, dry_run: options.dryRun ?? false }),
      signal: options.signal,
    }
  );
}

/**
 * 把项目内资产并入同类型的 `target`（只开放角色、场景、道具）。`dryRun: true` 只返回按集列出的
 * 影响预览，预览与执行共用后端同一次扫描，确认框数字与实际执行一致。
 */
export async function mergeProjectAsset(
  projectName: string,
  assetType: MergeableAssetType,
  name: string,
  target: string,
  options: { asDerivative?: boolean; dryRun?: boolean; signal?: AbortSignal } = {}
): Promise<AssetMergeResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/${ASSET_TYPE_PATH[assetType]}/${encodeURIComponent(name)}/merge`,
    {
      method: "POST",
      body: JSON.stringify({
        target,
        as_derivative: options.asDerivative ?? false,
        dry_run: options.dryRun ?? false,
      }),
      signal: options.signal,
    }
  );
}

/**
 * 删除项目内资产前的引用预览：脚本与草稿里有多少处引用会在删除后悬空，按集列出。只读，
 * 与重命名同一套扫描。删除本身不改写这些引用，也不因有引用而拒绝。
 */
export async function previewProjectAssetDeletion(
  projectName: string,
  assetType: ProjectAssetType,
  name: string,
  options: { signal?: AbortSignal } = {}
): Promise<AssetDeletionPreview> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/${ASSET_TYPE_PATH[assetType]}/${encodeURIComponent(name)}?dry_run=true`,
    { method: "DELETE", signal: options.signal }
  );
}

export async function deleteProjectAsset(
  projectName: string,
  assetType: ProjectAssetType,
  name: string
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/${ASSET_TYPE_PATH[assetType]}/${encodeURIComponent(name)}`,
    { method: "DELETE" }
  );
}

/**
 * 上传风格参考图
 * @param projectName - 项目名称
 * @param file - 图片文件
 * @returns 包含 style_image, style_description, url 的结果
 */
export async function uploadStyleImage(
  projectName: string,
  file: File
): Promise<{
  success: boolean;
  style_image: string;
  style_description: string;
  url: string;
}> {
  const formData = new FormData();
  formData.append("file", file);

  const url = `/projects/${encodeURIComponent(projectName)}/style-image`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, {
      method: "POST",
      body: formData,
    })
  );

  await throwIfNotOk(response, i18n.t("errors:upload_failed"));

  return response.json() as Promise<{ success: boolean; style_image: string; style_description: string; url: string }>;
}
