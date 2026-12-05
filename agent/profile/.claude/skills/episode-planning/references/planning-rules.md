# 模型规则、功能入口和诊断

## 模型规则

- `mcp__juling__plan_episodes` 先返回源文窗口和读取版本，Claude Agent 自行理解剧情并选择锚点，再提交结果。后端校验和写回。读取按登记顺序从上次真实切点续读，每窗一个源文件，常规 50,000 字符，剩余不超过 60,000 字符时直接读到文件尾。此前最多 5 集标题和钩子用于衔接，项目概述、题材、创作类型、单集体量和用户附加指令随窗口返回。
- 小说按完整剧情弧选切点，集尾留钩子。成品剧本已有作者分集时沿用原分集，每集覆盖本集开头到下一集开头前的文字，标题与钩子采用作者已有内容。未分集的剧本按完整剧情弧切。
- 每集输出包含 `title`、`hook` 和 `end_anchor`。`end_anchor` 是从原文结尾处摘抄的 10–30 字符片段，含标点，且应在整个窗口内唯一。剧情演绎另给按顺序排列的 `story_beats` 和 `next_episode_teaser`，成品剧本有原写内容时沿用。最后一集后续未知时预告可为 `null`。
- 后端按锚点末尾定位，每集从上一切点起连续切片。多个锚点必须严格递增。精确匹配失败时，后端尝试统一换行、Unicode、标点和空白宽度后定位，原文切片保持源文内容。窗口尾部剧情不完整时留待下一批。到达源文件或指定段的末窗时，提示词要求收尾。
- `episode_target_units` 优先，缺省时按 `episode_target_duration` × 按语言解析的口播语速四舍五入，最少 1 阅读单位。两项均未设置时交给模型按短视频节奏判断。原文体量可为剧情完整性浮动，剧情演绎模式的时长换算是粗估。
- 本批实际集数由 Agent 按完整剧情弧与目标体量决定。较长窗口可先提交已完整规划的若干集，剩余内容留给下一次读取。用户指定总集数、按章节对齐或指定收尾时，把要求原样带入 `instructions`；有附加指令时，后台提供已规划集数、未规划余量及本窗体量。最终用真实结果核对目标。

## 功能入口

| 意图 | 入口与结果 |
|---|---|
| 首次或接续 AI 分集 | 「分集」页预填 `/episode-planning plan` 或 `continue`，Agent 按窗口逐批执行；版本校验拒绝与当前账本不一致的提交。 |
| 补切中间空段 | 使用空段的「AI 规划」入口或给工具传 `gap`。普通续分从最后一个切出集往后，已有集之间的空段要单独补切。 |
| 停止后台规划 | 用聊天停止按钮中断当前 Agent；已经提交的分集保留。旧版排队任务仍可从分集页停止。 |
| 从某集起生成候选 | 「分集」页先预览将被替换、已开始制作的集，再将 `/episode-planning replan` 交给 Agent 生成候选。暂停后可依原附加指令续做。采纳前复核影响清单和确认版本，放弃候选保持现有账本。采纳时对退下的集是否一并删除，以界面确认选项为准。 |
| 手工改边界 | 引导使用「分集」页的切分、拆分、移动分界、与下一集合并或清除之后的切分。受影响集有产物或合并包含未切分原文时，界面按服务端提示确认。 |
| 源文外部改动 | 引导使用源文外部变更的接受流程，检查快照、受影响集和确认版本。 |
| 查执行过程 | 聊天记录展示 Agent 的读窗、规划和提交工具调用。分集页展示已提交的账本和候选。按任务终态和工具结果报告已完成内容，运行标记只表示调用尚未结束。 |

## 失败与恢复

- 规划前要有已登记的整本源文、通过项目数据升级检查，并处理待采纳或放弃的重规划候选。项目没有整本源文时先登记源文，或按已有分集逐集登记。候选未处理时引导用户回「分集」页。
- Agent 提交的锚点校验失败时，按工具回执修正；窗口版本变化则重新读取。最多尝试 3 次，含首次。若没有完整剧情弧，复查自然场景或段落边界；仍找不到切点，报告源文件与偏移，保留已提交的结果。
- Claude Agent 的模型调用失败或上下文不足时，按聊天会话状态恢复，接续读取尚未提交的窗口。源文指纹变化、旧切出集缺少范围或账本出现冲突时，展示具体阻塞和适用的恢复入口。重置须有用户对范围的授权。
- 分集结果以服务端账本为准。正式切分后端写入 `source/episode_{集 ID}.txt`，集 ID 按项目历史递增。工具返回 `cursor`、`source_exhausted`、累计集数及本批摘要，完成时附全局体量核对材料。边界或产物异常交给对应工具或界面处理。

## 仓库源码索引

| 内容 | 仓库路径或符号 |
|---|---|
| 实际发送给模型的提示词 | `backend/lib/prompts/prompt_templates/templates/text/episode_plan.md`，以及 `templates/partials/text/episode_plan/` 下的小说／剧本、剧情演绎／旁白变体、前情与失败提示片段。 |
| Agent 工具声明与执行 | `backend/server/agent_toolset/episode_planning.py`，`backend/server/tool_runtime.py` 中的 `plan_episodes`、`_execute_plan_episodes`。 |
| 模型、窗口、锚点与体量 | `backend/lib/episode/episode_planner.py`、`backend/lib/episode/episode_target_volume.py`、`backend/lib/speech/speech_rate.py`。 |
| 准入、续分、重置、候选与手工管理 | `backend/lib/workflow/operation_admission.py`、`backend/lib/episode/episode_reset.py`、`backend/lib/episode/episode_replan.py`、`backend/server/routers/episode_planning.py`、`backend/server/routers/episodes_view.py`。 |
| 分集界面与 Agent 命令 | `frontend/src/components/canvas/episodes/`、`frontend/src/components/shared/agent-skill-command.ts`、`agent/profile/.claude/skills/video-production/references/workflow-plan.md`。 |
