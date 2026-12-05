---
id: provider/minimax_positive
category: provider
title: MiniMax 正向画面与声音要求
description: 按媒体类型和已有排除项，补充 MiniMax 使用的正向要求。
stage: provider_adapter
invoked_by:
  kind: provider_adapter
  name: minimax
applies_to: {}
slots:
  video: 是否为视频模型
  clarity: 是否补充清晰度要求
  anatomy: 是否补充人体结构要求
  stability: 是否补充画面稳定性要求
  texture: 是否补充纹理要求
  exposure: 是否补充曝光要求
  identity: 是否补充角色区分要求
  audio: 是否补充对白清晰度要求
protected: true
---
{% if video %}
画面仅呈现正文指定的视觉元素与参考素材自带的文字、标识。声音聚焦正文指定的旁白、对白、环境声和动作音效。
{% else %}
画面干净完整，只呈现正文指定的视觉元素与参考素材自带的文字、标识。
{% endif %}
{% if clarity %}
画面清晰，主体对焦准确，细节锐利。
{% endif %}
{% if anatomy %}
人物比例自然，双手结构准确，手指数量自然。
{% endif %}
{% if stability %}
画面稳定，运动连贯，曝光和色彩一致。
{% endif %}
{% if texture %}
主体和背景纹理清晰。
{% endif %}
{% if exposure %}
曝光均衡，亮部和暗部保留层次。
{% endif %}
{% if identity %}
每位角色具有独立可辨的外貌和着装，同一角色在镜头中保持身份一致。
{% endif %}
{% if audio %}
对白清晰，音量平稳。
{% endif %}
