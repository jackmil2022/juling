---
name: script-planning
description: 在剧灵中生成、重新规划或预览指定单集的结构化脚本规划，包括旁白分镜、剧情分镜与参考生视频单元。负责本集新增资产识别、规划结果核对及待确认内容交接。适用于已有分集原文的剧情演绎和旁白解说项目。
---

# 剧灵单集脚本规划

命令参数 `$ARGUMENTS`。支持 `/script-planning {"mode":"plan","episode_id":30}`，可附 `instructions`、`replan: true`、`replace_pending: true` 或 `dry_run: true`。兼容 H3 脚本分支的 `mode: "plan"`。保留 JSON 后续行的用户附加要求原文。自然语言按请求确定目标集与操作。用户只问规划规则或要求预览时保持只读。

## 核对目标和授权

1. 调用 `mcp__juling__get_workflow_plan`，指定集时传 `episode_id`。自然语言的「第 N 集」按播出位置查实际集 ID；界面参数已经是集 ID。以 `plan.status.target.episode` 为准。
2. 检查 `plan.status.operations.prepare_script_plan`、项目级 `blockers`、脚本规划产物、正式脚本、草稿和活动任务。操作被拒或不适用时报告理由。已有规划任务在运行时跟踪原任务，避免重复提交。广告整稿走 [H3 脚本编写技能](../h3-prompt-writing/references/script-authoring.md)。
3. 首次规划按用户请求执行。未确认规划或待修复草稿需要整份替换时，核对用户已明确授权，界面的 `replace_pending: true` 即为该授权。已有正式脚本时，按用户明确的整集重做请求或界面的 `replan: true` 重新规划，替换正式脚本仍需单独确认。修改既有正文、局部引用或修复草稿按 [脚本编写与修复](../h3-prompt-writing/references/script-authoring.md) 操作。stale 分集按服务端计划及用户授权重建。

## 主 Agent 直接执行

当 `plan.status.project.generation_mode` 为 `reference_video` 时，按以下步骤执行。

1. 调用 `mcp__juling__prepare_reference_script_plan`，传 `episode_id` 和用户附加要求 `instructions`。仅在用户指定其他登记源文件时传 `source`。预览任务直接交付工具返回的 `prompt`。
2. 主 Agent 按返回的合并提示词和 `response_schema` 一次编写整集 `plan`。每个单元提供 `duration_seconds`、逐字原文锚 `source_text` 和完整时间轴 `text`。同时提交 `new_assets`。
3. 一次调用 `mcp__juling__submit_reference_script_plan`，原样回传准备工具的 `episode_id`、`revision` 和非空 `source`，并提交整个 `plan`。工具校验后保存为待用户审阅的脚本规划。遇到版本冲突时重新核对输入与替换授权。

旁白分镜和剧情分镜调用一次 `mcp__juling__generate_script_plan`：

```json
{"episode_id":30}
```

将用户附加要求传入 `instructions`。仅当用户指定登记的其他源文件时传 `source`。预览时增加 `dry_run: true`，读取完整提示词即结束。`mode`、`replan` 和 `replace_pending` 由技能处理。

分镜工具按项目配置读取原文、资产和生成约束，调用配置的文本模型，校验并保存规划。

工具返回的已渲染提示词包括[执行规则](references/model-execution.md)和对应模式的配方。参考生视频使用[合并提示词](references/prompts/text/reference_video_script.md)。

- 旁白分镜：保留可听见的源文内容、场景边界与出场资产。
- 剧情分镜：依据本集 `source_kind` 处理小说或成品剧本，保留原文锚和台词约束。
- 参考生视频：一次生成单元拆分与完整时间轴提示词。按真实模型档位、资产引用和发声约束编排，可在审阅时检查镜头、转场和音画，确认后完整正文直接进入正式脚本。
- 新增资产：服务端规划输出的 `new_assets` 同时包含 `register`、`merge`、`derivative` 或 `skip` 的处理决定，待内容确认时由用户审定。

三种模式的结构和产物路径见 [生成模式](../h3-prompt-writing/references/generation-modes.md)。实际模型规则以工具预览和校验回执为准。

## 结果与交接

1. 工具若返回排队或进行中，跟踪该任务至最终结果。生成失败或进入待修复草稿时展示真实违约并按草稿流程修复；未经授权不得重新抽取或丢弃现有草稿。版本冲突时停止并说明。
2. 规划正式保存成功后，若执行前计划的 `next_action.args.expected_stale_script_plan_revision` 或 `plan.status.content.expected_stale_script_plan_revision` 存在，使用该原始值调用 `mcp__juling__complete_script_plan_rebuild`，传 `episode_id` 和 `expected_stale_script_plan_revision`。即使确定性重建产出相同 JSON 也需要完成回执。版本冲突刷新计划，不自动以新版本重试。
3. 按工具回执报告实际集 ID、分镜或视频单元数、总时长、新增资产、警告及保存路径。刷新 `get_workflow_plan`，引导用户在集页的「脚本规划」中审阅。参考生视频新规划保存后，本轮停在审阅步骤，等用户看过本次规划并明确确认。单独规划任务到此结束。
4. 在制作编排中按确认协议推进。用户明确同意内容后才能调用 `confirm_script_review`。已有正式脚本的整集重做，收到 `script_overwrite_required` 时必须转述服务端丢失清单，并在用户明确同意后原样传其 `params.script_overwrite.revision` 为 `overwrite_revision` 再确认。确认前旧正式脚本仍可能在使用，不跟随其下游生成动作。

所有保存、修改、晋升和确认均经剧灵 MCP 工具执行，遵守正式产物版本校验，禁止直接修改项目 JSON 或脚本文件。
