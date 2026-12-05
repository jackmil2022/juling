---
id: provider/minimax_continuity
category: provider
title: H3 相邻视频衔接
description: 按相邻视频的位置，描述接缝处的动作与视听连续性。
stage: provider_adapter
invoked_by:
  kind: provider_adapter
  name: minimax
applies_to: {}
slots:
  slot: 实际参考视频编号
  previous: 素材是否来自上一镜
protected: true
---
{{ slot }} {% if previous %}是上一镜的续接依据。本镜从它最后一帧的状态起步，在上一镜的基础上沿时间向后扩展新动作，形成无缝衔接。若本镜的开场描述与上一镜末尾冲突，接缝处优先延续上一镜的状态，再自然过渡到本镜指定的动作和机位{% else %}是下一镜的衔接目标。本镜结尾自然过渡到它第一帧的状态{% endif %}。保持人物和物体的位置、比例、姿态、视线、动作方向与速度连续，机位、景别、构图、光线和色调逐步协调，环境声和对白音量平滑延续。动作与镜头运动顺势连接，避免突变和硬切，不重演参考片段。
