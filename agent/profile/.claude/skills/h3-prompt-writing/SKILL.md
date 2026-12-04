---
name: h3-prompt-writing
description: 为 MiniMax H3 Image、MiniMax H3 视频、H3 Director 和 Pika H3 编写或改写提示词，涵盖资产图、分镜参考图、宫格、参考图编辑、分镜视频、首尾帧、全参考与连续镜头。也用于用户明确要求通过 MiniMax CLI（mmx）生成 H3 图像或视频。
---

# MiniMax H3 提示词

执行前，用 Read 按已选模型或用户明确指定的任务读取对应正文。路径相对于项目内的 `.claude/skills/h3-prompt-writing/`。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| 图像 | H3 Image 文生图或参考图编辑，包括资产图、分镜参考图与宫格。 | [图像提示词规则与官方参考](references/image/authoring.md) |
| 视频 | H3 视频、H3 Director 或 Pika H3 的分镜、首尾帧、图像／视频／音频参考及连续镜头提示词。 | [视频提示词规则与官方参考](references/authoring.md) |
| MiniMax CLI | 明确要求用 `mmx` 生成或编辑 H3 图像，或生成 H3 视频。 | [H3 图像与视频命令](references/minimax-cli.md) |

只读取当前任务需要的分支。在剧灵项目中，按项目字段、语言和实际附件槽位编写，默认用对应的剧灵工具生成。用户指定 `mmx` 时按 CLI 分支执行。
