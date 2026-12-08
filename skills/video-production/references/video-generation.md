# 生成视频

## 在项目编排中生成

在[项目编排](workflow-plan.md)内办理 `generate_videos` 或 `confirm_request_duration` 时，沿用计划的目标剧本、集 ID、`next_action.args` 和 `requested_ids`。单独生成、补齐或重做时跳过本节，按用户指定范围走下述预检；不推进项目的其他步骤。

1. 先看视频步骤的 `steps[].admission`。只有 `decision` 为 `admitted` 才能入队。需要确认时按 `admission.confirmation.tiers[]` 展示涉及的单元、时长和费用；取得确认后带 `confirmed_request_durations` 重查计划，并把同一份档位带入生成调用。被阻断时按「整批准入判定与档位确认」报告逐单元问题；`storyboard_video_*` 按「生成前检查」修复，修改后重查计划，不拆批绕过预检。
2. `requested_ids` 非空时用 `selected` scope、`ids: requested_ids` 和 `force: true` 执行计划点名的重做；需要新费用时先取得用户同意。`requested_ids` 为空时用 `episode` scope 与 `episode_id: target.episode` 补齐，不传 `ids` 或 `force`。两种范围均使用 `script: target.script_filename`。
3. 解说和剧情项目只把计划目标参数、MCP 调用和验证方式传给 `generate-assets` 子智能体（任务类型 `video`）；广告和短片由主 Agent 直接调用。拿到批次后按 `poll_after_seconds` 调用 `mcp__juling__get_generation_batch`，到终态再核对剧本的 `generated_assets.video_clip`、按 ID 汇报结果，并重新读取计划。不重复提交在途或已成功的任务。

## 路由

让 MCP 工具读取 `project.json`，按 `generation_mode` × `content_mode` 分派，并校验剧本骨架：

| 生成模式×创作类型 | 应有骨架 | 分派 | 输出目录 |
|---|---|---|---|
| `reference_video` × narration / drama / ad | `video_units[]` | `task_type="reference_video"` → `execute_reference_video_task` | `reference_videos/{unit_id}.mp4` |
| `storyboard` × narration | `segments[]` | `task_type="video"` → `execute_video_task` | `videos/scene_{segment_id}.mp4` |
| `storyboard` × drama | `scenes[]` | 同上 | `videos/scene_{scene_id}.mp4` |
| `storyboard` × ad | `shots[]` | 同上 | `videos/scene_{shot_id}.mp4` |

骨架失配时停止入队，按项目生成模式重生成剧本。参考生视频直接消费自包含 `video_units[]`，跳过参考图。

### 参考生视频

把每个 `video_units[]` 条目视为一次独立生成调用：

- 从视频单元正文（`text`）构造统一引用语法 prompt。
- 参考图执行期从正文的 `@[名称]` 按首次提及顺序解析，无特殊排序；有资产图用资产图，否则用该资产的全部原图。
- 让生成预检把视频单元编排时长投影到供应商申请档位。
- 遇到 `needs_replan` 或发声归属问题时停止该视频单元，先修复规划内容。
- 整集生成只复用 `generated_assets.video_clip` 明确指向的现行成片；同名孤儿文件不代表该视频单元已完成。

让项目配置、剧本模型与视频能力决定比例、时长和参考图上限，不在调用参数中另写一套数值。

## 工具调用

使用 MCP 工具入队；本 skill 不提供 Python 或 Shell 生成脚本。

| 操作 | 工具 |
|------|------|
| 整集生成（默认操作） | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "episode", "episode_id": 1}})` |
| 单分镜 | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "scene", "ids": ["E1S01"]}})` |
| 批量自选 | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "selected", "ids": ["E1S01", "E1S05", "E1S10"]}})` |
| 全部待处理 | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "all"}})` |

把 `target.ids` 在参考图生视频解释为分镜 ID，在参考生视频解释为 `unit_id`。整集生成的 `target.episode_id` 是剧本所属那一集的集 ID（与文件名 `episode_{集 ID}.json` 中的数字相同，取计划 `target.episode`），不是第几集。

### 点名重新生成视频单元

在参考生视频传 `video_units[].unit_id`：

| 操作 | 工具 |
|------|------|
| 重新生成单个视频单元 | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "scene", "ids": ["E1U2"]}, "force": true})` |
| 重新生成多个视频单元 | `mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "selected", "ids": ["E1U2", "E1U3"]}, "force": true})` |

一次调用完成入队并返回 durable batch；按返回的 `poll_after_seconds` 调用 `get_generation_batch`，直到 `done: true` 后再处理结果：

- 把点名视为强制重做，覆盖已有成片。
- 已有在途任务时不自动 force 重做；等待并读取其 batch 结果，避免对刚完成的目标再次付费提交。
- 只生成剧本中点名的自包含视频单元；未命中的 ID 记为 `blocked`，带 `generation_unit_not_found`。
- 调用中断后查询 durable batch；只把未成功的 ID 用 `selected`、`force: false` 重发，已完成项归 `skipped`。
- 结果按 `requested / succeeded / failed / blocked` 逐 ID 返回，
  结构与问题码见 `.claude/skills/generate-assets/references/generation-results.md`。

### 切换 current 版本

视频单元的 current 版本决定预览、剪辑与导出用哪一版。挑更好的版本时调用
`mcp__juling__select_video_version({"unit_id": "E1S01", "version": 2})`，立即生效，无需用户确认、不收费：

- 首轮审阅后，某单元的另一候选版本更好，改用它。
- 重新生成后验收，新版本不如旧版，改回旧版本。
- 版本号不存在时，按返回的 `params.available_versions` 重选。

### 视频与旁白

视频请求只看剧本：一律按视频单元的编排时长申请档位，准入、报价与恢复都与项目的旁白交付方式无关，
未配置 TTS 的项目照常生成与恢复视频。旁白配音在剪辑阶段按[旁白配音正文](narration-audio.md)单独生成。
`generate_videos` 没有 `narration_delivery` 参数，带上会被拒绝。

### 整批准入判定与档位确认

视频整批请求是**全有或全无**：准入 `admitted` 时整批入队，`blocked` 或 `confirmation_required` 时
**一个任务都不入队**。Web 与 Agent 走同一套准入与同一套请求选择语义，没有 Agent 专属的宽松通道。

参考生视频按视频单元的引用状态选择生效档位，把编排时长投影到模型支持的申请档位。申请档位不同于编排时长时
预检返回 `reference_duration_confirmation_required`，逐档位向用户说明涉及的视频单元、编排秒数、申请秒数
与变长/变短；确认后经 `confirmed_request_durations`（按 unit_id 记档位）让**原目标集合仍作为一批重发**：

```text
mcp__juling__generate_videos({"script": "episode_1.json", "target": {"scope": "episode", "episode_id": 1},
                               "confirmed_request_durations": {"E1U1": 8}})
```

要在提交前先把费用交给用户确认时（如[剪辑分支](timeline-editing.md)的勾选清单），带 `"preview": true` 预检：
同一份准入，不入队，返回逐视频单元的预计费用与档位变化。用户确认后正式提交时原样带上预检给出的
`confirmed_request_durations`，不会再收到档位确认。

被拒时逐视频单元报告 `unit_id`、`problem.code`、原因与 `problem.action`；通过的视频单元带
`generation_batch_admission_withheld`，其 `blocked_unit_ids` 指出是被谁挡住的，如实说明这层因果。
**不要把整批拆小去先跑通过的那一半**——那既绕开全有或全无，也会重复提交已经付过费的视频单元。
能力无法解析时把工具错误作为 blocker，先修复模型能力声明。

### 结果怎么读、怎么说

`task_state`（队列任务）、`provider_checkpoint`（供应商是否已提交）、`artifact_status`（产物
current / stale / missing / blocked）与 workflow 步骤状态互相独立，**分开陈述**：「任务成功」不等于
「当前产物有效」。`provider_checkpoint.submitted` 为真表示供应商侧很可能已计费；任务
`interrupted` 表示没有供应商裁决，一律按 `problem.action` 决定；该情形通常交回
`wait_for_task`（任务可能仍在跑并正常落地），不要自行改成 `retry`。

stale 产物照常可预览、可导出、可参与成片，服务端会复用、不会自动重生；是否重做由用户明确决定。
不自动删除、覆盖或重生任何已付费产物与历史版本。

## 工作流程

1. 加载项目和剧本，确认骨架与生成模式一致。
2. 分镜路线先用 `generate_videos(preview=true)` 检查时长、参考槽位、角色音频和前后邻镜。参考生视频检查单元正文和编排时长。
3. 调用 MCP 工具入队，处理准入拒绝与档位确认。
4. 展示结果，按用户选择点名重做不满意的分镜或视频单元。
5. 以工具写回的 `generated_assets.video_clip` 作为成片归属。

## Prompt 构建

比例由项目 `aspect_ratio` 决定，广告和短片默认 9:16，不在提示词里另设。正面描述目标画面、对白、环境声和动作音效，MiniMax 端会补充默认音画要求。避免在 `video_prompt` 用「增加、删除、去掉、修改、替换、改成、延长、续写」等祈使词，防止参考生视频被误判为已付费的视频编辑或延长任务。例如写「她穿着红色外套」。逐镜点明实际出镜角色、场景与动作，用资产图保持角色和道具一致。

让 MCP 工具按生成模式构建 Prompt：

- 分镜视频不传首尾帧。已有分镜参考图时按时间段绑定；否则首镜、换场景或换出镜人物时使用可用资产图。同场同人不重复补图；保留用户已移除的参考图设置。
- 参考生视频读取视频单元正文（`text`）与编排时长。
- 有声分镜的 `Voiceover` 和参考生视频单元的裸 `{旁白正文}` 都绑定项目人物「旁白」的参考音频。该角色仅画外发声，不生成或绑定人物图。
- 自动应用音频开关、角色发声归属与负面 Prompt 规则。

## 生成前检查

- 广告参考生视频首次生成前，有 `product_sheet` 时请用户确认与真品一致，只有原图时可继续。广告分镜视频用已通过商品保真审核的分镜参考图，不另外叠加商品图。
- 参考图含清晰人脸时，先提醒用户部分供应商可能拒绝。可用手部、背影、剪影、商品特写或空镜表达氛围。审核失败时按[供应商素材库规则](../../generate-assets/references/asset-generation.md#供应商素材库)向用户说明，由用户决定是否调整取景或使用支持该素材的供应商。若人脸已在实际送出的商品原图或 `product_sheet` 中，请用户裁剪或更换原图后重新上传，单改分镜构图不会改变提交的参考图。
- `reference_video` 按正文首次提及顺序解析参考图，资产有标准参考图时只用该图，否则用全部原图。同名依次归入商品、角色、场景、道具。`@[角色]{台词}` 表示角色发声，`{台词}` 表示无归属旁白。每单元只容纳一种发声归属或无人声，切换归属时拆成连续单元。
- 若超槽位且 `repair=fuse_storyboard_references`，先为该分镜调用 `generate_storyboards` 并传 `fuse_for_video=true`，完成后重试。仍超限或 `repair=split_storyboard` 时按下文拆镜。

按项目生成模式检查：

- `storyboard_video_slots_exceeded` / `storyboard_video_duration_exceeded`：先按一镜头一张融合图计算，不删人景物或台词。仍超限时读取剧本 revision，以 `patch_episode_script` 的 `split` 增加相邻分镜；保持原动作、发声顺序和镜头归属，把每个新分镜的时间轴从 0 秒重排。拆出的连续段不要标 `segment_break`。优先用端点允许的较长时长（最多 20 秒），保留剧情需要的 0.5 秒边界，不把子镜头逐个拆成视频；不足 4 秒由服务端追加最后一帧定格。
- `storyboard_video_fusion_required`：核对缺图时间段与 `reference_image_ranges`，只为已选时段融合；空数组不补图，超槽位时按诊断拆分或调整视频引用。执行 `mcp__juling__generate_storyboards({"script":"episode_1.json","segment_ids":["E1S05"],"fuse_for_video":true})` 后重做预检。
- `storyboard_video_voice_required`：为被点名的说话人准备参考音频。缺「旁白」时先登记该画外角色（无需资产图），再用 `generate_character_reference_audio` 生成样本并等待完成。不要借用其他角色的声音。`storyboard_video_previous_required`：先生成或等待同一连续段的上一镜，不跳过相邻引用。
- `reference_narrator_audio_required` 同样先补「旁白」样本；`reference_narrator_audio_unsupported` 须切换到接受独立参考音频的模型。
- 参考生视频：每个目标视频单元有非空正文、合法编排时长、单一发声归属，且未标记 `needs_replan`。
- reference：参考图由服务端在执行期从正文 `@[名称]` 的首次提及顺序解析；未登记的提及只产生警告、不阻断入队，让服务端按 `max_reference_images` 裁剪。
- reference：输出路径为 `reference_videos/{unit_id}.mp4`。
