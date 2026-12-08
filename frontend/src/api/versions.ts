import {
requestJson
} from "./client";
import type {
SuccessResponse,VersionInfo
} from "./types";
import { CHARACTER_DERIVATIVE_RESOURCE_TYPE } from "./project-assets";

/**
 * 版本端点的资源前缀。角色衍生的资源 id 是 `本体/衍生`，塞不进通用路由的单段路径参数，
 * 后端为它单列了两段路径；此处按资源类型分流，调用方仍只传一个 resource id。
 */
function versionsResourcePath(projectName: string, resourceType: string, resourceId: string): string {
  const base = `/projects/${encodeURIComponent(projectName)}/versions`;
  if (resourceType === CHARACTER_DERIVATIVE_RESOURCE_TYPE) {
    const [owner = "", derivative = ""] = resourceId.split("/");
    return `${base}/character-derivative/${encodeURIComponent(owner)}/${encodeURIComponent(derivative)}`;
  }
  return `${base}/${encodeURIComponent(resourceType)}/${encodeURIComponent(resourceId)}`;
}

/**
 * 获取资源版本列表
 * @param projectName - 项目名称
 * @param resourceType - 资源类型 (storyboards, videos, characters, scenes, props)
 * @param resourceId - 资源 ID
 */
export async function getVersions(
  projectName: string,
  resourceType: string,
  resourceId: string,
  options?: { signal?: AbortSignal },
): Promise<{
  resource_type: string;
  resource_id: string;
  current_version: number;
  versions: VersionInfo[];
}> {
  return requestJson(versionsResourcePath(projectName, resourceType, resourceId), { signal: options?.signal });
}

/**
 * 还原到指定版本
 * @param projectName - 项目名称
 * @param resourceType - 资源类型
 * @param resourceId - 资源 ID
 * @param version - 要还原的版本号
 */
export async function restoreVersion(
  projectName: string,
  resourceType: string,
  resourceId: string,
  version: number
): Promise<SuccessResponse & { file_path?: string; asset_fingerprints?: Record<string, number> }> {
  return requestJson(
    `${versionsResourcePath(projectName, resourceType, resourceId)}/restore/${version}`,
    {
      method: "POST",
    }
  );
}
