import { useTranslation } from "react-i18next";
import { Bot } from "lucide-react";

import { EPISODE_PLANNING_SLOTS } from "@/actions/generation";
import { episodePlanningPrompt } from "@/components/layout/project-guide";
import { prefillAssistant } from "@/components/shared/prefill-assistant";
import { Button } from "@/components/ui/button";
import { useProjectsStore } from "@/stores/projects-store";
import { useActiveResourceIds } from "@/stores/tasks-store";

/**
 * 将指定未切分段交给 Agent 调用分集工具；分集规划进行中、或有等待处理的重新规划方案时不可用。
 */
export function PlanGapButton({ sourceFile, end, blocked }: { sourceFile: string; end: number; blocked: string | null }) {
  const { t } = useTranslation("dashboard");
  const projectName = useProjectsStore((s) => s.currentProjectName);
  const activePlanning = useActiveResourceIds("text_episode_plan", projectName ?? "");
  const planning = EPISODE_PLANNING_SLOTS.some((slot) => activePlanning.has(slot));
  if (!projectName) return null;

  return (
    <Button
      variant="outline"
      size="xs"
      disabled={planning || blocked !== null}
      title={blocked ?? (planning ? t("episode_planning_busy") : undefined)}
      onClick={() =>
        prefillAssistant(
          episodePlanningPrompt(
            t,
            "gap",
            t("episode_plan_gap_agent_prefill", { sourceFile, end }),
          ),
        )
      }
    >
      <Bot aria-hidden data-icon="inline-start" />
      {t("episode_plan_gap")}
    </Button>
  );
}
