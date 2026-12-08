---
name: h3-prompt-writing
description: 在剧灵中编写或重写分镜与参考生视频提示词、修改正式剧本、修复草稿或引用、生成广告故事设定、生成或重做广告脚本，以及按明确要求修复项目数据升级。兼容旧单集脚本规划命令，转交 script-planning 技能。也为 MiniMax H3 Image、MiniMax H3 视频、H3 Director 和 Pika H3 编写图像或视频提示词，或按明确要求通过 MiniMax CLI（mmx）生成。
---

# 剧灵脚本与 H3 提示词

命令参数：`$ARGUMENTS`

用 Read 加载当前任务对应的正文。链接相对于项目内的 `.claude/skills/h3-prompt-writing/`。界面命令以 `episodes`、`script`、`ad-setting` 或 `migration` 开头，下表对应分支接收其余参数。参数可从同一行或下一行开始，首个参数行之后的附加要求保留原文。自然语言请求按任务意图选择分支。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| `episodes` | 兼容界面分集命令，原样转交其余参数和附加要求。 | [分集规划技能](../episode-planning/SKILL.md) |
| `script` | 规划单集脚本，编写分镜或视频单元提示词，修改正式脚本，修复草稿或引用，生成或重做广告整稿。 | [脚本任务与参数](references/script-workflow.md) |
| `ad-setting` | 根据界面附带的广告素材，生成并提交故事设定草稿。 | [广告故事设定](references/ad-story-setting.md) |
| `migration` | 用户明确要求修复项目数据升级失败。 | [项目升级修复](references/project-migration.md) |
| 图像 | H3 Image 文生图或参考图编辑，包括资产图、分镜参考图与宫格。 | [图像提示词规则与官方参考](references/image/authoring.md) |
| 视频 | H3 视频、H3 Director 或 Pika H3 的分镜、首尾帧、图像／视频／音频参考及连续镜头提示词。 | [视频提示词规则与官方参考](references/authoring.md) |
| MiniMax CLI | 明确要求用 `mmx` 生成或编辑 H3 图像，或生成 H3 视频。 | [H3 图像与视频命令](references/minimax-cli.md) |

项目脚本分支按项目字段、语言和实际附件槽位编写，使用对应的剧灵工具。已选 H3 模型时，按需补读相应的 H3 图像或视频规则。独立的 H3 请求按所选媒体分流，用户指定 `mmx` 时按 CLI 分支执行。

文本任务加载[执行规则](references/model-execution.md)，再按分支加载[草稿修复配方](references/prompts/text/draft_repair.md)或 `references/prompts/text/` 中对应模式的脚本和提示词配方。[单分镜时长约束](references/prompts/text/shot_duration.md)由运行时按模型能力填充。

供应商适配层在提交时应用 [MiniMax 正向要求](references/prompts/provider/minimax_positive.md)、[H3 相邻视频衔接](references/prompts/provider/minimax_continuity.md)和[首尾帧构图](references/prompts/provider/minimax_boundary.md)。这些配方使用实际附件编号，由运行时渲染。
