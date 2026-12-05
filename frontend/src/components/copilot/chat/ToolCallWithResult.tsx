import { useContext } from "react";
import { useTranslation } from "react-i18next";
import { TaskExecutionDetails } from "@/components/shared/TaskExecutionTimeline";
import type { ContentBlock } from "@/types";
import { WorkDetail, WorkRow, useSessionDone, useToolLabel } from "./WorkRow";
import { stringifyResult } from "./utils";
import { toolStatus } from "./work-label";
import { ExecutionView, redactExecutionText } from "./execution-view";

// ---------------------------------------------------------------------------
// ToolCallWithResult – 一次工具调用连同它的结果，显示为一行工序：本地化名称加一句摘要，
// 展开后分「参数」「结果」两段。
//
// Skill 与 Agent/Task tool_use 不经过本组件（分别由 SkillChip 与 SubagentCard 渲染，
// 见 ContentBlockRenderer 分发）。
// ---------------------------------------------------------------------------

export function ToolCallWithResult({ block }: { block: ContentBlock }) {
  const { t } = useTranslation("dashboard");
  const sessionDone = useSessionDone();
  const showExecution = useContext(ExecutionView);
  const { name, summary, icon } = useToolLabel(block.name ?? "", block.input);
  const status = toolStatus(block, sessionDone);
  const detail = (value: string) => showExecution ? redactExecutionText(value) : value;

  const input = block.input && Object.keys(block.input).length > 0 ? JSON.stringify(block.input, null, 2) : "";
  const result = stringifyResult(block.result);

  return (
    <WorkRow icon={icon} name={name || t("work_tool_fallback")} summary={summary && detail(summary)} status={status} execution={block.execution}>
      {(input || result || (showExecution && !!block.execution?.tasks.length)) && (
        <>
          {showExecution && block.execution?.tasks.map(({ id }) => <TaskExecutionDetails key={id} taskId={id} />)}
          {input && <WorkDetail label={t("tool_call_input_label")} text={detail(input)} />}
          {result && <WorkDetail label={t("tool_call_result_label")} text={detail(result)} error={status === "error"} />}
        </>
      )}
    </WorkRow>
  );
}
