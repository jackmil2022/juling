---
name: generate-assets
description: 生成角色、场景、道具或商品的资产图。为新资产出参考图或补缺 `*_sheet` 时使用；传 `--type=character|scene|prop|product` 指定类型，省略则扫描所有缺图资产并按类型分发。
---

# 生成资产图

执行前，用 Read 读取[操作正文：资产生成、描述指南、输出布局、审图与质量检查](references/asset-generation.md)（项目内 `.claude/skills/generate-assets/references/asset-generation.md`）。

为已选 MiniMax H3 Image 模型编写或重写提示词时，先读取 [H3 Image 提示词技能](../h3-image-prompt-writing/SKILL.md)。
