import type { TFunction } from "i18next";
import type { SessionMeta } from "@/types";
import { presentSkillCommand } from "@/components/shared/agent-skill-command";
import { formatShortDateTime } from "@/utils/date-format";

/** 会话的显示标题：没有标题时用创建时间，再不行就叫「新会话」。 */
export function sessionTitle(session: SessionMeta | undefined, t: TFunction): string {
  if (session?.title) return presentSkillCommand(session.title, t)?.heading ?? session.title;
  return formatShortDateTime(session?.created_at) || t("dashboard:new_session");
}
