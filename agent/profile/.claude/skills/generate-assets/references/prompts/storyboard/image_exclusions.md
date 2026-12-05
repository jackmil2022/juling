---
id: storyboard/image_exclusions
category: image
title: 图像排除项兼容
description: 将旧图像提示词中的排除项写成正文指令。
stage: storyboard_image
invoked_by:
  kind: generation_task
  name: storyboard
applies_to: {}
slots:
  exclusions: 从正文提取并合并的排除项
protected: false
---
Keep the image free of {{ exclusions }}.
