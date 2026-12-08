"""参考生视频路径的三段论渲染：unit 内容 + 资产表 + 能力档 → 发给视频模型的 prompt。

第一段（主体绑定 + 声音声明）与第三段（风格块 + 负向约束）在渲染期机械生成，不依赖 LLM 自觉；
整段提示词由内置模版 ``reference_video/unit`` 渲染，前两段由本模块产出槽位值。渲染是纯函数、
结果不落盘，存量内容无需迁移即获得新渲染。

三段分工：

- **第一段**：``<X>@图片N`` 简式绑定（图片编号 = 随请求发出的参考图顺序）+ 声音声明集中
  声明区（``<X>的台词音色参考 @音频N，只取音色、语速与情绪，台词以正文为准，声音特征：…``）。听得到声音的 A/B 类均注入声音特征，
  两条无声路径（模型不产音的 C 类、本集关闭音频）都不注入
- **第二段**：单元正文 + 发声记号（角色台词为 ``<X>说 {台词}``，无归属旁白保留为裸 ``{台词}``），
  由视频模型直接生成对应声音
- **第三段**：共享风格块 + ``Avoid`` 行（视频负向提示词，本路径的反向约束全部由它承担）；
  画面里有两个及以上不同角色时追加分身或双胞胎排除项。带商品参考图时其后再接商品高保真声明

所有创作类型的输入均是 unit 正文这一段自由文本，正文只写第二段；主体绑定与参考图顺序都经
``@[X]`` mention 解析派生（:func:`render_unit_prompt`）。正文里的时间段相对于单元起点，
实际生成时长仍走请求字段。
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, replace, field
from pathlib import Path
from typing import Any

from app.services.prompts.minimax import h3_reference_slot, is_minimax_h3_video, minimax_media_prompt, split_h3_video_references
from app.utils.content_digest import canonical_json_digest
from app.utils.schema_guards import is_int
from app.services.project.asset_types import BUCKET_KEY, NARRATOR_CHARACTER, asset_name_comparison_key, is_audio_only_character, normalize_asset_bucket, resolve_asset_key
from app.services.prompts.prompt_style import normalize_style_value
from app.services.prompts.prompt_templates.builtin import builtin_templates
from app.services.references.reference_catalog import ReferenceCatalog, build_reference_catalog
from app.services.script.reference_video.script_preview import (
    WARN_UNREGISTERED_MENTION,
    derive_utterances,
    derive_voice_bindings,
)
from app.services.script.reference_video.text_parser import (
    H3_AUDIO_SECTION,
    UNIT_TIME_RANGE,
    SpeechMark,
    derive_references_from_text,
    extract_mentions,
    format_prompt_timeline,
    render_matched_mentions,
    render_mentions_as_subjects,
    resolve_references,
    split_speech_line,
)
from app.services.script.reference_video.voice_settings import VoiceRenderSettings
from app.services.script.script_models import ReferenceResource
from app.services.speech.audio_utils import resolve_audio_ref_path

#: 角色参考音频的项目内固定目录（与上传 / TTS 样本落盘口径一致）。
ASSET_AUDIO_SUBDIR = "characters/refs_audio"


def reference_prompt_assembly_revision(unit: dict) -> str:
    return canonical_json_digest({
        key: unit.get(key) for key in (
            "text", "duration_seconds", "pending_authoring", "needs_replan", "assembled_video_prompt",
        )
    })


def _character_bucket(project: dict) -> dict[str, Any]:
    """项目角色表，key 已归一到资产名比对坐标系；非 dict（外部编辑写坏的 project.json）按空处理。

    校验器只在该字段本身是 dict 时才校验内部条目（见 ``app.services.project.data_validator``），字段整体
    非 dict 的畸形项目不会被拒绝；本模块多处按名字索引角色表，统一在取值处归一化，
    避免每个调用点各自补一遍 isinstance 判断。

    名字侧的归一同理落在这一处（见 :func:`app.services.project.asset_types.normalize_asset_bucket`）：与角色表
    比对的说话人与 mention 名都出自解析器、已是归一形式，角色表以哪种形式落盘则不可控。
    """
    return normalize_asset_bucket(project.get(BUCKET_KEY["character"]))


@dataclass(frozen=True)
class RenderedUnitPrompt:
    """一个 unit 的渲染产物。

    ``audio_speakers`` 的顺序即 ``@音频N`` 编号，调用方须按同一顺序组装
    ``VideoGenerationRequest.reference_audio_files``——这是 prompt 文本与请求字段之间唯一的
    绑定契约（哪个角色对应哪段音频不进请求）。

    ``audio_speaker_reference_index`` 与 ``audio_speakers`` 等长同序：第 i 项是该 speaker
    对应的 ``reference_images`` 下标（0-based），没有参考图（纯画外角色）时为 None。参考音频
    的顺序（台词 speaker 首现顺序）与参考图的顺序（mention 首现顺序）各自独立派生，backend
    若要求音频逐段挂在具体参考素材项上（``VideoCapabilities.reference_audio_per_image``），
    调用方须按本字段组装 ``VideoGenerationRequest.reference_audio_targets``，不能假设两个
    列表天然同序。
    """

    prompt: str
    audio_speakers: list[str]
    audio_speaker_reference_index: list[int | None] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    assembly_basis: str | None = None
    assembly_source: str = "automatic"
    automatic_prompt: str | None = None


def render_unit_prompt(
    text: str,
    project: dict,
    references: list[ReferenceResource],
    settings: VoiceRenderSettings,
    *,
    duration_seconds: int | None = None,
    preserve_mentions: bool = False,
    h3: bool = False,
    h3_director: bool = False,
    video_ids: tuple[str, ...] = (),
    has_continuity: bool = False,
) -> RenderedUnitPrompt:
    """把一个 unit 的书写文稿渲染成三段论 backend prompt。

    ``references`` 是**实际随请求发出**的参考图列表（已按能力上限裁剪），其顺序即
    ``图片N`` 编号——与 ``reference_images`` 严格等长同序，被裁掉的名字退化为原文不产生
    悬空绑定。参考图顺序由调用方从同一份正文派生（``@mention`` 首现、台词记号的 speaker 位
    不计入），本函数只消费不重算。

    ``settings`` 是渲染所用的声音输入档（见 :class:`~app.services.script.reference_video.voice_settings
    .VoiceRenderSettings`），必填无兜底：这一档决定这一集听不听得到声音，缺省成任何一个方向都是
    替调用方猜——猜有声会给无声项目注入声音特征，漏传时报错才让新调用方在接线阶段就发现。
    ``requires_reference_image`` 为 True 时（backend 要求音频逐段挂在
    具体参考素材项上），纯画外 speaker 不绑定音频（降级 + warning）——绑定后 ``@音频N`` 编号会
    写进 prompt 文本，若随后才在 backend 层过滤会让文本承诺的绑定与实际发出的
    ``reference_audio_files`` 分叉，必须在编号生成前就排除。

    无声路径（``settings.is_silent``）不产出任何音频绑定：``@音频N`` 与「声音特征：…」都不进
    prompt、``audio_speakers`` 为空，调用方组装出的 ``reference_audio_files`` 随之为空。第二段的
    台词渲染不看这一位——无声视频里台词文本照常下发，供应商可用作口型参考。

    warning 与解析预览面板同一批 ``{key, params}`` 条目，由调用方并入任务 ``result.warnings``。

    第三段的风格块取 ``project`` 的 ``style`` 与 ``style_description``。分身排除项按正文中已登记的
    完整角色列表判断，不随供应商参考图上限裁剪；同一角色的本体与衍生仍合并计一个（见 ``docs/adr/0072``）。
    商品高保真声明只在商品参考图实际随请求发出时注入——声明指向「商品参考图」，参考缺席时
    注入只会误导模型。
    """
    mentions = extract_mentions(text)
    utterances, warnings = derive_utterances(text)

    # ``references`` 是入参（上游持久化的派生结果），其名字以哪种编码形式落盘不可控；正文一侧
    # 出自解析器、已归一。两侧同形，主体记号与图号才对得上——不归一时该角色的绑定行会缺位、
    # 音频也挂不到图上，且全程不报错。
    references = [ReferenceResource(type=ref.type, name=asset_name_comparison_key(ref.name)) for ref in references]

    registered, missing = resolve_references(mentions, project)
    warnings = [_warning_unregistered(name) for name in missing] + warnings
    # 主体记号按**资产表登记**判定，与参考图编号解耦：被能力上限裁掉的名字仍是画面主体，
    # 只是这次没随请求发图（纯画外角色同理——有主体、无图）。未登记的 mention 才留原文。
    subjects = {ref.name for ref in registered}

    # 音频只能挂到 character 参考图；按类型过滤后建 name → 序号映射。
    character_image_no = {ref.name: i for i, ref in enumerate(references, start=1) if ref.type == "character"}

    characters = _character_bucket(project)
    catalog = build_reference_catalog(project)
    bindings = derive_voice_bindings(
        utterances,
        characters,
        settings,
        speakers_with_reference_image=set(character_image_no),
    )
    warnings.extend(bindings.warnings)

    audio_no, audio_speaker_reference_index = _number_audio_speakers(bindings.audio_speakers, character_image_no)

    request_character_forms = _character_forms_by_entity(references, catalog)
    co_present_characters = list(_character_forms_by_entity(registered, catalog))
    body_text = format_prompt_timeline(text)
    if not UNIT_TIME_RANGE.search(body_text) and is_int(duration_seconds, minimum=1):
        # 无时间轴的旧正文只标出单元范围，避免凭空分配动作或台词时间。
        body_text = format_prompt_timeline(f"[0s-{duration_seconds}s]\n{text}")
    if h3 and not preserve_mentions:
        prompt = _render_h3_prompt(
            body_text, project, references, audio_no, video_ids, subjects, characters, catalog,
            director=h3_director, has_continuity=has_continuity, generate_audio=not settings.is_silent,
        )
        return RenderedUnitPrompt(prompt, list(bindings.audio_speakers), audio_speaker_reference_index, warnings)
    prompt = builtin_templates.render(
        "reference_video/unit",
        declarations=_render_segment_one(
            [ref.name for ref in references],
            bindings.speakers,
            audio_no,
            characters,
            settings,
            request_character_forms,
        ),
        body=_render_segment_two(body_text, subjects, characters, catalog, preserve_mentions=preserve_mentions),
        style=normalize_style_value(project.get("style")),
        style_description=normalize_style_value(project.get("style_description")),
        co_present_characters=co_present_characters if len(co_present_characters) >= 2 else [],
        products=list(dict.fromkeys(ref.name for ref in references if ref.type == "product" and ref.name)),
    )
    return RenderedUnitPrompt(
        prompt=prompt,
        audio_speakers=list(bindings.audio_speakers),
        audio_speaker_reference_index=audio_speaker_reference_index,
        warnings=warnings,
    )


def render_video_unit_prompt(
    unit: dict,
    project: dict,
    settings: VoiceRenderSettings,
    *,
    request_references: list[ReferenceResource] | None = None,
    model: str = "",
    h3_director: bool = False,
    preserve_mentions: bool = False,
    has_continuity: bool = False,
    prepare_assembly: bool = False,
) -> RenderedUnitPrompt:
    """Render the exact reference-video prompt from one current projected unit."""

    raw_text = unit.get("text")
    text = raw_text if isinstance(raw_text, str) else ""
    if not text.strip():
        raise ValueError("reference video unit prompt is empty: text is blank")
    references = request_references
    if references is None:
        references, _missing = derive_references_from_text(text, project)
    video_ids: tuple[str, ...] = ()
    h3 = h3_director or is_minimax_h3_video(model)
    if h3:
        text, video_ids = split_h3_video_references(text)
    rendered = render_unit_prompt(
        text,
        project,
        references,
        settings,
        duration_seconds=unit.get("duration_seconds"),
        preserve_mentions=preserve_mentions,
        h3=h3,
        h3_director=h3_director,
        video_ids=video_ids,
        has_continuity=has_continuity,
    )
    if not h3 or preserve_mentions:
        prompt = rendered.prompt
        if video_ids:
            declaration = "、".join(f"视频{index}对应视频单元 {unit_id}" for index, unit_id in enumerate(video_ids, start=1))
            prompt = f"参考视频：{declaration}。\n\n{prompt}"
        rendered = replace(rendered, prompt=minimax_media_prompt(prompt, "MiniMax-H3" if h3_director else model, video=True))
    assembly = unit.get("assembled_video_prompt")
    if preserve_mentions or (assembly is None and not prepare_assembly):
        return rendered
    basis = canonical_json_digest({
        "text": raw_text,
        "duration": unit.get("duration_seconds"),
        "provider": settings.provider_id,
        "model": model,
        "director": h3_director,
        "silent": settings.is_silent,
        "references": [(ref.type, ref.name) for ref in references],
        "audio_speakers": rendered.audio_speakers,
        "audio_targets": rendered.audio_speaker_reference_index,
        "automatic_prompt": rendered.prompt,
    })
    if prepare_assembly:
        rendered = replace(rendered, assembly_basis=basis, automatic_prompt=rendered.prompt)
    if assembly is None:
        return rendered
    if isinstance(assembly, dict) and assembly.get("basis") == basis:
        assembled = assembly.get("text")
        if isinstance(assembled, str) and assembled.strip():
            return replace(rendered, prompt=assembled, assembly_source="agent")
    return replace(
        rendered,
        assembly_source="stale",
        warnings=[*rendered.warnings, {"key": "reference_prompt_assembly_stale", "params": {}}],
    )


_H3_SHOT_FIELD = re.compile(
    r"^(Shot|Transition|Visuals?|Sound|Effects?|Dialogue|Voiceover|Inner monologue|"
    r"镜头|转场|画面(?:[ \t]*/[ \t]*动作)?|声音|特效|台词|旁白|心声)[ \t]*[:：][ \t]*", re.I,
)
_H3_CONTINUOUS_TRANSITION = re.compile(r"(?mi)^\s*(?:Transition|转场)\s*[:：]\s*(?:same shot\b|continuous shot\b|同镜延续)")
_H3_LANGUAGES = {"zh": "Chinese", "中文": "Chinese", "en": "English", "ru": "Russian", "vi": "Vietnamese"}
_H3_IMAGE_USES = {
    "character": "character identity and appearance", "scene": "environment and layout",
    "prop": "prop appearance and proportions", "product": "product design, packaging and markings",
}


def _render_h3_prompt(
    body: str,
    project: dict,
    references: list[ReferenceResource],
    audio_no: dict[str, int],
    video_ids: tuple[str, ...],
    subjects: Collection[str],
    characters: dict,
    catalog: ReferenceCatalog,
    *,
    director: bool,
    has_continuity: bool,
    generate_audio: bool,
) -> str:
    """Convert the editable timeline into the provider's H3 rewrite format."""
    visual_body, *audio_parts = H3_AUDIO_SECTION.split(body)
    # Older or manually edited text can bypass authoring validation. Keep its
    # shots and utterances in the timeline if the appendix cannot be separated.
    if audio_parts and (
        audio_parts[::2] != ["overall_soundscape", "non_diegetic_music"]
        or any(UNIT_TIME_RANGE.search(part) or derive_utterances(part)[0] or extract_mentions(part) for part in audio_parts[1::2])
    ):
        visual_body, audio_parts = body, []
    audio_sections = dict(zip(audio_parts[::2], audio_parts[1::2], strict=True))
    speaker_numbers: dict[str, int] = {}
    speaker_labels: dict[str, str] = {}
    language = _H3_LANGUAGES.get(str(project.get("source_language") or "zh").casefold())

    def render_speech(mark: SpeechMark) -> str:
        narrator = not mark.speaker or is_audio_only_character(mark.speaker)
        speaker = NARRATOR_CHARACTER if narrator else mark.speaker
        number = speaker_numbers.setdefault(speaker, len(speaker_numbers) + 1)
        if narrator:
            name = "the off-screen narrator"
        else:
            name = _speaker_subject(mark, catalog) if mark.speaker in characters else mark.speaker
            name = subject_names.get(name, name)
        speaker_labels.setdefault(speaker, name)
        spoken = f"<d>{f'[{language}] ' if language else ''}{mark.text}</d>"
        record = characters.get(speaker)
        voice_style = str(record.get("voice_style") or "").strip() if generate_audio and isinstance(record, dict) else ""
        delivery = (
            f" Voice characteristics for this scripted utterance only (apply where relevant): {voice_style.rstrip('。.')}."
            if voice_style else ""
        )
        if narrator:
            return f"The off-screen narrator (S{number}) says in an off-screen voiceover: {spoken}{delivery}"
        if mark.inner_monologue:
            return (
                f"{name} (S{number}), expressing a private inner thought, says in an off-screen voiceover: {spoken} "
                f"while {name}'s lips remain completely closed.{delivery}"
            )
        return f"{name} (S{number}) says: {spoken}{delivery}"

    def slot(kind: str, index: int) -> str:
        return h3_reference_slot(kind, index, director=director)
    definitions: list[str] = []
    retention: list[str] = []
    picture_sources: dict[str, list[str]] = {}
    image_uses: dict[str, str] = {}
    for index, reference in enumerate(references, 1):
        picture_sources.setdefault(reference.name, []).append(slot("image", index))
        image_uses[reference.name] = _H3_IMAGE_USES[reference.type]
    subject_names = {name: f"<Subject {index}>" for index, name in enumerate(picture_sources, 1)}
    video_slots = {unit_id: slot("video", index) for index, unit_id in enumerate(video_ids, 1)}
    video_id_pattern = re.compile(r"\b(?:" + "|".join(video_slots) + r")\b", re.I) if video_slots else None

    def render_description(text: str) -> str:
        description = render_matched_mentions(text, lambda name: subject_names.get(name, name if name in subjects else None))
        if video_id_pattern is not None:
            description = video_id_pattern.sub(lambda match: video_slots[match[0].upper()], description)
        return description

    shots: list[str] = []
    subject_shots: dict[str, list[int]] = {name: [] for name in picture_sources}
    shot = 0
    ranges = list(UNIT_TIME_RANGE.finditer(visual_body))
    blocks = [(0.0, None, visual_body)]
    if ranges:
        blocks = [
            (
                float(match[1]),
                float(match[2]),
                visual_body[match.end():ranges[i + 1].start() if i + 1 < len(ranges) else len(visual_body)],
            )
            for i, match in enumerate(ranges)
        ]
        if prefix := visual_body[:ranges[0].start()].strip():
            start, end, first_body = blocks[0]
            blocks[0] = (start, end, f"{prefix}\n{first_body}")
    for start, end, block in blocks:
        minutes, seconds = divmod(start, 60)
        at = f"At {int(minutes):02d}:{seconds:06.3f},"
        if shot and _H3_CONTINUOUS_TRANSITION.search(block):
            shots.append(f"{at} the same shot continues.")
        else:
            shot += 1
            shots.append(f"[Shot {shot}] {at}" if shot > 1 else "[Shot 1]")
        has_speech = False
        for line in block.splitlines():
            payload = _H3_SHOT_FIELD.sub("", line.strip()).strip()
            if not payload or payload.rstrip("。. ").casefold() in {"none", "n/a", "无"}:
                continue
            parts = []
            for part in split_speech_line(payload):
                if isinstance(part, str):
                    for name in extract_mentions(part):
                        appearances = subject_shots.get(name)
                        if appearances is not None and (not appearances or appearances[-1] != shot):
                            appearances.append(shot)
                    parts.append(render_description(part))
                else:
                    has_speech = True
                    parts.append(render_speech(part))
            shots.append("".join(parts))
        if generate_audio:
            interval = f"From {start:g}s to {end:g}s" if end is not None else "In this segment"
            if has_speech:
                shots.append(
                    f"{interval}, speak only the scripted utterances above, once each in order. "
                    "Finish them within this interval and keep other characters silent."
                )
            else:
                shots.append(f"{interval}, no dialogue, inner monologue, narration or other spoken words are audible.")

    for name, pictures in picture_sources.items():
        subject = subject_names[name]
        definitions.append(f"{subject} is {name}, defined by {', '.join(pictures)} for {image_uses[name]}.")
        appearances = ", ".join(f"[Shot {index}]" for index in subject_shots[name])
        if appearances:
            retention.append(f"{subject} (appears in {appearances}): preserve {image_uses[name]}.")
    for unit_id, video in video_slots.items():
        definitions.append(f"{video} is the supplied clip for unit {unit_id}.")
        retention.append(f"{video}: use the reference in the portions described in the shot timeline.")
    for speaker, index in audio_no.items():
        audio = slot("audio", index)
        name = speaker_labels[speaker]
        definitions.append(f"{audio} is a vocal identity and delivery reference for {name} (S{speaker_numbers[speaker]}).")
        retention.append(f"{audio}: match vocal identity and delivery using only the scripted words inside the dialogue tags.")

    style = normalize_style_value(project.get("style_description")) or normalize_style_value(project.get("style"))
    if style and shots:
        shots[0] += f" Visual style: {style}."
    if generate_audio:
        if speaker_numbers:
            shots.append("Keep scripted voices clear in the foreground, with no additional talking or improvised words.")
        shots.append("Throughout the video, any background crowd ambience consists only of quiet non-verbal sounds, without intelligible speech.")
    visual = "\n".join(shots)
    if definitions or has_continuity:
        sections = [
            ("subject_definitions", "\n".join(definitions) or "N/A"),
            ("summary", "[reference generation] Follow the shot timeline and preserve the specified reference features."),
            ("retention_analysis", "\n".join(retention) or "N/A"),
            ("detailed_description", visual),
        ]
    else:
        sections = [("integrated_multimodal_description", visual)]
    sections.extend((key, audio_sections.get(key, "").strip() or "N/A") for key in (
        "overall_soundscape", "non_diegetic_music",
    ))
    return "\n\n".join(f"{key}:\n{value}" for key, value in sections)


def _warning_unregistered(name: str) -> dict[str, Any]:
    return {"key": WARN_UNREGISTERED_MENTION, "params": {"name": name}}


def _render_voice_declarations(
    speakers: list[str],
    audio_no: dict[str, int],
    characters: dict,
    settings: VoiceRenderSettings,
) -> list[str]:
    """声音声明行：``<X>的台词音色参考 @音频N，只取音色、语速与情绪，台词以正文为准，声音特征：…``。剧集与 ad 路径共用——两者的
    主体绑定行统一使用 mention 派生的 ``ReferenceResource``；声音声明只认「已登记的
    dialogue speaker」，与主体绑定行解耦，可整段复用。

    两条无声路径（``settings.is_silent``：模型不产音的 C 类、本集关闭音频）都不注入声音声明；
    听得到声音的 A/B 类均注入声音特征——官方建议音色还原不佳时补描述。台词渲染不受影响，
    照常进第二段（见 :func:`_render_segment_two`）。

    角色记录非 dict（外部编辑写坏的 project.json）按无声音特征处理，不索引脏值，保持
    软降级口径而非崩溃。
    """
    if settings.is_silent:
        return []
    lines: list[str] = []
    for name in speakers:
        parts: list[str] = []
        if name in audio_no:
            if name == NARRATOR_CHARACTER:
                parts.append(f"画外旁白音色参考 @音频{audio_no[name]}，只取音色、语速与情绪，逐字朗读正文，不出镜")
            else:
                parts.append(f"台词音色参考 @音频{audio_no[name]}，只取音色、语速与情绪，台词以正文为准")
        char_data = characters.get(name)
        voice_style = str((char_data.get("voice_style") if isinstance(char_data, dict) else None) or "").strip()
        if voice_style:
            parts.append(f"声音特征：{voice_style}")
        if parts:
            lines.append(f"<{name}>的" + "，".join(parts) + "。")
    return lines


def _number_audio_speakers(
    audio_speakers: list[str], character_image_no: dict[str, int]
) -> tuple[dict[str, int], list[int | None]]:
    """``@音频N`` 编号与「每段音频对应哪张参考图」的下标，两条路径共用同一份派生口径。

    编号即 ``audio_speakers`` 的位置（speaker 首现顺序），也是 ``reference_audio_files``
    的请求字段顺序；下标列表与之等长同序，无参考图的纯画外 speaker 落 None。两者必须在
    同一处派生：分开算会让 prompt 文本里的 ``@音频N`` 与请求字段的下标各自漂移。
    """
    audio_no = {name: i for i, name in enumerate(audio_speakers, start=1)}
    reference_index = [
        (character_image_no[name] - 1) if name in character_image_no else None for name in audio_speakers
    ]
    return audio_no, reference_index


def _render_segment_one(
    labels: list[str],
    speakers: list[str],
    audio_no: dict[str, int],
    characters: dict,
    settings: VoiceRenderSettings,
    character_forms: dict[str, list[str]],
) -> str:
    """主体绑定 + 声音声明。

    官方三段论第一段即参考来源声明区（人脸 / 运镜 / 音色参考同位），故音色参考与声音特征
    集中于此，台词只留统一句式。声明遍历「有台词的已登记角色」而非参考图列表：纯画外角色
    没有参考图（speaker 位不计入参考图派生），但音色声明照常。

    ``labels`` 是 mention 派生的主体记号文本，逐项对应随请求发出的参考图。图号按位置
    直接编号（非名字查表）；空 label 占位不产出绑定行，编号照样前进，以免后续图号与请求
    顺序错位。

    ``character_forms`` 是 :func:`_character_forms_by_entity` 的分组，用来声明同一角色的
    多个形态；它按资产条目分组，与按位置编号的 ``labels`` 不同源。

    返回 ``reference_video/unit`` 模版的 ``declarations`` 槽位值。
    """
    lines: list[str] = []
    bindings = "、".join(f"<{label}>@图片{i}" for i, label in enumerate(labels, start=1) if label)
    if bindings:
        lines.append(bindings + "。")
    lines.extend(_render_form_declarations(character_forms))
    lines.extend(_render_voice_declarations(speakers, audio_no, characters, settings))
    return "\n".join(lines)


def _character_forms_by_entity(references: list[ReferenceResource], catalog: ReferenceCatalog) -> dict[str, list[str]]:
    """角色参考图按承载它的资产条目分组：``本体名 → [该条目出现的形态记号]``，顺序随参考图顺序。

    衍生与本体是两个引用名、两张参考图，指的却是同一个人（见 ``docs/adr/0072``）。第一段对实际
    随请求发出的参考图调用本函数，第三段对正文中完整的已登记引用调用；两处都按同一项目目录合并
    角色身份。未登记的名字自成一条：它指不到任何条目，与别的名字不该合并。

    只看 ``character`` 类型的引用：跨类型重名的存量项目里，同名场景按名字查角色表会查出条目，
    把两张毫无关系的图说成同一角色的两套外观。
    """
    grouped: dict[str, list[str]] = {}
    for reference in references:
        if reference.type != "character" or not reference.name:
            continue
        entry = catalog.lookup("character", reference.name)
        grouped.setdefault(entry.asset_name if entry else reference.name, []).append(reference.name)
    return grouped


def _render_form_declarations(character_forms: dict[str, list[str]]) -> list[str]:
    """同一角色的多个形态同现时，声明它们是同一个人的不同外观。

    角色的本体与衍生是各自独立的引用名、各带一张资产图（见 ``docs/adr/0072``），同现不设限。
    不声明时模型只看到两张长相相近的角色参考图，会当成两个人物同框，故在参考来源声明区就把
    归属讲清楚。只出现一个形态的角色不产出声明。
    """
    lines: list[str] = []
    for forms in character_forms.values():
        if len(forms) < 2:
            continue
        marks = [f"<{form}>" for form in forms]
        lines.append("、".join(marks[:-1]) + f"与{marks[-1]}是同一角色的不同形态，各自按对应参考图呈现。")
    return lines


def _render_segment_two(
    text: str,
    subjects: Collection[str],
    characters: dict,
    catalog: ReferenceCatalog,
    *,
    preserve_mentions: bool = False,
) -> str:
    """单元正文段：画面描述做 mention 替换，发声记号就地重组为官方句式。

    ``subjects`` 是已登记的 mention 名（未经能力上限裁剪）——主体记号 ``<X>`` 表达「画面里的
    这个人 / 物」，不指向图号，故与参考图编号解耦：裁掉图的名字照样是主体，只有未登记的
    mention 才留编辑器原文（配 ``ref_warn_unregistered_mention``）。

    正文逐行原样渲染，不再重排或加分段前缀：正文是作者写下的唯一真相，行文顺序即传达顺序。
    记号可写在行内任意位置，重组按位置就地替换、描述部分留在原处。说话人按**资产表**判定
    而非参考图列表：纯画外角色无参考图，台词照常重组。未登记的说话人按原文发送（warning 已由
    :func:`derive_voice_bindings` 发出），未被识别成记号的花括号同样原样发送——不做剥除，
    作者能在成片里看见自己写坏的那一段。

    说话人位写下的形态与描述位同形：``@[张三/劲装]{台词}`` 渲染成 ``<张三/劲装>说 {台词}``，
    同一角色在一条 prompt 里只有一种主体记号（见 ``docs/adr/0072``）。声音仍绑本体——那是
    ``SpeechMark.speaker`` 的职责，与画面上呈现哪套外观无关。写下的衍生没登记时退回本体记号，
    与描述位「未登记的 mention 留原文」不同：说话人位的记号是渲染期重组出来的，没有原文可留。

    裸 ``{台词}`` 与显式 ``@[旁白]{台词}`` 都作为画外旁白渲染，不绑定角色口型。
    """
    if preserve_mentions:
        return text.strip()

    lines: list[str] = []
    for line in text.splitlines():
        pieces: list[str] = []
        for part in split_speech_line(line):
            if isinstance(part, str):
                pieces.append(render_mentions_as_subjects(part, subjects))
            elif not part.speaker or is_audio_only_character(part.speaker):
                pieces.append(f"{{{part.text}}}")
            elif part.inner_monologue:
                name = _speaker_subject(part, catalog)
                pieces.append(f"<{name}>的内心独白（画外音，嘴唇保持闭合）：{{{part.text}}}")
            elif part.speaker in characters:
                pieces.append(f"<{_speaker_subject(part, catalog)}>说 {{{part.text}}}")
            else:
                pieces.append(render_mentions_as_subjects(part.raw, subjects))
        lines.append("".join(pieces))
    return "\n".join(lines).strip()


def _speaker_subject(mark: SpeechMark, catalog: ReferenceCatalog) -> str:
    """说话人位的主体记号：写下且已登记的衍生取 ``本体/衍生``，否则取本体名。"""
    reference = mark.speaker_reference
    if mark.derivative and catalog.lookup("character", reference) is not None:
        return reference
    return mark.speaker


def resolve_narrator_audio_path(project: dict, project_path: Path) -> Path | None:
    characters = project.get("characters")
    name = resolve_asset_key(characters, NARRATOR_CHARACTER)
    entry = characters[name] if name is not None else None
    if not isinstance(entry, dict):
        return None
    path = resolve_audio_ref_path(project_path, project_path / ASSET_AUDIO_SUBDIR, entry.get("reference_audio"))
    return path if path is not None and path.is_file() else None


def resolve_reference_audio_paths(project: dict, project_path: Path) -> dict[str, Path]:
    """项目内「参考音频确实可用」的角色 → 绝对路径映射。

    只收录字段指向 ``characters/refs_audio`` 内且文件确实存在的条目（越界路径由
    :func:`app.services.speech.audio_utils.resolve_audio_ref_path` 挡下——该字段可经资产 PATCH 写成项目内
    任意字符串）。渲染层据此判定绑定，编号与实际发出的音频段数因此严格等长。

    key 是归一后的角色名（``_character_bucket`` 已归一）：本映射作为 ``audio_ready`` 传给
    :func:`app.services.script.reference_video.script_preview.derive_voice_bindings` 与说话人判等，两侧同形
    才不会把「音频确实可用」误判成「不可用」而静默不绑。
    """
    audio_refs_dir = project_path / ASSET_AUDIO_SUBDIR
    resolved: dict[str, Path] = {}
    for name, item in _character_bucket(project).items():
        if not isinstance(item, dict):
            continue
        path = resolve_audio_ref_path(project_path, audio_refs_dir, item.get("reference_audio"))
        if path is not None and path.is_file():
            resolved[name] = path
    return resolved
