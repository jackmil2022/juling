"""Positive, natural-language prompts for MiniMax media models."""

import re

from app.services.prompts.prompt_templates.builtin import builtin_templates

_VIDEO_REFERENCE_LINE = re.compile(r"(?im)^[ \t]*(?:参考视频|reference videos?)[ \t]*[:：][ \t]*([^\n]*)$")
_UNIT_ID = re.compile(r"E[1-9]\d*U[1-9]\d*", re.I)
_H3_SLOT = re.compile(r"<(?P<tag>Picture|Video|Audio)\s+(?P<tag_no>[1-9]\d*)>|(?P<ref>参考)?@?(?P<kind>图片|图|视频|音频)\s*(?P<no>[1-9]\d*)", re.I)
_H3_SLOT_OR_DIALOGUE = re.compile(r"(?P<dialogue><d>[^\n]*?</d>)|" + _H3_SLOT.pattern, re.I)
_H3_KIND = {"图片": "image", "图": "image", "视频": "video", "音频": "audio",
            "picture": "image", "video": "video", "audio": "audio"}
_H3_SLOT_NAMES = {"image": ("图", "Picture"), "video": ("视频", "Video"), "audio": ("音频", "Audio")}
_NEGATIVE_LINE = re.compile(r"(?im)^[ \t]*(?:avoid|negative[ _-]?prompt|负面提示词|负向提示词|反向提示词|排除项)\s*[:：][ \t]*([^\n]*)$")
_IMAGE_REQUIREMENTS = "Visual requirements: " + builtin_templates.read_partial("shared/image_avoid").source.strip()
_POSITIVE_SIGNALS = {
    "clarity": re.compile(r"模糊|低清|blur|low quality|low resolution", re.I),
    "anatomy": re.compile(r"畸形|多指|坏手|bad anatomy|extra fingers|deformed", re.I),
    "stability": re.compile(r"抖动|闪烁|flicker|jitter|shaky", re.I),
    "texture": re.compile(r"画面噪点|grainy|visual noise", re.I),
    "exposure": re.compile(r"过曝|欠曝|overexpos|underexpos", re.I),
    "identity": re.compile(r"分身|双胞胎|duplicate", re.I),
    "audio": re.compile(r"杂音|爆音|audio noise|clipping", re.I),
}
_IMAGE_POSITIVE = builtin_templates.render("provider/minimax_positive", video=False, **dict.fromkeys(_POSITIVE_SIGNALS, False))


def is_minimax_media_model(model: str) -> bool:
    name = model.casefold()
    return name.startswith("minimax-") or name in {"image-01", "image-01-live", "s2v-01"} or "hailuo" in name


def is_minimax_h3_video(model: str) -> bool:
    return model.casefold() in {"minimax-h3", "minimax-h3-highspeed", "minimax-h3-lite", "minimax-h3-max"}


def is_minimax_h3_image(model: str) -> bool:
    return model.casefold() in {"minimax-h3-image", "minimax-h3-image-highspeed"}


def has_h3_video_reference_declaration(text: str) -> bool:
    return _VIDEO_REFERENCE_LINE.search(text) is not None


def split_h3_video_references(text: str) -> tuple[str, tuple[str, ...]]:
    """Extract same-episode video unit IDs, in provider attachment order."""
    declarations = _VIDEO_REFERENCE_LINE.findall(text)
    if not declarations:
        return text, ()
    ids = tuple(part.upper() for line in declarations for part in re.split(r"[\s、,，]+", line.strip()) if part)
    if not ids or len(ids) > 3 or not all(_UNIT_ID.fullmatch(item) for item in ids) or len(set(ids)) != len(ids):
        raise ValueError("参考视频须填写 1 至 3 个不同的单元编号，例如 `参考视频：E1U1、E1U2`。")
    return _VIDEO_REFERENCE_LINE.sub("", text).strip(), ids


def h3_reference_slot(kind: str, index: int, *, director: bool = False) -> str:
    native, tag = _H3_SLOT_NAMES[kind]
    return f"<{tag} {index}>" if director else f"{native}{index}"


def format_h3_reference_slots(
    text: str, *, director: bool = False, images: int = 0, videos: int = 0, audios: int = 0
) -> str:
    """Translate the numbered references only where they name actual Director input slots."""
    limits = {"image": images, "video": videos, "audio": audios}

    def render(match: re.Match[str]) -> str:
        if match["dialogue"] is not None:
            return match[0]
        kind = _H3_KIND[(match["tag"] or match["kind"]).casefold()]
        index = int(match["tag_no"] or match["no"])
        if director and index > limits[kind]:
            return match[0]
        prefix = "" if director else (match["ref"] or "")
        return prefix + h3_reference_slot(kind, index, director=director)

    # Fixed dialogue is opaque to the slot formatter.
    return _H3_SLOT_OR_DIALOGUE.sub(render, text)


def h3_continuity_instruction(slot: str, *, previous: bool, pika: bool) -> str:
    return builtin_templates.render("provider/minimax_continuity", slot=slot, previous=previous)


def h3_boundary_instruction(slot: str, *, first: bool) -> str:
    return builtin_templates.render("provider/minimax_boundary", slot=slot, first=first)


def minimax_media_prompt(text: str, model: str, *, video: bool) -> str:
    if not is_minimax_media_model(model):
        return text
    if video and is_minimax_h3_video(model) and text.startswith(("subject_definitions:\n", "integrated_multimodal_description:\n")):
        return text
    negatives: list[str] = []

    def collect_negative(match: re.Match[str]) -> str:
        negatives.append(match[1])
        return ""

    body = _NEGATIVE_LINE.sub(collect_negative, text)
    body = body.replace(_IMAGE_REQUIREMENTS, _IMAGE_POSITIVE)
    if video and is_minimax_h3_video(model):
        body = re.sub(r"<([^<>\n]+)>@图片(\d+)", r"「\1」参考图\2", body)
        body = format_h3_reference_slots(body)
    # Keep output idempotent when a user copies the rendered prompt back into an editor.
    exclusions = "、".join(negatives)
    signals = {name: bool(pattern.search(exclusions)) for name, pattern in _POSITIVE_SIGNALS.items()}
    signals["audio"] = video and signals["audio"]
    statements = builtin_templates.render("provider/minimax_positive", video=video, **signals).splitlines()
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    pending = "\n".join(statement for statement in statements if statement not in body)
    return "\n\n".join(part for part in (body, pending) if part)
