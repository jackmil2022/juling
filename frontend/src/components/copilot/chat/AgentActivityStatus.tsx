import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "cn";
import { useNowTick } from "@/hooks/useNowTick";
import { useAssistantStore } from "@/stores/assistant-store";
import { formatElapsedMs } from "@/utils/task-elapsed";
import { deriveAgentActivity, withStreamingActivity, type AgentActivity } from "./agent-activity";
import { useToolLabel } from "./WorkRow";

export function AgentActivityStatus() {
  const { t } = useTranslation("dashboard");
  const status = useAssistantStore((s) => s.sessionStatus);
  const sending = useAssistantStore((s) => s.sending);
  const interrupting = useAssistantStore((s) => s.interrupting);
  const pendingQuestion = useAssistantStore((s) => Boolean(s.pendingQuestion));
  const loadingHistory = useAssistantStore((s) => s.historySeq === null);
  const entries = useAssistantStore((s) => s.entries);
  const draftTurn = useAssistantStore((s) => s.draftTurn);
  const activity = useMemo(() => deriveAgentActivity(entries), [entries]);

  if (pendingQuestion) {
    return <p role="status" className="shrink-0 border-t border-border px-3 py-2 text-xs text-muted-foreground">{t("execution_waiting_for_answer")}</p>;
  }
  if (status !== "running" && !sending) return null;
  if (interrupting || (sending && status !== "running")) {
    return <StatusLine label={t(interrupting ? "agent_status_stopping" : "agent_status_starting")} />;
  }
  if (loadingHistory) return <StatusLine label={t("agent_status_waiting")} />;
  return <ActiveStatus activity={withStreamingActivity(activity, draftTurn?.content)} />;
}

function ActiveStatus({ activity }: { activity: AgentActivity }) {
  const { t } = useTranslation(["dashboard", "common"]);
  const { name } = useToolLabel(activity.tool?.name ?? "", activity.tool?.input);
  const now = useNowTick();
  const timestamp = activity.timestamp ? Date.parse(activity.timestamp) : NaN;
  const elapsed = Number.isFinite(timestamp) ? Math.max(0, now - timestamp) : null;
  const duration = elapsed === null ? undefined : formatElapsedMs(elapsed, t);
  const retry = activity.retry;
  const waitingForModel = ["waiting", "planning", "saved", "candidate", "retry"].includes(activity.phase);
  const slow = !activity.streaming && waitingForModel && elapsed !== null && elapsed >= 30_000;
  let label: string;

  if (activity.phase === "retry" && retry) {
    const reason = retry.error_status !== null ? `HTTP ${retry.error_status}` : t("agent_status_request_failed");
    label = `${reason} · ${t("agent_status_retry", { attempt: retry.attempt, total: retry.max_retries })}`;
    if (elapsed !== null && elapsed < retry.retry_delay_ms) {
      label += ` · ${t("agent_status_retry_delay", { duration: formatElapsedMs(Math.ceil((retry.retry_delay_ms - elapsed) / 1000) * 1000, t) })}`;
    }
  } else {
    label = t(`agent_status_${activity.phase}`, { tool: name, count: activity.count ?? 0 });
  }

  return <StatusLine label={label} duration={duration} slow={slow} retrying={activity.phase === "retry"} />;
}

function StatusLine({ label, duration, slow, retrying }: { label: string; duration?: string; slow?: boolean; retrying?: boolean }) {
  const { t } = useTranslation("dashboard");
  return (
    <div className="flex shrink-0 items-start gap-2 border-t border-border px-3 py-2 text-xs text-muted-foreground">
      <span aria-hidden className={cn("mt-0.5 size-3 shrink-0 rounded-full border-2 border-r-transparent motion-safe:animate-spin", retrying ? "border-muted-foreground" : "border-primary", "border-r-transparent")} />
      <div className="min-w-0 flex-1">
        <span role="status" className="wrap-break-word">{label}</span>
        {slow && <span className="ml-2 text-muted-foreground">{t("agent_status_slow")}</span>}
      </div>
      {duration && <span className="shrink-0 tabular-nums" title={t("agent_status_elapsed", { duration })}>{duration}</span>}
    </div>
  );
}
