---
name: video-production
description: 编排广告、带货短片、小说转短视频等项目；用于新建、拆集、从头开始、查看进度、继续、下一步或推进完整流程。也可直接生成、补齐、重做整集或指定分镜／视频单元、切换视频版本、合成旁白、审片、剪辑、配 BGM、出成片或导出剪映草稿。
---

# 视频制作

执行前，用 Read 读取当前任务对应的正文。下列路径相对于项目内的 `.claude/skills/video-production/`。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| 项目编排 | 新建、从头开始、拆集、继续、自动推进或查看进度 | `references/workflow.md`。按服务端计划和当前创作类型推进，遵守动作间确认协议。 |
| 视频生成 | 整集或指定分镜／视频单元的生成、补齐、重做或版本切换 | [视频预检、生成与版本切换](references/video-generation.md)。仅办理请求范围，不推进其他步骤。 |
| 旁白配音 | 补齐、续作、重合成旁白，或调整项目的 TTS 设置 | [旁白合成、重做与断点续传](references/narration-audio.md)。按项目 TTS 设置和指定范围处理，不阻塞视频生成。 |
| 剪辑与出片 | 首剪、整理时间线、审片、精调切点和音画、补帧、交叠原声、配 BGM、出片或导出剪映草稿 | [时间线审阅、修改与出片](references/timeline-editing.md)。 |

广告、带货视频、短片或小说转短视频项目中的「做视频」「继续」「下一步」进入项目编排；点名只做某项时直接走对应分支。只点名资产图、分镜参考图或宫格时用 `generate-assets`。直接调用本技能但未指定任务时，先查看计划并说明建议的下一步，不提交生成任务。

编排只按 `mcp__juling__get_workflow_plan` 的 `steps[]`、`status.operations` 和 `next_action` 调度，[工作流计划](references/workflow-plan.md)说明准入、状态和恢复。到视频生成、档位确认或视频准入修复时，使用[视频生成正文的计划内执行规则](references/video-generation.md#在项目编排中生成)，不要另选范围或重复提交。到首剪时按当前模式补齐需要的 TTS 旁白，再建立时间线。

主 Agent 负责计划、确认、派发和收取摘要。按计划的 `preprocessor` 派发脚本规划，`create-episode-script` 编写正式剧本提示词，`generate-assets` 执行指定生成，`review-images` 审图，`review-footage` 只读审片。派发只传文件路径和关键参数，每次完成一个目标。后端从本技能的 `agents/` 注册 `review-footage`。

本批 `plan_episodes` 的附加指令不会存为项目设置。用户反复提出的同一要求可记入项目记忆，由后续批次的 `instructions` 传入；长期每集原文体量用 `patch_project` 写入 `episode_target_units`。

仅在为已选 MiniMax H3 视频、H3 Director 或 Pika H3 端点编写或重写提示词时，读取 [H3 提示词技能的视频分支](../h3-prompt-writing/SKILL.md)；需要 Veo 提示词示例时，读取 [Veo 提示词参考](references/veo_prompts.md)。引用其他技能的操作章节时先读该技能入口，再读对应正文。

源目录的 `workflow.ad.md`、`workflow.drama.md`、`workflow.narration.md` 按 `content_mode` 同步为项目内的 `references/workflow.md`。
