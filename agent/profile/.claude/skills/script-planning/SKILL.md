---
name: script-planning
description: 在剧灵中生成、重新规划或预览指定单集的结构化脚本规划，包括旁白分镜、剧情分镜与参考生视频单元。负责本集新增资产识别、规划结果核对及待确认内容交接。适用于已有分集原文的剧情演绎和旁白解说项目。
---

# 剧灵单集脚本规划

命令参数：`$ARGUMENTS`。支持 `/script-planning {"mode":"plan","episode_id":30}`，可附 `instructions`、`replace_pending: true` 或 `dry_run: true`。兼容 H3 脚本分支的 `mode: "plan"`。保留 JSON 后续行的用户附加要求原文。自然语言按请求确定目标集与操作。用户只问规划规则或要求预览时保持只读。

## 核对目标和授权

1. 调用 `mcp__juling__get_workflow_plan`，指定集时传 `episode_id`。自然语言的「第 N 集」按播出位置查实际集 ID；界面参数已经是集 ID。以 `plan.status.target.episode` 为准。
2. 检查 `plan.status.operations.prepare_script_plan`、项目级 `blockers`、脚本规划产物、正式脚本、草稿和活动任务。操作被拒或不适用时报告理由。已有规划任务在运行时跟踪原任务，避免重复提交。广告整稿走 [H3 脚本编写技能](../h3-prompt-writing/references/script-authoring.md)。
3. 首次规划按用户请求执行。未确认规划或待修复草稿需要整份替换时，核对用户已明确授权；界面的 `replace_pending: true` 即为该授权。已有正式脚本时，只有用户明确要求整集重做才重新规划。修改既有正文、局部引用或修复草稿按 [脚本编写与修复](../h3-prompt-writing/references/script-authoring.md) 操作。stale 分集按服务端计划及用户授权重建。

## 主 Agent 直接执行

调用一次 `mcp__juling__generate_script_plan`：

```json
{"episode_id":30}
```

将用户的附加要求传入 `instructions`；仅当用户指定登记的其他源文件时传 `source`。预览时增加 `dry_run: true`，读取完整 Prompt 即结束。`mode`、`replace_pending` 是技能参数，无需传给 MCP 工具。

主 Agent 直接调用该工具。服务端按项目配置选择规划模式、读取原文与资产、取得时长和参考容量约束、构建 Prompt、调用配置的文本模型，并校验和保存结构化结果。无需派发 `split-reference-video-units`、`split-narration-segments` 或 `normalize-drama-script`，也无需重复读取和拼接模型输入。

文本任务加载[执行规则](references/model-execution.md)，并按项目选择[旁白分镜](references/prompts/text/narration_script_plan.md)、[剧情分镜](references/prompts/text/drama_script_plan.md)或[参考生视频](references/prompts/text/reference_video_script_plan.md)的配方。预览以工具返回的已渲染请求为准。

- 旁白分镜：保留可听见的源文内容、场景边界与出场资产。
- 剧情分镜：依据本集 `source_kind` 处理小说或成品剧本，保留原文锚和台词约束。
- 参考生视频：每个单元对应一次视频生成，按真实模型档位、资产引用和发声约束拆分。
- 新增资产：服务端规划输出的 `new_assets` 同时包含 `register`、`merge`、`derivative` 或 `skip` 的处理决定，待内容确认时由用户审定。

三种模式的结构和产物路径见 [生成模式](../h3-prompt-writing/references/generation-modes.md)。实际模型规则以工具预览和校验回执为准。

## 结果与交接

1. 工具若返回排队或进行中，跟踪该任务至最终结果。生成失败或进入待修复草稿时展示真实违约并按草稿流程修复；未经授权不得重新抽取或丢弃现有草稿。版本冲突时停止并说明。
2. 规划正式保存成功后，若执行前计划的 `next_action.args.expected_stale_script_plan_revision` 或 `plan.status.content.expected_stale_script_plan_revision` 存在，使用该原始值调用 `mcp__juling__complete_script_plan_rebuild`，传 `episode_id` 和 `expected_stale_script_plan_revision`。即使确定性重建产出相同 JSON 也需要完成回执。版本冲突刷新计划，不自动以新版本重试。
3. 按工具回执报告实际集 ID、分镜或视频单元数、总时长、新增资产、警告及保存路径。刷新 `get_workflow_plan`，让用户审阅规划。单独规划任务到此结束。
4. 在制作编排中按确认协议推进。用户明确同意内容后才能调用 `confirm_script_review`。已有正式脚本的整集重做，收到 `script_overwrite_required` 时必须转述服务端丢失清单，并在用户明确同意后原样传其 `params.script_overwrite.revision` 为 `overwrite_revision` 再确认。确认前旧正式脚本仍可能在使用，不跟随其下游生成动作。

所有保存、修改、晋升和确认均经剧灵 MCP 工具执行，遵守正式产物版本校验，禁止直接修改项目 JSON 或脚本文件。
