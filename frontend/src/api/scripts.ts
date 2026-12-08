import type {
ProjectOverview,AdShot,
DramaScene,
NarrationSegment,ItemPromptPreview,
RenderedPromptPreview,
ScriptReviewState,
ScriptOverwrite,
DraftDocType,
EpisodeDraftSummary,
EpisodeDraftView,
SaveEpisodeDraftResult,
AuthorPromptsRequest,
AuthorPromptsResponse,
PlanScriptRequest,
PlanScriptResponse,
GenerateAdScriptRequest,
DramaNormalizedScript,
NarrationScriptPlanDraft,
ReferenceScriptPlanDraft
} from "@/types";
import type {
EpisodeSourceWriteResult,SourceKind
} from "@/types/episodes-view";
import i18n from "@/i18n";
import {
API_BASE,requestJson,throwIfNotOk,
withAuth
} from "./client";
import {
type ScriptEditResult
} from "./errors";
import type {
EpisodeScriptSnapshot,ProjectAssetType,ScriptEditCommand,SuccessResponse
} from "./types";
import { ASSET_TYPE_PATH } from "./project-assets";

export async function getScript(
  projectName: string,
  scriptFile: string
): Promise<EpisodeScriptSnapshot> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/scripts/${encodeURIComponent(scriptFile)}`
  );
}

/** Revisioned, ordered, all-or-nothing episode-script edit command. */
export async function editScriptBatch(
  projectName: string,
  command: ScriptEditCommand
): Promise<ScriptEditResult> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/script-edits`, {
    method: "POST",
    body: JSON.stringify(command),
  });
}

export async function updateScene(
  projectName: string,
  sceneId: string,
  scriptFile: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/script-scenes/${encodeURIComponent(sceneId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ script_file: scriptFile, updates }),
    }
  );
}

/** 预览当前资产描述草稿，不保存；衍生按本体与衍生名共同定位。 */
export async function previewAssetPrompt(
  projectName: string,
  assetType: ProjectAssetType,
  name: string,
  description: string,
  options?: { signal?: AbortSignal; derivativeName?: string },
): Promise<RenderedPromptPreview> {
  const derivativePath = options?.derivativeName === undefined
    ? ""
    : `/derivatives/${encodeURIComponent(options.derivativeName)}`;
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/${ASSET_TYPE_PATH[assetType]}/${encodeURIComponent(name)}${derivativePath}/prompt-preview`,
    { method: "POST", body: JSON.stringify({ description }), signal: options?.signal },
  );
}

/**
 * 条目最终提示词预览：参考图与视频各一份，逐字等于执行期发给模型的文本。
 *
 * 只读——不向供应商发请求、不产生费用。读的是**已保存**的剧本内容，草稿未保存时
 * 预览仍是上一次保存的结果。不可用原因由后端按请求语言渲染，前端不二次翻译。
 */
export async function previewScriptItemPrompts(
  projectName: string,
  itemId: string,
  scriptFile: string,
  options?: { signal?: AbortSignal },
): Promise<ItemPromptPreview> {
  const query = new URLSearchParams({ script_file: scriptFile }).toString();
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/script-items/${encodeURIComponent(itemId)}/prompt-preview?${query}`,
    { signal: options?.signal },
  );
}

/** 更新分集顶层元数据（当前仅 title）。以剧本顶层 title 为唯一真相源，后端会镜像到 project.json。 */
export async function updateEpisode(
  projectName: string,
  episode: number,
  updates: { title: string }
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

/**
 * 集页填写或改写本集原文。无原文的集保存后转为自带原文的集；切自整本源文的集返回 409。
 * `sourceKind` 只对剧情演绎项目生效，缺省时保留已有类型。改类型会让本集已有的脚本规划判 stale 时，
 * 不带 `confirm` 不写入，返回 `needs_confirmation` 与受影响的集。
 */
export async function updateEpisodeSource(
  projectName: string,
  episode: number,
  text: string,
  sourceKind?: SourceKind,
  confirm = false
): Promise<EpisodeSourceWriteResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/source`,
    {
      method: "PUT",
      body: JSON.stringify(sourceKind ? { text, source_kind: sourceKind, confirm } : { text, confirm }),
    }
  );
}

/** 读取该集 script_plan 结构化中间态 + 内容确认状态（供 web 渲染与编辑）。 */
export async function getScriptReview(
  projectName: string,
  episode: number,
  options: { signal?: AbortSignal } = {}
): Promise<ScriptReviewState> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/script-review`,
    { signal: options.signal }
  );
}

/** 保存手动 / Agent 编辑后的结构化中间态，返回最新状态（重新等待确认）。
 *
 * `baseFingerprint` 传 GET 时拿到的内容指纹：编辑期间 script_plan 被另一写入方（如 Agent 晋升）
 * 改过时服务端 409 冲突、不落盘，避免静默覆盖对方的修改；不传则不比对。 */
export async function saveScriptReviewContent(
  projectName: string,
  episode: number,
  content: DramaNormalizedScript | NarrationScriptPlanDraft | ReferenceScriptPlanDraft,
  baseFingerprint?: string | null
): Promise<ScriptReviewState> {
  const query = baseFingerprint
    ? `?base_fingerprint=${encodeURIComponent(baseFingerprint)}`
    : "";
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/script-review/content${query}`,
    {
      method: "PUT",
      body: JSON.stringify(content),
    }
  );
}

/**
 * 提示词编写（「AI 编写 / AI 重写」），与 Agent 的 generate_episode_script 同一服务命令；提交即返生成批次。
 * 显式重写会覆盖已有内容而未带有效 `overwrite_revision` 时 409，`diagnostic.prompt_overwrite` 带丢失清单。
 * 附加指令随请求按集保存。
 * @enqueue
 */
export async function authorPrompts(
  projectName: string,
  episode: number,
  body: AuthorPromptsRequest
): Promise<AuthorPromptsResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/prompt-authoring`,
    { method: "POST", body: JSON.stringify(body) }
  );
}

/** 只保存本集提示词编写的附加指令（「交给 Agent」路径），不提交生成。 */
export async function savePromptAuthoringInstructions(
  projectName: string,
  episode: number,
  instructions: string
): Promise<{ success: boolean }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/prompt-authoring/instructions`,
    { method: "PUT", body: JSON.stringify({ instructions }) }
  );
}

/**
 * AI 规划脚本，与 Agent 的 generate_script_plan 同一服务命令；提交即返生成批次。
 * 新的脚本规划整份替换本集现有的规划与草稿，替换前的确认由调用方负责。附加指令随请求按集保存。
 * @enqueue
 */
export async function planScript(
  projectName: string,
  episode: number,
  body: PlanScriptRequest
): Promise<PlanScriptResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/script-plan`,
    { method: "POST", body: JSON.stringify(body) }
  );
}

export async function getAdScriptOverwrite(projectName: string, episode: number, signal: AbortSignal): Promise<ScriptOverwrite> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/ad-script/overwrite`,
    { signal }
  );
}

/**
 * 广告/短片「AI 生成脚本」，与 Agent 的 generate_episode_script 同一服务命令；提交即返生成批次，结果直接写成正式脚本。
 * 整份重做（`regenerate`）会替换已有正式脚本而未带有效 `overwrite_revision` 时 409，`diagnostic.script_overwrite` 带丢失清单。
 * @enqueue
 */
export async function generateAdScript(
  projectName: string,
  episode: number,
  body: GenerateAdScriptRequest
): Promise<PlanScriptResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/ad-script`,
    { method: "POST", body: JSON.stringify(body) }
  );
}

/** 只保存本集 AI 规划脚本的附加指令（「交给 Agent」路径），不提交生成。 */
export async function saveScriptPlanInstructions(
  projectName: string,
  episode: number,
  instructions: string
): Promise<{ success: boolean }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/script-plan/instructions`,
    { method: "PUT", body: JSON.stringify({ instructions }) }
  );
}

/**
 * 用户显式确认 script_plan 内容：整份转为正式脚本，放行 prompt_authoring 视觉生成。
 * 该集已有正式脚本时须带 `overwriteRevision`（覆盖清单的 `revision`）；缺失或与当前正式脚本不符时 409，
 * `diagnostic.script_overwrite` 带当前将被移除的分镜与服务端生成的丢失清单文本（`text`）。
 */
export async function confirmScriptReview(
  projectName: string,
  episode: number,
  options: { overwriteRevision?: string } = {}
): Promise<ScriptReviewState> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/script-review/confirm`,
    {
      method: "POST",
      body: JSON.stringify({ overwrite_revision: options.overwriteRevision ?? null }),
    }
  );
}

/** 本集在场的草稿摘要。 */
export async function listEpisodeDrafts(
  projectName: string,
  episode: number,
  options: { signal?: AbortSignal } = {}
): Promise<{ episode: number; drafts: EpisodeDraftSummary[] }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/drafts`,
    { signal: options.signal }
  );
}

/** 一份草稿的呈现视图：违约与降级提示逐条目定位；Agent 的可编辑草稿不带正文。 */
export async function getEpisodeDraft(
  projectName: string,
  episode: number,
  docType: DraftDocType,
  options: { signal?: AbortSignal } = {}
): Promise<EpisodeDraftView> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/drafts/${docType}`,
    { signal: options.signal }
  );
}

/** 手修保存：服务端全量重判，违约清零即采用为正式内容，否则返回刷新后的草稿视图。 */
export async function saveEpisodeDraft(
  projectName: string,
  episode: number,
  docType: DraftDocType,
  content: Record<string, unknown>,
  baseRevision: string
): Promise<SaveEpisodeDraftResult> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/drafts/${docType}`,
    {
      method: "PUT",
      body: JSON.stringify({ content, base_revision: baseRevision }),
    }
  );
}

/** 丢弃草稿，回到正式内容。 */
export async function discardEpisodeDraft(
  projectName: string,
  episode: number,
  docType: DraftDocType,
  baseRevision: string | null
): Promise<{ episode: number; doc_type: DraftDocType; discarded: boolean }> {
  const query = `?base_revision=${encodeURIComponent(baseRevision ?? "")}`;
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/episodes/${episode}/drafts/${docType}${query}`,
    { method: "DELETE" }
  );
}

/**
 * 旁白/解说分镜 PATCH（剧情演绎分镜走 {@link API.updateScene}）。`updates` 必带
 * `script_file`，其余为可选白名单字段：`duration_seconds`、`segment_break`、`novel_text`、
 * `image_prompt`、`video_prompt`、`note`、
 * `characters_in_segment`、`scenes`、`props`。字段清单以后端为准，
 * mirrors backend/server/routers/projects.py UpdateSegmentRequest。
 * 保留 Record 以兼容 spread 调用。
 */
export async function updateSegment(
  projectName: string,
  segmentId: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/segments/${encodeURIComponent(segmentId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}

/** 更新 ad 剧本中的单个分镜（口播文案 / section / 时长 / 引用列表等白名单字段）。 */
export async function updateShot(
  projectName: string,
  shotId: string,
  scriptFile: string,
  updates: Record<string, unknown>
): Promise<SuccessResponse & { shot?: AdShot }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/script-shots/${encodeURIComponent(shotId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ script_file: scriptFile, updates }),
    }
  );
}

/**
 * 把分镜 `itemId` 移到 `afterId` 之后（`null` 移到最前），各形态通用；分镜连同产物一起移动。
 * 服务端按当前剧本 revision 执行。
 */
export async function moveScriptItem(
  projectName: string,
  scriptFile: string,
  itemId: string,
  afterId: string | null
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/script-items/${encodeURIComponent(itemId)}/move`,
    {
      method: "POST",
      body: JSON.stringify({ script_file: scriptFile, after_id: afterId }),
    }
  );
}

/**
 * 新增一条待编写分镜（剧情演绎 / 旁白 / 广告通用）：`afterId` 给定时插在该分镜之后，缺省时追加到
 * 末尾（空脚本里即第一条）。服务端按当前剧本 revision 执行，并发改写时返回 409；新分镜不继承同号
 * 旧分镜的产物与版本历史。旁白分镜的正文即配音内容，`novelText` 必填。
 */
export async function insertScriptItem(
  projectName: string,
  scriptFile: string,
  options: { afterId?: string; novelText?: string } = {}
): Promise<SuccessResponse & { item: NarrationSegment | DramaScene | AdShot | null }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/script-items`, {
    method: "POST",
    body: JSON.stringify({
      script_file: scriptFile,
      ...(options.afterId !== undefined ? { after_id: options.afterId } : {}),
      ...(options.novelText !== undefined ? { novel_text: options.novelText } : {}),
    }),
  });
}

/** 从空白开始：本集没有正式脚本时建出空的正式脚本，未确认的脚本规划随之弃置。 */
export async function startBlankScript(projectName: string, episode: number): Promise<SuccessResponse & { script_file: string }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/episodes/${episode}/blank-script`, {
    method: "POST",
  });
}

/** 移除分镜 `itemId`，其产物随分镜一并移除；服务端按当前剧本 revision 执行。 */
export async function removeScriptItem(
  projectName: string,
  itemId: string,
  scriptFile: string
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/script-items/${encodeURIComponent(itemId)}?script_file=${encodeURIComponent(scriptFile)}`,
    { method: "DELETE" }
  );
}

/**
 * 获取草稿内容
 */
export async function getDraftContent(
  projectName: string,
  episode: number,
  stage: string
): Promise<string> {
  const url = `/projects/${encodeURIComponent(projectName)}/drafts/${episode}/${stage}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url)
  );
  await throwIfNotOk(response, i18n.t("errors:stage_file_load_failed"));
  return response.text();
}

/**
 * 保存草稿内容
 */
export async function saveDraft(
  projectName: string,
  episode: number,
  stage: string,
  content: string
): Promise<SuccessResponse> {
  const url = `/projects/${encodeURIComponent(projectName)}/drafts/${episode}/${stage}`;
  const response = await fetch(
    `${API_BASE}${url}`,
    withAuth(url, {
      method: "PUT",
      headers: { "Content-Type": "text/plain" },
      body: content,
    })
  );
  await throwIfNotOk(response, i18n.t("errors:stage_file_save_failed"));
  return response.json() as Promise<SuccessResponse>;
}

/**
 * 删除草稿
 */
export async function deleteDraft(
  projectName: string,
  episode: number,
  stage: string
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/drafts/${episode}/${stage}`,
    { method: "DELETE" }
  );
}

/**
 * 使用 AI 生成项目概述
 */
export async function generateOverview(
  projectName: string
): Promise<{ success: boolean; overview: ProjectOverview }> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/generate-overview`,
    {
      method: "POST",
    }
  );
}

export async function getAdStorySettingPrompt(
  projectName: string,
  signal: AbortSignal,
): Promise<{ prompt: string }> {
  return requestJson(`/projects/${encodeURIComponent(projectName)}/ad-story-setting/prompt`, {
    signal,
  });
}

/**
 * 更新项目概述（手动编辑）
 */
export async function updateOverview(
  projectName: string,
  updates: Partial<ProjectOverview>
): Promise<SuccessResponse> {
  return requestJson(
    `/projects/${encodeURIComponent(projectName)}/overview`,
    {
      method: "PATCH",
      body: JSON.stringify(updates),
    }
  );
}
