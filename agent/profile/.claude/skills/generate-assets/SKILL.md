---
name: generate-assets
description: 生成、补齐、重做、局部编辑或审阅资产图、分镜参考图和宫格参考图，也可生成角色参考音频或管理供应商素材库。可把照片、宠物、物体或徽标做成带字幕的 GIF 贴纸、表情包或动态头像。资产图可传 `--type=character|scene|prop|product` 指定类型。仅在开启 `grid_storyboard` 的解说或剧情参考图生视频项目中使用宫格，经用户审阅同意后才切分。
---

# 生成图像素材

执行前，用 Read 按请求读取对应正文。路径相对于项目内的 `.claude/skills/generate-assets/`。

| 分支 | 请求 | 操作正文 |
|---|---|---|
| 资产图 | 新建、补齐、修复或审阅角色、场景、道具和商品资产图，或生成角色参考音频。指定 `--type` 时只处理该类型，省略时按请求范围处理缺图资产。 | [资产描述、布局、生成与审图](references/asset-generation.md) |
| 分镜参考图 | 逐张生成、补齐、重做、编辑或预览分镜参考图，检查画面连续性。 | [分镜参考图生成与审图](references/storyboard-generation.md) |
| 宫格参考图 | 自动按 `segment_break` 分组，选择联合图档位，生成和审阅链式过渡帧。用户明确同意后才切分。 | [宫格生成、审阅与切分](references/grid-generation.md) |
| GIF 贴纸 | 将人物、宠物、物体或徽标做成 4 张有字幕的动态贴纸，支持默认动作与自定义字幕。 | [生成图片、制作动画与交付 GIF](references/gif-sticker-maker.md) |

用户直接调用本技能且未指定任务时，默认扫描所有缺失的资产图并按类型处理。分镜参考图或宫格需要由用户请求或当前工作流选定。GIF 贴纸由用户指定，直接进入贴纸分支。已确认使用 MiniMax H3 Image 且需要编写或重写提示词时，读取 [H3 提示词技能的图像分支](../h3-prompt-writing/SKILL.md)。

操作供应商素材库或处理参考图审核拒绝时，读取[素材库规则](references/asset-generation.md#供应商素材库)。局部修改用 `edit_images`，保留原有 `description` 和 `image_prompt`。改变整体构图或修改描述、提示词后重做时，使用对应的生成工具。

后端按分支应用[资产图](references/prompts/asset/sheet.md)、[分镜参考图](references/prompts/storyboard/image.md)或[宫格图](references/prompts/storyboard/grid.md)配方。核对实发提示词时使用生成工具的预览或回执。

有附件时，运行时按实际上传顺序填写[参考图用途](references/prompts/storyboard/image_reference_use.md)。旧提示词中的排除项按[图像排除项兼容配方](references/prompts/storyboard/image_exclusions.md)转写。

批量生成可按工作流计划派发 `generate-assets`，资产图和分镜参考图的只读审核派发 `review-images`。后端从本技能的 `agents/` 读取并注册这两个子智能体。[生成结果约定](references/generation-results.md)说明各生成工具的逐条目结果、阻断原因和后续动作。
