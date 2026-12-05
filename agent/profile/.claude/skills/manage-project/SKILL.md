---
name: manage-project
description: 管理 `project.json` 的资产、设置和项目概述，查询视频模型能力，登记或修改源文，以及删除或恢复项目内容。
user-invocable: false
---

# 管理项目

执行前，用 Read 读取[项目字段、资产登记、源文、回收站与视频模型能力](references/project-management.md)（项目内 `.claude/skills/manage-project/references/project-management.md`）。按需选择相关章节。

整本源文清洗和分集使用 [分集规划技能](../episode-planning/SKILL.md)。项目数据升级失败使用 [h3-prompt-writing](../h3-prompt-writing/SKILL.md) 的 `migration` 分支。

源文总览和风格图分析由服务端加载[分析规则](references/model-execution.md)及[源文总览](references/prompts/text/source_overview.md)或[风格分析](references/prompts/text/style_analysis.md)配方。内置画风文案按预设 ID 从 `references/prompts/style/` 选择。
