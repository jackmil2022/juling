# 生成模式参考

剧灵把内容类型 `content_mode`（`ad`、`narration`、`drama`）与生成路线 `generation_mode`（`storyboard`、`reference_video`）作为独立维度。两者以 `project.json` 顶层字段为准，生成路线创建后不可更改，无集级覆盖。

`grid_storyboard` 仅适用于剧情和解说的 `storyboard` 路线，广告不开放。用户在设置页操作，Agent 无权写入。开关只影响后续生成，已有参考图继续可用，显式重新生成时才应用新的装配方式。

## 模式矩阵

| generation_mode | content_mode | 数据主结构 | 脚本规划子智能体 | script_plan 中间文件 | 脚本 schema | 视觉参考来源 |
|---|---|---|---|---|---|---|
| `storyboard` | `narration` | `segments[]` | split-narration-segments | `script_plan_segments.json` | NarrationEpisodeScript | 按需生成分镜参考图，宫格开启时可用宫格切块。视频生成不传首尾帧。 |
| `storyboard` | `drama` | `scenes[]` | normalize-drama-script | `script_plan_normalized_script.json` | DramaNormalizedScript（内容规划）、DramaVisualScript（视觉提示词）、DramaEpisodeScript（合并） | 分镜参考图，宫格开启时可用宫格切块。视频生成不传首尾帧。 |
| `reference_video` | `narration` / `drama` | `video_units[]` | split-reference-video-units | `script_plan_reference_units.json` | ReferenceVideoScript | 角色 / 场景 / 道具 sheet 图直接作为 `reference_images` |
| `storyboard` | `ad` | `shots[]` | 无，直接产出正式剧本 | 无 | 广告分镜 | 分镜参考图承载商品一致性，视频不再单独追加商品图。 |
| `reference_video` | `ad` | `video_units[]` | 无，直接产出正式剧本 | 无 | 广告参考生视频 | 执行时按正文提及顺序解析商品与其他资产参考。 |

> drama 走两段式（见 ADR 0041）：script_plan（normalize-drama-script）产出**结构化内容** `script_plan_normalized_script.json`（分镜边界 / 出场资产 / 逐字口播 utterances / 原文锚 source_text / 视觉改编描述）；prompt_authoring（create-episode-script）LLM 只出视觉层 `DramaVisualScript`（scene_id + image_prompt + video_prompt），后端按 scene_id 写回正式脚本 `DramaEpisodeScript`。内容确认时脚本规划整集转为正式脚本，之后内容修改在正式脚本上经 `patch_episode_script` 进行。
>
> 剧情／旁白的参考生视频模式由主 Agent 按合并提示词一次编写整集单元与完整时间轴正文，由 `submit_reference_script_plan` 校验并保存待审阅规划。内容确认直接采用完整正文，旧单元和时间轴未对齐的单元仍可单独编写。
>
> script_plan 中间文件统一位于 `drafts/episode_{N}/`。状态检测与内容确认**只认当前项目 generation_mode 对应的那一个文件**：目录中出现其他模式的 `script_plan_*` 文件属历史残留，既不作为脚本规划已完成的依据，也不能当作内容确认的代替输入。drama 旧项目残留的 `script_plan_normalized_script.md`（结构化前自由文本稿）不算有效 script_plan，须重跑 normalize 产出 `.json`。

## 步骤适用性由计划表达

**本文档不再复述一张按创作类型或生成模式展开的步骤表。** 哪些步骤适用、顺序如何、当前停在哪一步、
脚本规划该 dispatch 哪个子智能体，一律读 `mcp__juling__get_workflow_plan` 的 `steps[]` 与
`next_action`（`prepare_script_plan` 的 `next_action.args.preprocessor` 就是权威的脚本规划子智能体名）。
读法见 [workflow-plan.md](../../video-production/references/workflow-plan.md)。

上表只解释**数据结构与 schema 的差异**：同一步骤在不同组合下操作的是哪种主结构、哪个中间文件、
哪份 schema、视觉参考从哪来。两条生成模式的差别落在这里，不落在「跳过哪一步」上。

几条不由计划表达、需要在这里说清的事实：

- 剧情和解说的 `reference_video` 仍需完成脚本规划和内容确认，只跳过参考图生成。广告两条路线均直接生成正式剧本。TTS 配音项目在两种生成模式下都能生成旁白配音，
  只是参考生视频没有按段批量 TTS 的入口（无 `segments[]`）。
- 视频入队按项目 `generation_mode` 定生成模式，剧本骨架只作校验；失配（如 storyboard 项目里残留
  `video_units[]` 旧剧本）直接拒绝入队，正解是按项目当前生成模式重跑脚本规划与剧本生成，而非指望旧剧本被执行。
- 正式脚本不跟随脚本规划变化：内容修改在正式脚本上经 `patch_episode_script` 进行；只有整集重做才重跑脚本规划，重跑后须重新确认，确认会整份覆盖现有正式脚本（先经覆盖确认）。

## 视频规格

- **分辨率与比例**由项目与生成端点决定。内置规格为图片 1K、视频 1080p，比例取项目 `aspect_ratio`，无需在提示词里指定。
- **单分镜时长**（storyboard，含 grid_storyboard）：取值必须在模型 `supported_durations` 内；项目 `default_duration` 非 null 时作默认值（项目创建时按 content_mode 写入 project.json），为 null 时由脚本规划按内容节奏自行取值
- **单集目标时长**（非 ad 项目）：项目 `episode_target_duration` 非 null 时，脚本规划据它决定本集拆多少个分镜 / 视频单元；未显式设 `episode_target_units` 时，分集规划也按它经口播语速折算出每集塞多少原文。两处均为软目标，内容不足宁少拆、内容确实需要可超出，超出只提示不阻断
- **单个视频单元时长**。一个视频单元对应一次生成调用。剧情和解说从引用状态对应的生效档位选 4–20 秒内的值。子智能体通过 `mcp__juling__get_video_capabilities` 查 `reference_unit_durations.with_references` 和 `.without_references`。已有单元以 `reference_unit_durations.units` 中按可用参考图判定的档位为准，缺图引用由 `problems` 和 `unavailable_references` 指出。装不下时重拆视频单元。广告按 `target_duration` 规划总时长，每单元取 4–20 秒的整数编排时长，生成预检映射供应商档位。
- **剪辑与出片**。全部模式按 [`video-production` 的剪辑正文](../../video-production/references/timeline-editing.md)在时间线上衔接并出成片。Veo 3.1 extend 每次固定增加 7 秒，只用于延长单个片段，不用于串联镜头。
- **BGM**：生成端已在视频 prompt 末尾自动追加 `Avoid: BGM、文字字幕、水印`，无需手动追加，prompt 里也不要描述 BGM / 配乐

## Prompt 语言

- 图片/视频生成 prompt 使用**中文**
- 采用叙事式描述，不使用关键词罗列
- 参考生视频额外规则：用 `@[角色]/@[场景]/@[道具]` 引用资产；**禁止**描写外貌、服装、场景细节（由参考图提供）

## 目录差异

> 目录树仅说明位置。会话 cwd 已在项目根。Read 等文件工具使用绝对路径，Bash 调用技能脚本使用相对项目根的路径，不附加 `projects/{name}/` 前缀。

```text
projects/{name}/          # ← session cwd 已在此
├── storyboards/          # 参考图生视频参考图（grid_storyboard=true 时存宫格切割出的起始参考图）
├── grids/                # 参考图生视频且 grid_storyboard=true（宫格大图）
├── reference_videos/     # 参考生视频产物
├── videos/               # 参考图生视频产物
└── audio/                # 旁白音频（仅旁白/解说，首次生成时创建）
```

> 参考 [Gemini 图像生成官方指南](https://ai.google.dev/gemini-api/docs/image-generation)的 prompting strategies。
