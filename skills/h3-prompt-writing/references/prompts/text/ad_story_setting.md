---
id: text/ad_story_setting
category: text
title: 广告故事设定
description: 向创作 Agent 交付广告故事设定任务及素材，结果回填界面草稿。
stage: source_overview
invoked_by:
  kind: user_action
  name: ad_story_setting
applies_to: {}
slots:
  skill: 负责广告故事设定的技能名
  target_language: 项目内容语言
  target_duration: 广告目标时长（秒）
  brief: 创作灵感正文
  products: 已登记商品资料
protected: false
---
/{{ skill }} ad-setting
按 `.claude/skills/{{ skill }}/references/ad-story-setting.md` 完成任务并提交草稿。
<target_language>{{ target_language }}</target_language>
<target_duration_seconds>{{ target_duration }}</target_duration_seconds>
<brief>{{ brief }}</brief>
<products>{{ products }}</products>
