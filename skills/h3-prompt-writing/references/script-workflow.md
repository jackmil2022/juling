# 脚本任务与参数

编写提示词、修改正式脚本、生成广告整稿或修复草稿和引用时，用 Read 读取[脚本编写与修复](script-authoring.md)。

[生成模式](generation-modes.md)说明参考图生视频和参考生视频的数据结构、适用范围、提示词语言与时长约束。

单集脚本规划统一由主 Agent 按 [script-planning 技能](../../script-planning/SKILL.md) 直接执行。正式脚本提示词可由 `create-episode-script` 编写。保留已注册的脚本规划子智能体兼容既有项目流程。

## 界面命令

`script` 后接一行 JSON 任务参数，其中 `instructions` 和 JSON 后续行都是用户的附加要求。自然语言请求按相同模式处理。`episode_id` 是集 ID，不是播出位置。用回执确认完成；工具返回排队时跟踪任务到最终结果再报成功。

- `mode: "plan"`：读取 [script-planning 技能](../../script-planning/SKILL.md)，原样转交任务参数及附加要求，主 Agent 直接执行。
- `mode: "author"`：可选 `entry_ids` 划定条目，省略即全部待编写。`rewrite: false` 只补缺，分镜视觉层由 Agent 按正文编写并提交校验；`unit_mode: true` 或 `rewrite: true` 用 `generate_episode_script`。显式重写遇到覆盖清单时先转述并等用户同意，再用清单 `revision` 作为 `overwrite_revision` 重试。
- `mode: "draft"`：传 `episode_id`、`doc_type`，可带 `existing_revision`。按正文的草稿流程重新读取违约、修复并采用。若已无违约，只按所读版本采用；收到版本冲突时停止。
- `mode: "repair-references"`：只处理 `unit_id` 指定的脚本规划单元，见正文的「修复脚本规划单元引用」。
- `mode: "ad-create"`：核对尚无正式脚本，根据已保存的故事设定、创作灵感、商品和目标时长，调用 `generate_episode_script` 生成整份脚本。已有脚本或工具拒绝时停止。
- `mode: "ad-regenerate"`：按整份重做流程，透传界面已确认的 `overwrite_revision`，加 `regenerate: true`。版本不符时停止，不自动换用新版本。广告生成与重做成功后结束，不发起图片或视频生成。
