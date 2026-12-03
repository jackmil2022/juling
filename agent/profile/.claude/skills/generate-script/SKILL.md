---
name: generate-script
description: 为既有分镜补写视觉提示词、修改正式剧本、修复已保存的脚本规划或提示词草稿，也用于参考生视频单元编写、显式重写和广告整稿。主 Agent 和 create-episode-script 都使用此技能。
user-invocable: false
---

# 编写剧本提示词

执行前，用 Read 读取[操作正文：正式脚本提示词编写、广告整稿与违约修复](references/script-authoring.md)（项目内 `.claude/skills/generate-script/references/script-authoring.md`）。

[生成模式](references/generation-modes.md)说明参考图生视频和参考生视频的数据结构、适用范围、提示词语言与时长约束。

脚本规划按工作流计划的 `preprocessor` 派发 `split-narration-segments`、`normalize-drama-script` 或 `split-reference-video-units`。正式脚本提示词由 `create-episode-script` 编写。后端从本技能的 `agents/` 读取并注册这四个子智能体。
