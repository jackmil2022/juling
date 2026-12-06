import type { TFunction } from "i18next";
import type { DraftDocType } from "@/types/reference-video";

const SKILL_COMMAND = "/h3-prompt-writing";
const SCRIPT_PLANNING_COMMAND = "/script-planning";
const ASSEMBLE_VIDEO_PROMPT_COMMAND = "/assemble-video-prompt";

export function assembleVideoPromptCommand(episode: number, unitId: string): string {
  return `${ASSEMBLE_VIDEO_PROMPT_COMMAND} ${JSON.stringify({ episode_id: episode, unit_id: unitId })}`;
}

type ScriptSkillTask = { episode_id: number; instructions?: string } & (
  | { mode: "plan"; replan?: boolean; replace_pending?: boolean }
  | { mode: "author"; entry_ids?: string[]; rewrite: boolean; unit_mode: boolean }
  | { mode: "draft"; doc_type: DraftDocType; existing_revision?: string }
  | { mode: "repair-references"; unit_id: string; unavailable: string[]; unregistered: string[] }
  | { mode: "ad-create" }
  | { mode: "ad-regenerate"; overwrite_revision: string }
);

/** 把任务数据作为斜杠技能参数，执行步骤由对应的 SKILL.md 定义。 */
export function scriptSkillCommand(task: ScriptSkillTask): string {
  const command = task.mode === "plan" ? SCRIPT_PLANNING_COMMAND : `${SKILL_COMMAND} script`;
  return `${command} ${JSON.stringify(task)}`;
}

/** 将草稿定位交给技能，违约和当前版本以服务端读取结果为准。 */
export function draftSkillCommand(episode: number, docType: DraftDocType, revision?: string | null): string {
  return scriptSkillCommand({
    mode: "draft",
    episode_id: episode,
    doc_type: docType,
    existing_revision: revision ?? undefined,
  });
}

export function episodePlanningCommand(intent: "plan" | "continue" | "repartition" | "clean"): string;
export function episodePlanningCommand(intent: "gap", scope: { source_file: string; end: number }): string;
export function episodePlanningCommand(intent: "replan", scope: { episode_id: number }): string;
export function episodePlanningCommand(intent: "replan-continue", scope: { candidate_id: string }): string;
export function episodePlanningCommand(intent: string, scope?: { source_file: string; end: number } | { episode_id: number } | { candidate_id: string }): string {
  const command = `/episode-planning ${intent}`;
  return scope ? `${command} ${JSON.stringify(scope)}` : command;
}

export const projectMigrationCommand = `${SKILL_COMMAND} migration`;

interface SkillCommandPresentation {
  heading: string;
  text: string;
  original: string;
  command: string;
}

function readArguments(text: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(text);
    return value && typeof value === "object" && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

/** 显示界面生成的任务及范围，保留准确的内部命令供发送和重发。 */
export function presentSkillCommand(original: string, t: TFunction): SkillCommandPresentation | null {
  const newline = original.indexOf("\n");
  const firstLine = (newline === -1 ? original : original.slice(0, newline)).trimEnd();
  const extra = newline === -1 ? "" : original.slice(newline + 1);
  const present = (heading: string, command = firstLine, instructions = "") => ({
    heading,
    command,
    original,
    text: [heading, instructions, extra].filter(Boolean).join("\n"),
  });

  if (firstLine === projectMigrationCommand || firstLine === "/repair-project-migration") {
    return present(t("dashboard:skill_task_migration"));
  }

  if (firstLine.startsWith(`${ASSEMBLE_VIDEO_PROMPT_COMMAND} `)) {
    const task = readArguments(firstLine.slice(ASSEMBLE_VIDEO_PROMPT_COMMAND.length + 1));
    if (!task || typeof task.episode_id !== "number" || typeof task.unit_id !== "string") return null;
    const episode = t("dashboard:skill_task_episode_id", { id: task.episode_id });
    return present(`${t("dashboard:reference_assemble_prompt")} (${episode}, ${task.unit_id})`);
  }

  const planning = /^(?:\/episode-planning|\/h3-prompt-writing episodes|\/plan-episodes) (plan|continue|repartition|clean|gap|replan|replan-continue)(?: (.+))?$/.exec(firstLine);
  if (planning) {
    const [, intent, args] = planning;
    if (intent === "replan" || intent === "replan-continue") {
      const scope = args && readArguments(args);
      if (!scope || (intent === "replan" ? typeof scope.episode_id !== "number" : typeof scope.candidate_id !== "string")) return null;
      return present(t(intent === "replan" ? "dashboard:replan_title" : "dashboard:guide_continue_plan_action"));
    }
    if (intent === "gap") {
      const scope = args && readArguments(args);
      if (!scope || typeof scope.source_file !== "string" || typeof scope.end !== "number") return null;
      return present(`${t("dashboard:episode_plan_gap")} (${scope.source_file}, ${t("dashboard:skill_task_end", { end: scope.end })})`);
    }
    if (args) return null;
    switch (intent) {
      case "plan": return present(t("dashboard:skill_task_plan_episodes"));
      case "continue": return present(t("dashboard:guide_continue_plan_action"));
      case "repartition": return present(t("dashboard:skill_task_repartition"));
      case "clean": return present(t("dashboard:skill_task_clean"));
    }
  }

  const script = /^(\/script-planning|\/h3-prompt-writing script|\/generate-script) (\{.+\})$/.exec(firstLine);
  if (!script) return null;
  const task = readArguments(script[2]);
  if (!task || typeof task.episode_id !== "number") return null;
  const { instructions, ...parameters } = task;
  if (instructions !== undefined && typeof instructions !== "string") return null;
  let label: string;
  switch (task.mode) {
    case "plan":
      label = t(task.replan || task.replace_pending ? "dashboard:script_plan_regenerate_title" : "dashboard:script_plan_title");
      break;
    case "author":
      label = t(task.rewrite ? "dashboard:skill_task_rewrite_prompts" : "dashboard:prompt_authoring_title");
      break;
    case "draft":
      label = t("dashboard:skill_task_repair_draft");
      break;
    case "repair-references":
      label = t("dashboard:skill_task_repair_references");
      break;
    case "ad-create":
      label = t("dashboard:ad_script_generate");
      break;
    case "ad-regenerate":
      label = t("dashboard:ad_script_regenerate");
      break;
    default:
      return null;
  }
  const ids = Array.isArray(task.entry_ids) ? task.entry_ids : [task.unit_id];
  const scope = ids.filter((id): id is string => typeof id === "string").join(", ");
  const episode = t("dashboard:skill_task_episode_id", { id: task.episode_id });
  const heading = scope ? `${label} (${episode}, ${scope})` : `${label} (${episode})`;
  const command = instructions === undefined ? firstLine : `${script[1]} ${JSON.stringify(parameters)}`;
  return present(heading, command, instructions);
}

export function keepsSkillCommand(text: string, presentation: SkillCommandPresentation): boolean {
  return text === presentation.heading || text.startsWith(`${presentation.heading}\n`);
}

/** 任务标题被改成其他内容时按普通消息发送，避免带上旧任务。 */
export function restoreSkillCommand(text: string, presentation: SkillCommandPresentation | null): string {
  if (!presentation || !keepsSkillCommand(text, presentation)) return text;
  if (text === presentation.text) return presentation.original;
  return `${presentation.command}${text.slice(presentation.heading.length)}`;
}
