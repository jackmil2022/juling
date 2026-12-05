import { createContext } from "react";

export const ExecutionView = createContext(false);

export function redactExecutionText(value: string): string {
  return value
    .replace(/\b(?:https?|wss?):\/\/[^\s"'<>]+/gi, "[URL]")
    .replace(/\bBearer\s+[\w.+/=-]+/gi, "Bearer [REDACTED]")
    .replace(/\b(?:sk-(?:proj-|ant-)?[\w-]{12,}|AKIA[A-Z0-9]{16})\b/g, "[REDACTED]")
    .replace(/("[^"\n]*(?:token|secret|password|api[_-]?key|authorization|cookie)[^"\n]*"\s*:\s*)"(?:\\.|[^"\\])*"/gi, '$1"[REDACTED]"');
}
