import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "wouter";
import { API } from "@/api";
import { settingsSectionPath } from "@/router/routes";
import type { TaskExecution } from "@/types/task";
import { subscribeToTaskExecution } from "@/utils/task-execution-updates";

function terminal(status: TaskExecution["status"] | undefined) {
  return status === "succeeded" || status === "failed" || status === "cancelled";
}

export function executionDuration(start?: string | null, end?: string | null) {
  if (!start || !end) return undefined;
  const seconds = (Date.parse(end) - Date.parse(start)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0 ? `${seconds.toFixed(1)} s` : undefined;
}

export function TaskExecutionTimeline({ taskId, seen = [] }: { taskId: string; seen?: string[] }) {
  const { t } = useTranslation("dashboard");
  const [snapshot, setSnapshot] = useState<TaskExecution>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let busy = false;
    let dirty = false;
    let cursor = 0;
    let status: TaskExecution["status"] | undefined;
    setSnapshot(undefined);
    setFailed(false);

    async function refresh() {
      if (busy) { dirty = true; return; }
      busy = true;
      clearTimeout(timer);
      const readTerminal = terminal(status);
      try {
        let page: TaskExecution;
        do {
          page = await API.getTaskExecution(taskId, cursor, controller.signal);
          if (controller.signal.aborted) return;
          cursor = page.events.at(-1)?.seq ?? cursor;
          status = page.status;
          const current = page;
          setSnapshot((previous) => ({ ...current, events: [...(previous?.events ?? []), ...current.events] }));
        } while (page.has_more);
        setFailed(false);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        busy = false;
        if (!controller.signal.aborted) {
          if (dirty) {
            dirty = false;
            void refresh();
          } else if (!terminal(status) || !readTerminal) {
            // The last background stage can commit just after the task settles.
            timer = setTimeout(() => void refresh(), terminal(status) ? 2000 : 5000);
          }
        }
      }
    }

    const unsubscribe = subscribeToTaskExecution((ids) => {
      if (!ids || ids.has(taskId)) void refresh();
    });
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
      unsubscribe();
    };
  }, [taskId]);

  if (!snapshot) return <p className="text-xs">{t(failed ? "execution_unavailable" : "execution_loading")}</p>;
  const { events, status } = snapshot;
  const stages = [{ seq: 0, stage: "queued", at: snapshot.created_at }, ...events];
  return (
    <div className="min-w-0 space-y-1 text-xs text-muted-foreground">
      <ol className="space-y-1 border-l border-border pl-2">
        {stages.map((event, index) => {
          const last = index === stages.length - 1;
          const failedHere = last && status === "failed";
          const duration = executionDuration(event.at, stages[index + 1]?.at ?? snapshot.finished_at);
          return (
            <li key={event.seq} className={failedHere ? "text-destructive" : undefined}>
              <div className="flex items-baseline justify-between gap-2">
                <span>{t(`execution_stage_${event.stage}`, { defaultValue: event.stage })}</span>
                <span className="shrink-0 tabular-nums">
                  {duration ?? (last && !terminal(status) ? t(status === "queued" ? "queued_status" : "work_status_running") : "")}
                </span>
              </div>
              {failedHere && <p>{snapshot.error ?? t("execution_status_failed")}</p>}
              {failedHere && event.stage === "requesting_text" && snapshot.error && (
                <Link className="underline underline-offset-2" href={`~${settingsSectionPath("endpoints")}`}>
                  {t("execution_connection_test")}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
      {terminal(status) && status !== "failed" && <p>{t(`execution_status_${status}`)}</p>}
      {terminal(status) && !events.length && <p>{t("execution_not_recorded")}</p>}
      {failed && <p>{t("execution_unavailable")}</p>}
      {snapshot.next_window_id && snapshot.next_window_id !== taskId && !seen.includes(snapshot.next_window_id) && (
        <TaskExecutionDetails taskId={snapshot.next_window_id} seen={[...seen, taskId]} label={t("execution_next_window")} />
      )}
    </div>
  );
}

export function TaskExecutionDetails({ taskId, seen, label }: { taskId: string; seen?: string[]; label?: string }) {
  const { t } = useTranslation("dashboard");
  const [open, setOpen] = useState(false);
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)} className="min-w-0 text-left text-xs">
      <summary className="cursor-pointer text-muted-foreground">{label ?? t("execution_timeline")}</summary>
      {open && <div className="pt-2"><TaskExecutionTimeline key={taskId} taskId={taskId} seen={seen} /></div>}
    </details>
  );
}
