---
id: storyboard/video_reference_use
category: video
title: 分镜视频参考图用途
description: 按资产类型声明分镜视频参考图的用途。
stage: storyboard_video
invoked_by:
  kind: generation_task
  name: video
applies_to: {}
slots:
  slot: 按真实附件顺序计算的参考图编号
  name: 资产登记名
  use: 四类资产的用途标志，仅对应类型为真
protected: false
---
{{ slot }}是{%- if use.character %}角色「{{ name }}」的脸、发型与服装参考
{%- elif use.scene %}场景「{{ name }}」的空间布局、朝向与环境参考
{%- elif use.prop %}道具「{{ name }}」的形状、材质与细节参考
{%- elif use.product %}商品「{{ name }}」的外观、比例与正反面参考
{%- endif %}。
