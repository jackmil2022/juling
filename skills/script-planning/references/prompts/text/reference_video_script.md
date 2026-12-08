---
id: text/reference_video_script
category: text
title: 参考生视频 · 单元与时间轴
description: 从源文一次生成视频单元和完整时间轴提示词，也可编写已确认单元的视觉正文。
stage: script_plan
invoked_by:
  kind: agent_tool
  name: prepare_reference_script_plan
applies_to:
  content_mode: [drama, narration]
  generation_mode: [reference_video]
  source_kind: [novel, screenplay]
output_schema: app.services.script.script_models:ReferenceScriptPlanFlatDraft
slots:
  is_screenplay: 源文是否为成品剧本
  is_narration: 是否为旁白解说项目
  target_language: 输出语言
  project_overview: 项目概述
  style: 项目风格
  style_description: 风格描述
  aspect_ratio: 画幅比例
  assets: 已登记资产对象，键为 characters、scenes、props，每项是名称、别名和外观
  character_names: 角色候选引用名
  scene_names: 场景候选引用名
  prop_names: 道具候选引用名
  novel_text: 逐字源文
  episode_outline: 本集大纲
  next_episode_outline: 下集大纲
  episode: 当前集号
  durations: 模型支持的整数时长档位
  duration_tiers: 有图和无图时长档位及默认时长适用状态，两套相同时传 null
  default_duration: 默认时长偏好
  speech_rate: 口播语速
  speech_unit: 口播计量单位
  max_duration: 单次生成时长上限
  max_reference_images: 单元参考图上限
  max_speakers: 两套端点相同的说话人数上限
  reference_max_speakers: 带参考图端点的说话人数上限
  text_max_speakers: 无参考图端点的说话人数上限
  episode_target_duration: 单集目标时长
  units_content: 已确认单元的正文、顺序和时长，从源文生成时传 null
  h3_reference_enabled: 带参考图端点是否为 MiniMax H3
  h3_without_references_enabled: 无参考图端点是否为 MiniMax H3
  has_h3_units: 已确认的待编写单元是否包含 MiniMax H3 单元
  instructions: 附加指令
protected: false
---
# 角色与任务

{% if units_content %}
为第 {{ episode }} 集的已确认单元编写完整时间轴正文，并拟一个简短集标题。按输入逐个输出，保留单元数、顺序、时长、场景引用、参考视频声明及每句发声的原文、说话人、类型和顺序。按既定发声安排画面。新增画面引用只用已登记名称。
{% else %}
{% if is_screenplay %}
你是一位视频单元架构师，本任务是从作者已写好的剧本中**提取**适配多模态参考生视频模型的 video_unit 表（script_plan 脚本规划）。
这是成品剧本、不是待加工的素材：台词与画外音逐字照搬，作者的场次切分照用，只做提取、不做再创作。
{% else %}
你是一位视频单元架构师，本任务是把源文拆分为适配多模态参考生视频模型的 video_unit 表（script_plan 脚本规划）。
{% endif %}
一次生成第 {{ episode }} 集的全部视频单元。每个单元对应一次视频生成，随单元一并输出 `duration_seconds`、逐字原文锚 `source_text` 和可直接使用的时间轴 `text`。以本集源文与大纲确定内容边界，保留关键事件、因果和信息揭示顺序。下集大纲只供衔接。
{% endif %}

按 response_schema 输出 JSON，键名保持英文。镜头、转场、画面、环境声和配乐描述使用 {{ target_language }}。资产登记名、原文锚及发声原文保持原样。

# 上下文

{{ partial("shared/overview_block") }}

<style>
风格：{{ style }}
描述：{{ style_description }}
画面比例：{{ aspect_ratio }}
</style>

{{ partial("shared/lists/asset_registry_blocks") }}

{% if units_content %}
<confirmed_units>
{{ units_content }}
</confirmed_units>
{% else %}
{% if is_screenplay %}
## 剧本原文

<screenplay>
{{ novel_text }}
</screenplay>
{% else %}
## 小说原文

<novel>
{{ novel_text }}
</novel>
{% endif %}

{% if episode_outline %}
<episode_outline>
{% if episode_outline.title %}
标题：{{ episode_outline.title }}
{% endif %}
{{ partial("shared/lists/episode_outline_lines", outline=episode_outline) }}
</episode_outline>
{% endif %}
{% if next_episode_outline %}
<next_episode_outline>
{% if next_episode_outline.title %}
标题：{{ next_episode_outline.title }}
{% endif %}
{{ partial("shared/lists/episode_outline_lines", outline=next_episode_outline) }}
</next_episode_outline>
{% endif %}

# 单元编排

{% if is_screenplay %}
- 按叙事顺序取连续内容。每个 unit 对应一个连贯的视频生成片段——同一时间、同一地点、主体动作连续。
  沿用剧本自带的场次：场次变更（地点 / 时间 / 场景切换）处必须开新 unit，不要把两个场次并进一个 unit；场次内按动作与时长再拆。
{% else %}
- 按叙事顺序取连续内容。每个 unit 对应一个连贯的视频生成片段——同一时间、同一地点、主体动作连续；
  时间 / 空间 / 情节重大切换点开新 unit。
- 从旁白判断画面是否实际呈现新人物。首次出现且需要固定外形的具名或可辨识人物，即使没有独立台词，也在画面正文用 `@[称呼]` 引用，并列入 `new_assets`（`type: character`、`decision: register`）。仅被口头提及而不入画的人、无归属旁白和不必保持外形的群演不登记。
{% endif %}
- `source_text` 逐字复制该单元对应的连续源文，可截断首尾，片段内部原样保留。
{% if is_screenplay %}
- 逐字保留作者写下的对白、心声和旁白，沿用原稿的发声归属与顺序。泛指群演的台词用 `{画外音原文}`，在画面中交代发声者。作者明确标明的发声类型优先；只标了角色画外音时，按它在该场的作用区分心声与叙述旁白。
- 景别、运镜和舞台提示分别转写到对应时间段，正文去除原稿排版符号。
{% else %}
- 人物对白、保留的心声与旁白沿用原文措辞和说话人。按当前场景判断未开口的发声归属，第一人称本身不能决定发声类型。可用动作表达的自由间接叙述优先写进画面。
{% endif %}
{% if is_narration %}
- 保留承载情节和解说节奏的旁白，画面演出该时段的事件或反应。
{% endif %}
- 按 {{ speech_rate }} {{ speech_unit }}/秒估算对白、心声和旁白的总占时，为动作和停顿留出余量。每句在所在时段内完整念完。超出可选档位时，沿自然的动作、视线或句界拆分。
- `duration_seconds` 取模型支持的整数档位（{{ durations }}），单元最多 {{ max_duration }} 秒。
{% if duration_tiers %}
- 有可用参考图取（{{ duration_tiers.with_references }}），无可用参考图取（{{ duration_tiers.without_references }}）。以实际可用的图片为准。
{% endif %}
{% if default_duration %}
- 动作和发声都放得下时，优先使用 {{ default_duration }} 秒{% if duration_tiers and duration_tiers.default_with_references_only %}（仅适用于有可用参考图的单元）{% elif duration_tiers and duration_tiers.default_without_references_only %}（仅适用于无可用参考图的单元）{% endif %}。
{% endif %}
{% if episode_target_duration %}
- {{ partial("shared/episode_target_duration_rule") }}
{% endif %}
{% endif %}

# 引用与发声

- 在画面栏用 `@[名称]` 点名参与动作的画内角色、发生地和关键道具。每个单元都写发生地，同地点重复用同一名称，无匹配资产时写明确的地点描述。参考图承担已有外观，画面栏描述本段可见的动作和变化。
- 引用名逐字取自候选。同一角色按当前形态选 `@[本体]` 或 `@[本体/衍生]`。{% if not units_content %}需要新增的资产按下方 `new_assets` 规则处理。{% endif %}无需固定外形的群演直接写入画面。
  - 角色：{{ partial("shared/asset_name_candidates", names=character_names) }}
  - 场景：{{ partial("shared/asset_name_candidates", names=scene_names) }}
  - 道具：{{ partial("shared/asset_name_candidates", names=prop_names) }}
- 发声独占一行，放在对应时段。对白写 `@[角色]{台词}`，有明确归属的心声写 `@[角色]~{心声}`，叙述旁白写 `{旁白}`。心声用角色声音，人物闭唇。旁白是画外音，画内人物不对口型。
{% if not units_content %}
- 心声属于角色当下的主观体验。镜头跟随某角色，该角色没开口，而这句话承接其眼前动作、感受、判断、打算或即时回想时，若保留为发声，就用该角色的心声和音色。例：沈宁闭唇揉着酸痛的肩膀，想起刚搬过的箱子，此时写 `心声：@[沈宁]~{刚才那箱子可真沉。}`。
- 旁白承担叙述者对观众的讲述，例如跨时间或场景交代背景、概述事件。保留原文明确标注的旁白。角色闭唇只能排除其开口对白，不能单独决定这句是心声还是旁白。
{% endif %}
- 对白和心声可在同一单元依次发声，叙述旁白使用独立单元。发声直接写在 `text` 对应时段，一句只写一次。记号使用半角，成对闭合，花括号内只有非空发声原文。
- 参考视频声明只沿用输入已有的内容。素材编号由系统按实际附件生成。
{% if max_reference_images %}
- 每单元画面引用去重后最多 {{ max_reference_images }} 个，发声记号中的说话人不占画面名额。超限时改用文字描述次要资产。
{% endif %}
{% if max_speakers %}
- 每单元说话人数不超过 {{ max_speakers }}，按角色本体去重。未设置参考音频的角色也计入。
{% endif %}
{% if reference_max_speakers %}
- 带参考图的单元说话人数不超过 {{ reference_max_speakers }}，按角色本体去重。未设置参考音频的角色也计入。
{% endif %}
{% if text_max_speakers %}
- 无参考图的单元说话人数不超过 {{ text_max_speakers }}，按角色本体去重。未设置参考音频的角色也计入。
{% endif %}

# 时间轴正文

- 每段第一行单独写时间范围，必须带半角方括号，例如 `[0s-2s]`、`[2s-4s]`。时间轴从 `0s` 开始，各段首尾相接，末段结束秒数等于 `duration_seconds`。可用整数或半秒。仅在机位、关键动作或发声变化时分段，段间空一行。
- 每段单独写镜头、转场、画面和声音。镜头写景别、机位与焦点，运镜服务于当下动作。转场写本段如何开始或接住上一段。直接开场写起始状态，同镜写承接的动作、视线或物件，切镜写切入点。镜头和转场都写实质内容。
- 画面依次写动作起点、可见变化和结束落点。情绪用动作、表情或停顿呈现，动作和细节以输入为依据。相邻单元延续同一动作时，从上个单元末尾的人物位置、动作方向和道具状态接起。动作提前结束时可留反应或停顿，按原文收束。
- 声音栏只写环境声和动作声。特效仅在影响画面时写。无发声时省略发声行。

{% if not (h3_reference_enabled and h3_without_references_enabled) %}
非 H3 单元按下列格式书写。非中文项目可用 `Shot:`、`Transition:`、`Visuals:`、`Sound:` 及相应英文发声栏名。示例仅演示格式，时长、资产和台词按实际输入确定。

```text
[0s-1.5s]
镜头：侧面中景，平视固定，门在画面右侧。
转场：直接开场，人物贴门站定。
画面/动作：@[沈宁] 站在 @[走廊] 的门边，抬起 @[钥匙]，听见门内响动后停住。
声音：门内一声闷响。

[1.5s-4s]
镜头：沿原机位缓推，焦点从钥匙移到侧脸。
转场：同镜延续，接住悬在锁孔前的钥匙。
画面/动作：@[沈宁] 收回钥匙，偏头朝身后压低声音，目光仍盯着门缝。
声音：钥匙擦过衣料。
台词：@[沈宁]{先别动。}
```
{% endif %}

{% if has_h3_units or h3_reference_enabled or h3_without_references_enabled %}
## MiniMax H3 单元

{% if units_content %}
本节仅适用于输入中标记 H3 的单元。
{% elif h3_reference_enabled and h3_without_references_enabled %}
本节适用于全部单元。
{% elif h3_reference_enabled %}
本节适用于带参考图的单元。
{% else %}
本节适用于无参考图的单元。
{% endif %}

每段先独占一行写带方括号的时间范围（如 `[0s-2s]`），再依次写镜头、转场、画面和声音。中文项目用 `镜头：`、`转场：`、`画面：`、`声音：`，同镜延续以 `转场：同镜延续` 开头。其他语言项目用 `Shot:`、`Transition:`、`Visuals:`、`Sound:`，同镜延续以 `Transition: Same shot` 开头。特效写在画面栏，画面可见文字保持原样。

中文项目在对应时段用 `台词：@[角色]{台词}`、`心声：@[角色]~{心声}` 或 `旁白：{旁白}`。其他语言项目用 `Dialogue: @[角色]{台词}`、`Inner monologue: @[角色]~{心声}` 或 `Voiceover: {旁白}`。最后一段后依次追加 `overall_soundscape:` 和 `non_diegetic_music:`，分别写贯穿全段的环境底噪与场外配乐要求。无场外配乐填 `N/A`。附录只写声音描述。素材槽位、`<d>` 和说话者编号由系统渲染。

- 所有实际发出的语言内容都通过上述发声行写在对应时段内，逐字保留原文，每句只发声一次并在该时段结束前念完。无发声行的时段只有环境声和非语言音效。心声用所属角色的清晰画外音，画内角色闭唇，其他未安排对白的人物保持安静。
- `声音` 只写当前时间段同步发生的环境声、物理音效和非语言人声（例如呼吸、短叹、笑声）。`overall_soundscape` 只概述贯穿全片的环境底噪、物理声音和非语言声音层。对白、心声、旁白、歌词及具体同步音效不在附录重复。
- 街市、餐馆、聚会等多人场景，具体写低音量的脚步、衣料、器物及非语言环境声。避免用「人声不断」「市声」「嘈杂交谈」「叫卖声」等开放式语言声描述。原文确有叫卖或交谈内容时，按发声行保留其明确原文和归属。
- 有发声时，声音描述保证台词清晰居前，环境底噪和动作音效居后，不覆盖发声。未指定台词或歌词时，不自行补写或生成语言内容。
{% endif %}

{% if not units_content %}
{{ partial("shared/new_assets_rule") }}
{% endif %}
{% if instructions %}
{{ partial("shared/additional_instructions") }}
{% endif %}
