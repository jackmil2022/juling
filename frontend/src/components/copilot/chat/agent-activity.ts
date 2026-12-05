import type { ContentBlock, ModelRetry, TimelineEntry } from "@/types";

export type ActivityPhase =
  | "waiting"
  | "responding"
  | "tool"
  | "reading"
  | "window"
  | "planning"
  | "submitting"
  | "saved"
  | "candidate"
  | "retry";

export interface AgentActivity {
  phase: ActivityPhase;
  timestamp?: string;
  tool?: ContentBlock;
  count?: number;
  retry?: ModelRetry;
  streaming?: boolean;
}

function blocks(entry: TimelineEntry): ContentBlock[] {
  return Array.isArray(entry.content) ? entry.content : [];
}

function toolPhase(tool: ContentBlock, streaming = false): ActivityPhase {
  switch (tool.name) {
    case "mcp__juling__get_source_text":
      return "reading";
    case "mcp__juling__plan_episodes":
      if (Array.isArray(tool.input?.episodes)) return "submitting";
      return streaming ? "tool" : "window";
    default:
      return "tool";
  }
}

type PlanResult = Pick<AgentActivity, "phase" | "count">;

// Entries are immutable. Large source windows only need to be decoded once.
const planResults = new WeakMap<TimelineEntry, PlanResult | undefined>();

function planResult(entry: TimelineEntry): PlanResult | undefined {
  if (planResults.has(entry)) return planResults.get(entry);
  const result = parsePlanResult(entry);
  planResults.set(entry, result);
  return result;
}

function parsePlanResult(entry: TimelineEntry): PlanResult | undefined {
  if (entry.is_error || typeof entry.content !== "string") return undefined;
  try {
    const result = JSON.parse(entry.content)?.episode_plan;
    if (!result || typeof result !== "object") return undefined;
    if (result.window && typeof result.window === "object") return { phase: "planning" };
    if (Array.isArray(result.episodes)) {
      const count = result.episodes.length;
      return { phase: result.candidate_id ? "candidate" : "saved", count };
    }
  } catch {
    // Older tool results may be ordinary text.
  }
  return undefined;
}

/** Derive the active stage from the current turn's authoritative main-thread entries. */
export function deriveAgentActivity(entries: readonly TimelineEntry[]): AgentActivity {
  let start = entries.length;
  while (start > 0) {
    const entry = entries[--start];
    if (entry.parent_tool_use_id) continue;
    if (entry.type === "user" && !entry.subtype) break;
    if (entry.type === "system" && (entry.subtype === "interrupt" || entry.subtype === "agent_turn_failure")) {
      start += 1;
      break;
    }
  }

  let activity: AgentActivity = { phase: "waiting" };
  const pendingTools = new Map<string, { tool: ContentBlock; timestamp?: string }>();
  for (let i = start; i < entries.length; i += 1) {
    const entry = entries[i];
    if (entry.parent_tool_use_id) continue;
    if (entry.type === "user") {
      if (entry.subtype === "question_answer" && entry.tool_use_id) pendingTools.delete(entry.tool_use_id);
      activity = { phase: "waiting", timestamp: entry.timestamp };
    } else if (entry.type === "assistant") {
      activity = { phase: "responding", timestamp: entry.timestamp };
      for (const block of blocks(entry)) {
        if (block.type === "tool_use" && block.id) pendingTools.set(block.id, { tool: block, timestamp: entry.timestamp });
      }
    } else if (entry.type === "tool_result") {
      const tool = entry.tool_use_id ? pendingTools.get(entry.tool_use_id)?.tool : undefined;
      if (entry.tool_use_id) pendingTools.delete(entry.tool_use_id);
      const planned = tool?.name === "mcp__juling__plan_episodes" ? planResult(entry) : undefined;
      activity = { ...(planned ?? { phase: "waiting" }), timestamp: entry.timestamp };
    } else if (entry.type === "system") {
      if (entry.subtype === "model_retry" && entry.retry) {
        activity = { phase: "retry", retry: entry.retry, timestamp: entry.timestamp };
      } else if (entry.subtype === "model_response_started") {
        activity = { phase: "responding", timestamp: entry.timestamp };
      }
    }
  }

  if (activity.phase !== "retry" && pendingTools.size) {
    const { tool, timestamp } = Array.from(pendingTools.values()).at(-1)!;
    return { phase: toolPhase(tool), tool, timestamp };
  }
  return activity;
}

/** Streaming blocks represent a response in progress, including tool arguments not yet committed. */
export function withStreamingActivity(activity: AgentActivity, draft: readonly ContentBlock[] | undefined): AgentActivity {
  const block = draft?.at(-1);
  if (!block || activity.phase === "retry") return activity;
  if (block.type === "tool_use" && block.name) {
    return { phase: toolPhase(block, true), tool: block, timestamp: activity.timestamp, streaming: true };
  }
  if (activity.phase === "planning" || activity.phase === "saved" || activity.phase === "candidate") {
    return { ...activity, streaming: true };
  }
  return { phase: "responding", timestamp: activity.timestamp, streaming: true };
}
