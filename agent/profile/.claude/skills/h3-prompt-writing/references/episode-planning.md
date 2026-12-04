# 整本源文与分集

`episodes` 后接 `plan`（首次）、`continue`（接续）、`repartition`（重分）、`gap {"source_file":"source/书名.txt","end":123}`（仅指定未切分段）或 `clean`（仅清洗）。后续行是用户的附加要求。也可从自然语言确定操作。意图不明时先核实，只有明确请求重分才允许全量重置。短片广告走[脚本任务](script-workflow.md)。

## 核对并清洗源文

1. 用 `get_project_content` 取 `whole_source_files` 并与 `list_source_files` 核对。需要清洗时，用 `get_source_text` 按返回的项目相对路径读取已登记的整本源文；`source/episode_{集 ID}.txt` 是派生文件。
2. `plan`、`repartition` 和 `clean` 检查整本源文。`continue` 只清理确认尚未切分的范围，已规划部分逐字保留。`gap` 核对参数中的 `source_file` 已登记后，跳到规划步骤，保留原偏移。
3. 只移除 HTML 展示标签并保留内部正文、解码 HTML 实体、删除零宽字符和无意义控制字符、统一换行和整理空行。保留剧情、对白、有效正文、标点、数字、专名及顺序。无变化不写。需要整份写回时用 `edit_source_text`，传 `source/` 下纯 `filename` 与完整 `text`。不要对重复标签用 `replacements`，其 `old_text` 必须恰好出现一次。
4. `edit_source_text` 返回 `confirmation_required` 时检查影响清单。界面分集命令授权其执行范围内的整理，清单与授权一致时，用同一文件、同一内容和回执的 `revision` 重试。仅清洗、从制作计划进入或影响超出授权范围时，按工具契约展示清单并取得确认。版本失效时说明冲突。`clean` 完成后直接汇报。

## 规划

- `repartition`：清洗完成后，调用 `reset_episode_planning`，省略 `episode_id`。全量重置保留整本源文，把全部旧集及其原文、剧本、媒体、版本历史和产物登记移入项目回收站，当前列表不留旧集。全量重置无需 `confirm_consumed`。若有排队或运行中的任务阻塞，或工具拒绝重置，停止并汇报；重置成功后才从头调用 `plan_episodes`。
- `plan`、`continue`、`gap`：直接调用 `plan_episodes`，不重置。如果账本不一致或有待处理的重分方案导致工具拒绝，说明原因与下一步，不擅自重置。`gap` 每批原样传入同一个 `gap`，其中 `end` 是源文偏移，处理期间不更改原文或扩大范围。
- 采用项目的 AI 分集规则、内容模式、目标体量，逐批原样传入用户附加 `instructions`。等当前批次返回最终结果再视 `source_exhausted` 继续；为 `true` 时结束，`gap` 的 `true` 只代表指定段结束。不得手工切集或伪造边界。若返回 `episode_planning_no_cut_point`，在相同范围内重试一次，在 `instructions` 中追加重新检查自然场景或段落边界、优先完整剧情弧的要求。仍失败则停止并报告源文件、偏移和原因。

最终用用户的语言报告清洗情况、分集数量、各集标题、钩子和首尾句。失败时说明完成到哪一步及具体阻塞，省略原始 JSON 和工具过程。

## 制作计划与分集审阅

- 制作计划给出 `plan_episodes` 时，按账本状态选择首次或接续，再按上文核对源文与提交当前批次。用户已拆好的原文逐集用 `upload_source`（`role: episode`）原样登记，或在集页填写，保持用户给定的边界和顺序。
- 核对 `source_language` 和 `episode_target_units`。语言以用户显式配置为准，发现与源文不符时说明它会影响体量和语言前提，用户未修正时按已选配置继续。字段缺失或确认有误时用 `patch_project` 更新。用户明确指定长期每集体量时写入 `episode_target_units`；缺失时按 `episode_target_duration` 折算，无设置也可规划。只适用于本轮的意见经 `instructions` 传入每一批，不写成项目设置。
- 编排逐批向用户展示账本摘要和各集首尾原文，得到认可后刷新制作计划。用户明确授权自主推进时可略过批级审阅。最后核对总集数、最小几集、中位数和目标体量，并把实际结果与用户要求的总集数或章节对齐方式对照。
- 用户明确要求调整部分已规划集时，以播出顺序中最早受影响的切出集 ID 作为 `episode_id`。部分重置保留其前的切出集以及自带原文和无原文的集。影响已消费集时，先展示清单并等待明确确认，重试部分重置时传 `confirm_consumed: true`。已消费集转为无原文的 stale 集，移到列表末尾，保留原产物和登记。若最早受影响的是第一个切出集，应先让用户确认接受上文的全量重置范围。
- 制作计划给出 `reset_episode_planning` 时按 `next_action.args` 处理，并核实相应的重置授权。重置成功后刷新计划，从保留段之后按更新后的指令分批规划。新集分配新 ID，旧集的剧本与媒体不随新集迁移。
