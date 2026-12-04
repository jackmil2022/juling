---
name: adapt-custom-endpoint
description: 接入采用 JSON 提交后轮询协议的图片或视频供应商，或编写、验证、测试、保存自定义调用端点定义。也用于明确要求通过 MiniMax CLI（mmx）与模型对话、生成海螺视频、合成语音、转录音频、理解图像、联网搜索，或管理认证、配额、配置及工具定义。
---

# 适配自定义调用端点

执行前，用 Read 读取当前任务对应的正文。路径相对于项目内的 `.claude/skills/adapt-custom-endpoint/`。

- **自定义端点**：读取[端点编写、校验、测试与保存](references/endpoint-setup.md)。编写或修正定义时按正文另读[定义格式](references/definition-format.md)。
- **MiniMax CLI**：读取[多模态命令与配置](references/minimax-multimodal-toolkit.md)。H3 图像和视频用 [H3 技能](../h3-prompt-writing/SKILL.md)，音乐或播放列表用 `video-production`，GIF 贴纸用 `generate-assets`。
