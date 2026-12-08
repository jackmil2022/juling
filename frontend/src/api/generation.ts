import type { GridCapability,GridGeneration } from "@/types/grid";
import {
requestJson
} from "./client";
import { postFileUpload } from "./upload";

/**
 * 生成参考图
 * @param projectName - 项目名称
 * @param segmentId - 分镜 ID
 * @param prompt - 图片生成 prompt（支持字符串或结构化对象）
 * @param scriptFile - 剧本文件名
 * @enqueue
 */
export async function generateStoryboard(
  projectName: string,
  segmentId: string,
  prompt: string | Record<string, unknown>,
  scriptFile: string,
  shotRange?: string
): Promise<{ success: boolean; task_id: string; deduped: boolean; message: string }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/storyboard/${encodeURIComponent(segmentId)}`,
    {
      method: "POST",
      body: JSON.stringify({ prompt, script_file: scriptFile, shot_range: shotRange }),
    }
  );
}

/**
 * 生成视频
 * @param projectName - 项目名称
 * @param segmentId - 分镜 ID
 * @param prompt - 视频生成 prompt（支持字符串或结构化对象）
 * @param scriptFile - 剧本文件名
 * @param durationSeconds - 时长（秒）
 * @enqueue
 */
export async function generateVideo(
  projectName: string,
  segmentId: string,
  prompt: string | Record<string, unknown>,
  scriptFile: string,
  durationSeconds: number = 4,
): Promise<{ success: boolean; task_id: string; deduped: boolean; message: string }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/video/${encodeURIComponent(segmentId)}`,
    {
      method: "POST",
      body: JSON.stringify({
        prompt,
        script_file: scriptFile,
        duration_seconds: durationSeconds,
      }),
    }
  );
}

/**
 * 生成单段旁白配音（文本由后端从剧本 novel_text 读取）
 * @param projectName - 项目名称
 * @param segmentId - 分镜 ID
 * @param scriptFile - 剧本文件名
 * @enqueue
 */
export async function generateNarrationAudio(
  projectName: string,
  segmentId: string,
  scriptFile: string
): Promise<{ success: boolean; task_id: string; deduped: boolean; message: string }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/tts/${encodeURIComponent(segmentId)}`,
    {
      method: "POST",
      body: JSON.stringify({ script_file: scriptFile }),
    }
  );
}

/**
 * 批量生成全集旁白配音（只入队缺少旁白且有原文的段）
 * @param projectName - 项目名称
 * @param scriptFile - 剧本文件名
 * @enqueue
 */
export async function generateEpisodeNarrationAudio(
  projectName: string,
  scriptFile: string
): Promise<{
  success: boolean;
  task_ids: string[];
  /** segment_id → task_id；只含本次真正入队的段，被跳过的段不在其中。 */
  task_ids_by_segment: Record<string, string>;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/tts`,
    {
      method: "POST",
      body: JSON.stringify({ script_file: scriptFile }),
    }
  );
}

/**
 * 读取当前项目实际生效的 audio backend 音色枚举，供 TTS 试听弹窗选择音色。
 * configured=false 表示未配置任何 audio 供应商，前端据此禁用生成入口。
 * @param projectName - 项目名称
 */
export async function getAudioBackendVoices(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<{
  configured: boolean;
  provider_id: string | null;
  model: string | null;
  voices: { id: string; label: string }[];
  supports_voice_design: boolean;
}> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/audio-backend/voices`, {
    signal: options.signal,
  });
}

/**
 * 提交角色参考音频后台生成任务，成功后自动写回角色
 * @param projectName - 项目名称
 * @param charName - 角色名称
 * @param text - 待合成文本
 * @param voice - 预设音色 id
 * @param voiceDesign - 使用角色声音风格设计音色
 * @enqueue
 */
export async function generateCharacterVoiceSample(
  projectName: string,
  charName: string,
  text: string,
  voice: string,
  voiceDesign: boolean,
): Promise<{ success: boolean; task_id: string; deduped: boolean; message: string }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/characters/${encodeURIComponent(charName)}/voice-sample`,
    {
      method: "POST",
      body: JSON.stringify({ text, voice, voice_design: voiceDesign }),
    }
  );
}

/** @enqueue */
export async function generateNarratorVoiceSample(projectName: string): Promise<{ task_id?: string; message?: string }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/narrator/voice-sample`, { method: "POST" });
}

/**
 * 生成角色资产图
 * @param projectName - 项目名称
 * @param charName - 角色名称
 *
 * 请求体没有 prompt：描述只取项目里存储的条目。
 * @enqueue
 */
export async function generateCharacter(
  projectName: string,
  charName: string
): Promise<{
  success: boolean;
  task_id: string;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/character/${encodeURIComponent(charName)}`,
    {
      method: "POST",
    }
  );
}

/**
 * 生成场景资产图
 * @param projectName - 项目名称
 * @param sceneName - 场景名称
 *
 * 请求体没有 prompt：描述只取项目里存储的条目。
 * @enqueue
 */
export async function generateProjectScene(
  projectName: string,
  sceneName: string
): Promise<{
  success: boolean;
  task_id: string;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/scene/${encodeURIComponent(sceneName)}`,
    {
      method: "POST",
    }
  );
}

/**
 * 生成道具资产图
 * @param projectName - 项目名称
 * @param propName - 道具名称
 *
 * 请求体没有 prompt：描述只取项目里存储的条目。
 * @enqueue
 */
export async function generateProjectProp(
  projectName: string,
  propName: string
): Promise<{
  success: boolean;
  task_id: string;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/prop/${encodeURIComponent(propName)}`,
    {
      method: "POST",
    }
  );
}

/**
 * 生成商品资产图（product sheet）
 * @param projectName - 项目名称
 * @param productName - 商品名称
 *
 * 请求体没有 prompt：描述只取项目里存储的条目。
 * @enqueue
 */
export async function generateProjectProduct(
  projectName: string,
  productName: string
): Promise<{
  success: boolean;
  task_id: string;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/product/${encodeURIComponent(productName)}`,
    {
      method: "POST",
    }
  );
}

/**
 * 提交图片指令式编辑任务：以当前图为唯一底图、指令为唯一 prompt 走 i2i，
 * 新图覆盖 current、旧图进版本历史。分镜（resourceType="storyboard"）须带 scriptFile。
 * @enqueue
 */
export async function editImage(
  projectName: string,
  params: {
    resourceType: "character" | "scene" | "prop" | "product" | "storyboard" | "character_derivative";
    resourceId: string;
    instruction: string;
    scriptFile?: string | null;
  }
): Promise<{
  success: boolean;
  task_id: string;
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/edit/image`,
    {
      method: "POST",
      body: JSON.stringify({
        resource_type: params.resourceType,
        resource_id: params.resourceId,
        instruction: params.instruction,
        script_file: params.scriptFile ?? null,
      }),
    }
  );
}

/**
 * 生成 Grid 图像（多场景网格）
 * @param projectName - 项目名称
 * @param episode - 剧集编号
 * @param scriptFile - 剧本文件名
 * @param sceneIds - 可选，指定场景 ID 列表
 * @enqueue
 */
export async function generateGrid(
  projectName: string,
  episode: number,
  scriptFile: string,
  sceneIds?: string[]
): Promise<{
  success: boolean;
  grid_ids: string[];
  task_ids: string[];
  /** grid_id → task_id；只含本次真正入队的宫格。 */
  task_ids_by_grid: Record<string, string>;
  /** 不传 sceneIds（缺失即生成）时，联合图已就绪、尚未切分落格而跳过的宫格。 */
  unsplit_grid_ids: string[];
  deduped: boolean;
  message: string;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate/grid/${episode}`,
    { method: "POST", body: JSON.stringify({ script_file: scriptFile, scene_ids: sceneIds }) }
  );
}

/**
 * 列出项目所有 Grid 记录
 * @param projectName - 项目名称
 */
export async function listGrids(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<GridGeneration[]> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/grids`, {
    signal: options.signal,
  });
}

/**
 * 获取项目的宫格档位能力（4×4/5×5 是否可用、单张格数上限）
 * @param projectName - 项目名称
 */
export async function getGridCapability(
  projectName: string,
  options: { signal?: AbortSignal } = {}
): Promise<GridCapability> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/grid-capability`, {
    signal: options.signal,
  });
}

/**
 * 获取单个 Grid 详情
 * @param projectName - 项目名称
 * @param gridId - Grid ID
 */
export async function getGrid(
  projectName: string,
  gridId: string,
  options: { signal?: AbortSignal } = {}
): Promise<GridGeneration> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/grids/${encodeURIComponent(gridId)}`, {
    signal: options.signal,
  });
}

/**
 * 重新生成 Grid 图像
 * @param projectName - 项目名称
 * @param gridId - Grid ID
 * @enqueue
 */
export async function regenerateGrid(
  projectName: string,
  gridId: string
): Promise<{ success: boolean; task_id: string; deduped: boolean }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/grids/${encodeURIComponent(gridId)}/regenerate`,
    { method: "POST" }
  );
}

/**
 * 切分落格：按当前联合图覆写各分镜格（唯一覆写分镜格的操作，同步执行）
 * @param projectName - 项目名称
 * @param gridId - Grid ID
 */
export async function splitGrid(
  projectName: string,
  gridId: string
): Promise<{
  success: boolean;
  split_at: string | null;
  updated_scene_ids: string[];
  missing_scene_ids: string[];
  asset_fingerprints: Record<string, number>;
}> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/grids/${encodeURIComponent(gridId)}/split`,
    { method: "POST" }
  );
}

/**
 * 上传联合图替换当前宫格图（仅转 PNG 归一化，不缩放、不校验布局；不触发切分）
 * @param projectName - 项目名称
 * @param gridId - Grid ID
 * @param file - 图片文件
 */
export async function uploadGridImage(
  projectName: string,
  gridId: string,
  file: File
): Promise<{ success: boolean; path: string; version: number; asset_fingerprints: Record<string, number> }> {
  const url = `/projects/${encodeURIComponent(projectName)}/grids/${encodeURIComponent(gridId)}/upload`;
  return postFileUpload(url, file);
}
