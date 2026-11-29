---
name: h3-prompt-writing
description: 为 MiniMax H3 编写 T2VA、I2VA、FL2VA、L2VA 和 Ref2VA 视频生成提示词。适用于将多模态需求改写成 H3 提示词结构，编写 integrated_multimodal_description、overall_soundscape 和 non_diegetic_music，对齐关键帧，或定义图像、视频、音频的参考标签时。
compatibility: 可用于任何能读取本地文件的 Agent，无需外部 API 调用、MiniMax Hub 工具或专有运行时。agents/openai.yaml 只提供可选的 ChatGPT/Codex 界面元数据，技能也可用于其他平台的 Agent。
---

# H3 提示词编写

## 工作流程

1. 识别输入模式：T2VA、I2VA、FL2VA、L2VA，或全参考模式 Ref2VA。
2. 对于基础的文本或关键帧模式，读取 `base.txt`，按其最终提示词结构编写。
3. 对于全参考模式，读取 `ref.txt`，按其六段式格式改写。
4. 严格保留所选指南的字段名、章节顺序、标签和时间标记格式。

## 基础模式

- T2VA：从文字构建完整的音画时间线。
- I2VA：以首帧为起点，向后发展动作与画面。
- FL2VA：描述从首帧到尾帧的连续路径。
- L2VA：推断合理的开场，并逐步衔接到提供的尾帧。

按 `base.txt` 所示顺序使用 `integrated_multimodal_description`、`overall_soundscape` 和 `non_diegetic_music`。

## 全参考模式

Ref2VA 的改写按顺序使用 `subject_definitions`、`summary`、`retention_analysis`、`detailed_description`、`overall_soundscape` 和 `non_diegetic_music`。所有段落中的参考标签保持一致。

参考标签规则、保留分析和完整示例见 `ref.txt`。

## 输出规则

- 用英文写改写段落。台词、歌词及场景中可见的文字保留原有语言。
- 每个镜头都要写明构图、主体、环境、动作、相机、声音，以及参考内容出现的准确位置。
- 避免把描述写成情节摘要、使用未定义的参考标签，或使用与要求时长不符的时间标记。

## 改善效果的建议

- 描述的总时长始终与要求的视频时长一致（4–15 秒）。
- 同一参考标签在所有段落中保持一致，例如 `<Picture 1>`、`<Video 1>`、`<Audio 1>`。
- 优先使用具体的视觉及听觉细节，少用「电影感」「好看」等抽象词。
- 使用关键帧时（I2VA / FL2VA / L2VA），清楚写明首帧、尾帧或二者如何衔接时间线。
