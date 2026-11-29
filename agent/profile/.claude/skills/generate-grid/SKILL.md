---
name: generate-grid
description: 仅用于开启 `grid_storyboard` 的 narration / drama 参考图生视频项目。按 `segment_break` 自动分组并选最优宫格大小，生成链式过渡帧联合图；用户审阅并同意后，才切分为各分镜的起始参考图。
---

# 生成宫格参考图

执行前，用 Read 读取[操作正文：宫格生成、审阅和切分](references/grid-generation.md)（项目内 `.claude/skills/generate-grid/references/grid-generation.md`）。

为已选 MiniMax H3 Image 模型编写或重写提示词时，先读取 [H3 Image 提示词技能](../h3-image-prompt-writing/SKILL.md)。
