---
id: storyboard/image_reference_use
category: image
title: 图像参考槽位用途
description: 按附件角色规定参考图的使用范围，供分镜参考图和宫格生成使用。
stage: storyboard_image
invoked_by:
  kind: generation_task
  name: storyboard
applies_to: {}
slots:
  role: 参考图用途标志，仅对应的角色为真
protected: false
---
{% if role.previous_storyboard %}
上一镜的参考图，只参考构图与色调；人物和物件以本镜正文为准。
{% elif role.product %}
商品参考图。保持商品外形、结构比例、材质、配色和可见标识一致；位置、视角和露出程度按正文。
{% elif role.character %}
角色参考图。保持面孔、发型、体态和服装一致；姿态、朝向和站位按正文。
{% elif role.scene %}
场景参考图。参照空间布局、环境材质和背景地标，把人物和道具放入同一空间。
{% elif role.prop %}
道具参考图。参照形状、比例和材质；持握、放置及与人物的尺度关系按正文。
{% else %}
补充参考图，按正文指定的用途使用。
{% endif %}
