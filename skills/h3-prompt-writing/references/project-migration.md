# 修复项目数据升级

用户明确要求处理升级失败或发送 `/h3-prompt-writing migration` 时执行修复。编排遇到同一阻断时，可先按下文读取并说明问题，取得修复授权后继续。若命令带附加要求，按用户指定的范围处理。

1. 读 `get_workflow_plan`。`blockers[].code` 为 `project_migration_failed` 时，失败原文在 `reason`；结构化 `episode`、`file`、`violation` 在 `problems[].params.details` 或 `next_action.args.details`。用 `get_project_content`、`list_project_files` 等只读工具核实根因。逐条向用户说明集标题和播出位置、文件及违反的约束。
2. 只修正有证据的项目字段、集元数据或资产命名。升级阻断期可用的修复工具为 `patch_project`、`patch_episode_meta`、`rename_asset`、`merge_asset`，按各工具的版本与确认要求执行。保留源文、用户产物和无法确定的内容。生成与正式脚本写入会被阻断，不直接写文件。按需查阅[项目管理工具](../../manage-project/references/project-management.md)。
3. 调用幂等的 `retry_project_migration` 并检查回执。成功则使用返回的制作计划，只有编排仍在用户授权范围内时才按新 `next_action` 推进。失败时检查新明细，有可安全修复的新问题再处理。无法处理或需要用户决定时，报告具体集、文件、约束和已执行的修复，停止空跑重试。
