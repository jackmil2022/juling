import type { TFunction } from "i18next";
import { useAppStore } from "@/stores/app-store";
import { useAssistantStore } from "@/stores/assistant-store";
import type { DraftDocType } from "@/types";
import { scriptSkillCommand } from "./agent-skill-command";

export function sendDraftRepair(
  t: TFunction,
  projectName: string,
  episode: number,
  docType: DraftDocType,
  revision: string | null,
  instructions: string,
): boolean {
  const app = useAppStore.getState();
  if (!revision) {
    app.pushToast(t("dashboard:draft_conflict_toast"), "warning");
    return false;
  }
  const content = scriptSkillCommand({
    mode: "draft",
    episode_id: episode,
    doc_type: docType,
    existing_revision: revision,
    instructions: instructions.trim() || undefined,
  });
  useAssistantStore.getState().requestAgentMessage(projectName, content, { newSession: true });
  app.setAssistantPanelOpen(true);
  return true;
}

/** 丢弃后回到哪份内容：按草稿对应的文档与正式内容是否存在给出说明。 */
export function draftFallbackText(
  t: (key: string, options?: Record<string, unknown>) => string,
  docType: DraftDocType,
  formalExists: boolean,
): string {
  if (docType === "reference_prompt_authoring") return t("dashboard:draft_discard_to_formal_script");
  return formalExists
    ? t("dashboard:draft_discard_to_formal_script_plan")
    : t("dashboard:draft_discard_to_empty_script_plan");
}
