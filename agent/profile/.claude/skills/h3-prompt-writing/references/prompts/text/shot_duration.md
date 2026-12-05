---
id: text/shot_duration
category: text
title: 单分镜时长约束
description: 按已选视频模型的能力声明单分镜合法时长和软偏好。
stage: prompt_authoring
invoked_by:
  kind: agent_tool
  name: generate_episode_script
applies_to: {}
slots:
  minimum: 连续时长区间下界，离散秒数时为空
  maximum: 连续时长区间上界，离散秒数时为空
  durations: 以逗号分隔的离散秒数，连续时长时为空
  default_duration: 偏好的默认秒数文本，未设置时为空
protected: false
---
时长：{%- if durations %}从 [{{ durations }}] 秒中选择
{%- else %}{{ minimum }} 到 {{ maximum }} 秒间整数任选
{%- endif %}，{%- if default_duration %}默认 {{ default_duration }} 秒
{%- else %}按内容节奏自行决定
{%- endif %}
