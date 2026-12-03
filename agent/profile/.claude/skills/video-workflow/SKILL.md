---
name: video-workflow
description: 编排视频项目、生成旁白配音、剪辑与出片。广告、带货视频或短片项目在做视频、继续项目或查看进度时必须使用；小说转短视频项目在做视频、新建或继续项目、查看进度、从头开始、拆集或自动跑完全流程时必须使用。视频项目里的「继续」「下一步」也触发。单独补齐、续作或重做旁白，本集视频齐全后首剪，以及审片、精调音画和切点、补帧、交叠原声、按片段改剪、配 BGM、整理时间线、出成片或导出剪映草稿，也使用此技能。
---

# 视频工作流

执行前，用 Read 按当前请求读取对应正文。表中路径相对于项目内的 `.claude/skills/video-workflow/`。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| 项目编排 | 新建、推进项目或查看进度 | `references/workflow.md`。按服务端计划和当前创作类型推进，执行动作间确认协议。 |
| 旁白配音 | 补齐、续作、重合成旁白，或调整项目的 TTS 设置 | [旁白合成、重做与断点续传](references/narration-audio.md)。按项目 TTS 设置和指定分镜范围处理。 |
| 剪辑与出片 | 首剪、修改时间线、审片、精调、配 BGM、出成片或导出剪映草稿 | [时间线审阅、修改与出片](references/timeline-editing.md)。按当前时间线和用户要求执行。 |

单独剪辑、出片或处理旁白时直接进入对应分支。项目编排进入剪辑阶段时，按当前模式的正文处理缺失的 TTS 旁白并创建剪辑时间线，后续调整与出片按剪辑正文和用户要求执行。只生成或重做单个旁白以外的素材时，使用对应素材技能。

用 `mcp__juling__get_workflow_plan` 的 `steps[]`、`status.operations` 和 `next_action` 调度。用户说「继续」时从 `next_action` 接续，点名的操作按准入直接办理。主 Agent 负责计划、用户确认、派发和收取摘要。按计划的 `preprocessor` 派发脚本规划，后续由 `create-episode-script` 编写正式剧本提示词，由 `generate-assets` 生成素材，`review-images` 审图，`review-footage` 审片。子智能体只接收文件路径和关键参数，完成一个目标即返回。

正文引用其他技能的章节时，先读该技能入口。入口指向操作正文时继续读取正文。

本批 `plan_episodes` 的附加指令不会存为项目设置。用户反复提出的同一要求可记入项目记忆，在后续批次通过 `instructions` 传入。用户要求修改长期的每集原文体量时，用 `patch_project` 写入 `episode_target_units`。

源目录中的项目编排正文按 `content_mode` 分为 `references/workflow.ad.md`、`references/workflow.drama.md`、`references/workflow.narration.md`。同步到项目时，所选模式的正文部署为 `workflow.md`。

[工作流计划](references/workflow-plan.md)说明步骤适用性、操作准入、状态轴与恢复规则。后端从本技能的 `agents/` 读取并注册只读审片子智能体 `review-footage`。
