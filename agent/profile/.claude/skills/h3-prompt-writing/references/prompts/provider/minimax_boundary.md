---
id: provider/minimax_boundary
category: provider
title: H3 首尾帧构图
description: 声明实际首尾帧参考的构图与主体要求。
stage: provider_adapter
invoked_by:
  kind: provider_adapter
  name: minimax
applies_to: {}
slots:
  slot: 实际参考素材编号
  first: 素材是否用于开场
protected: true
---
{{ slot }} {{ '匹配开场' if first else '匹配结尾' }}的构图与主体。
