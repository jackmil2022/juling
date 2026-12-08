---
id: asset/sheet
category: asset
title: 资产图
description: 角色、角色衍生、场景、道具与商品资产图的完整提示词。
stage: asset_sheet
invoked_by:
  kind: generation_task
  name: asset
applies_to:
  asset_type:
  - character
  - character_derivative
  - scene
  - prop
  - product
slots:
  asset_type: 资产类型
  name: 资产名称，衍生为空
  description: 外观描述或相对本体的变化
  style: 项目画风
  style_description: 项目风格描述
  show_style: 是否显示项目画风，角色衍生与商品使用原图风格
  wide: 画布是否适合四格横排
protected: false
---
{% if show_style %}
{{ partial("shared/media_style") }}
{% endif %}

{{ variant("asset/sheet/title", asset_type) }}

{{ description }}

{{ variant("asset/sheet/layout", asset_type) }}

{{ variant("asset/sheet/guard", asset_type) }}

{{ partial("shared/image_requirements") }}
