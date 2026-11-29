# 在剧灵中编写 H3 视频提示词

- 文生视频和首尾帧引导读取[官方基础模式指南的简体中文译文](base.txt)。按时间顺序写镜头构图、主体动作、运镜和切点，区分对白、动作音效、环境声与需要的配乐。首尾帧模式要写明从起始姿态到结束状态如何自然过渡。
- 带参考图、视频或音频时读取[官方全参考模式指南的简体中文译文](ref.txt)。明确每个实际附件用于保留身份、构图、动作、声音或衔接，以及对应内容出现的时段。续拍从上一段末尾接起动作，并交代衔接处的机位和声音。
- 创作时保留剧灵的 JSON 字段、项目语言、分镜时长、台词和 `@[名称]` 绑定。官方示例的输出标题用于组织描述，按剧灵要求写入 `video_prompt.action` 或自包含单元 `text`。参考生视频路线需要引用本集已生成单元时，按工具提示独立声明 `参考视频：E1U1`，正文仅引用已确认的槽位。正式请求由剧灵渲染云端编号或 Director 的 `<Picture 1>`、`<Video 1>`、`<Audio 1>`。
- 以 `get_video_capabilities`、生成预检和最终提示词预览核定当前端点的时长、附件类型和槽位。实际生成调用剧灵视频工具，沿用项目端点与队列。

## 角色心声

- 明确属于某个角色、但没有说出口的内心独白，写成该角色的 `off-screen voiceover`，不要写成角色对话或无归属的叙述旁白。
- 角色身份与 `private inner monologue` 说明放在 `<d>` 外；`<d>` 内只放原文发声内容。每段后明确该角色嘴唇始终闭合，例如：

  ```text
  Xu Yu (S1)'s private inner monologue is heard as an off-screen voiceover: <d>[Chinese] 完了，被发现了。</d> while Xu Yu's lips remain completely closed.
  ```

- 只在原文或上下文能明确确定心声主体时绑定角色；不能仅凭同场出现或镜头位置猜说话人。主体不明时保留无归属 voiceover，或向用户确认。对白、心声和旁白内容及标点逐字保留。

中文示例用于对照阅读。固定英文格式、模型字段、参考标签及画面文字或对白等逐字内容按原文保留。实际生成沿用剧灵的字段和项目语言约定。

[官方技能中文全文](official-skill.md)译自 `MiniMax-AI/MiniMax-H3@199b7d0e1fd95e7b3eafa8c15eca692534142427`。当前 `SKILL.md` 和本页为剧灵适配。许可证见 [LICENSE](../LICENSE)，来自 MiniMax 链接的 `MiniMaxAI/MiniMax-H3@12253298adb81e36757eabebb81d2ba1c0cc70cc`。
