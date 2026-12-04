---
name: h3-prompt-writing
description: 在剧灵中清洗整本源文并分集、规划单集脚本、编写或重写分镜与参考生视频提示词、修改正式剧本、修复草稿或引用、生成或重做广告脚本，以及按明确要求修复项目数据升级。也为 MiniMax H3 Image、MiniMax H3 视频、H3 Director 和 Pika H3 编写图像或视频提示词，或按明确要求通过 MiniMax CLI（mmx）生成。
---

# 剧灵脚本与 H3 提示词

命令参数：`$ARGUMENTS`

用 Read 加载当前任务对应的正文。链接相对于项目内的 `.claude/skills/h3-prompt-writing/`。界面命令以 `episodes`、`script` 或 `migration` 开头，下表对应分支接收其余参数。参数可从同一行或下一行开始，首个参数行之后的附加要求保留原文。自然语言请求按任务意图选择分支。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| `episodes` | 清洗整本源文，首次、接续、指定未切分段或重新分集。 | [整本源文与分集](references/episode-planning.md) |
| `script` | 规划单集脚本，编写分镜或视频单元提示词，修改正式脚本，修复草稿或引用，生成或重做广告整稿。 | [脚本任务与参数](references/script-workflow.md) |
| `migration` | 用户明确要求修复项目数据升级失败。 | [项目升级修复](references/project-migration.md) |
| 图像 | H3 Image 文生图或参考图编辑，包括资产图、分镜参考图与宫格。 | [图像提示词规则与官方参考](references/image/authoring.md) |
| 视频 | H3 视频、H3 Director 或 Pika H3 的分镜、首尾帧、图像／视频／音频参考及连续镜头提示词。 | [视频提示词规则与官方参考](references/authoring.md) |
| MiniMax CLI | 明确要求用 `mmx` 生成或编辑 H3 图像，或生成 H3 视频。 | [H3 图像与视频命令](references/minimax-cli.md) |

项目脚本分支按项目字段、语言和实际附件槽位编写，使用对应的剧灵工具。已选 H3 模型时，按需补读相应的 H3 图像或视频规则。独立的 H3 请求按所选媒体分流，用户指定 `mmx` 时按 CLI 分支执行。清洗、分集和升级修复无需加载 H3 模型规则。
