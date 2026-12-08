"""HTTP schemas for comfyui inference."""

from __future__ import annotations

from typing import Any

from app.integrations.custom_provider.comfyui.import_shapes import ImportShape
from pydantic import BaseModel


class SignalPayload(BaseModel):
    """一条命中的信号：稳定名、它贡献的分量、给用户看的说明。"""

    signal: str
    weight: int
    message: str


class NotePayload(BaseModel):
    """一条提示。不拦保存，但有它用户才知道某个形态会怎么表现。"""

    code: str
    message: str


class CandidatePayload(BaseModel):
    """一条候选：可直接写进 ``bindings`` 的条目，加上它凭什么被选中。"""

    target: dict[str, Any]
    score: int
    signals: list[SignalPayload]
    selected: bool
    origin: str
    # 产物候选的上游链长度，用于解释「为什么是这一个」；其余语义键为 null。
    depth: int | None = None


class KeyInferencePayload(BaseModel):
    """一个语义键的推断结果。"""

    state: str
    candidates: list[CandidatePayload]
    notes: list[NotePayload]


class InferResponse(BaseModel):
    media_type: str
    # 照这份结果直接落盘能不能过校验：任何键歧义或待确认、提示词与产物没着落都不行。
    savable: bool
    bindings: dict[str, KeyInferencePayload]
    notes: list[NotePayload]
    # 这份载荷被当成什么收的。
    import_shape: ImportShape
    # 原始 API workflow 的包装结果；载荷本就是定义时为 null，客户端继续用手上那份。
    wrapped_definition: dict[str, Any] | None = None
