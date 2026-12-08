"""Save a prompt authored by the project Agent against the projected video inputs."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.utils.async_thread import run_sync_transaction
from app.services.script.reference_video.prompt_render import reference_prompt_assembly_revision
from app.tools.declaration import BLOCKED, ToolDeclaration
from app.services.admission.prompt_preview import ScriptItemNotFound, preview_item_prompts
from app.services.tool_context import (
    CallerContext,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolProblem,
    ToolRequest,
)

_MEDIA_SLOT = re.compile(r"<(?:Picture|Video|Audio|Subject)\s+\d+>|(?:参考)?@?(?:图片|图|视频|音频)\s*\d+", re.I)
_H3_DIALOGUE = re.compile(r"<d>.*?</d>", re.S)
_LEGACY_DIALOGUE = re.compile(r"\{[^{}\r\n]*\}")


class SaveReferenceVideoPromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    script: str = Field(min_length=1, description="准备预览时使用的正式剧本文件名")
    item_id: str = Field(min_length=1, description="参考生视频单元 ID")
    basis: str = Field(pattern=r"^[0-9a-f]{64}$", description="get_prompt_preview 返回的 video.assembly.basis")
    revision: str = Field(pattern=r"^[0-9a-f]{64}$", description="get_prompt_preview 返回的 video.assembly.revision")
    prompt: str = Field(min_length=1, max_length=24000, description="装配完成的完整模型提示词正文")


class ReferencePromptConflict(ValueError):
    pass


def _validate_prompt(prompt: str, automatic: str, *, h3: bool) -> None:
    dialogue = _H3_DIALOGUE if h3 else _LEGACY_DIALOGUE
    description = dialogue.sub("", prompt)
    if not prompt or prompt.startswith("```") or "@[" in description:
        raise ValueError("请提交完整提示词正文，使用实际附件槽位。")
    if set(_MEDIA_SLOT.findall(description)) != set(_MEDIA_SLOT.findall(dialogue.sub("", automatic))):
        raise ValueError("提示词中的参考媒体和主体槽位必须与当前请求一致。")
    if dialogue.findall(prompt) != dialogue.findall(automatic) or (
        h3 and (prompt.count("<d>"), prompt.count("</d>")) != (automatic.count("<d>"), automatic.count("</d>"))
    ):
        raise ValueError("请按脚本顺序逐字保留发声标记和台词。")

    if h3 and automatic.startswith("subject_definitions:\n"):
        if not prompt.startswith("subject_definitions:\n"):
            raise ValueError("请保留当前模型的 subject_definitions 区。")
        expected = {line for line in automatic.split("\n\n", 1)[0].splitlines() if _MEDIA_SLOT.search(line)}
        definitions = set(prompt.split("\n\n", 1)[0].splitlines())
        if not expected <= definitions:
            raise ValueError("请逐行保留基线的主体与参考素材绑定声明。")


async def save_reference_video_prompt(
    request: ToolRequest[SaveReferenceVideoPromptRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[dict[str, str]]:
    args = request.value
    if "/" in args.script or "\\" in args.script or args.script in {".", ".."}:
        return ToolOutcome(problem=ToolProblem("invalid_request", "script 必须是纯文件名。"))

    def persist() -> None:
        with services.projects.locked_script(scope.project_name, args.script) as script:
            unit = next(
                (item for item in script.get("video_units", []) if isinstance(item, dict) and item.get("unit_id") == args.item_id),
                None,
            )
            if unit is None or reference_prompt_assembly_revision(unit) != args.revision:
                raise ReferencePromptConflict
            unit["assembled_video_prompt"] = {"basis": args.basis, "text": args.prompt.strip()}

    try:
        preview = await preview_item_prompts(
            scope.project_name, args.script, args.item_id, projects=services.projects, prepare_assembly=True,
        )
        assembly = preview.video.assembly
        if assembly is None:
            return ToolOutcome(problem=ToolProblem("reference_prompt_assembly_unavailable", "该单元暂不可拼装。请查看提示词预览。"))
        if assembly["basis"] != args.basis or assembly["revision"] != args.revision:
            raise ReferencePromptConflict
        _validate_prompt(args.prompt.strip(), assembly["automatic_prompt"], h3=assembly["h3"])
        await run_sync_transaction(persist)
    except ReferencePromptConflict:
        return ToolOutcome(problem=ToolProblem("revision_conflict", "单元正文、拼装版本或视频请求已变化，请重新读取素材。"))
    except ScriptItemNotFound:
        return ToolOutcome(problem=ToolProblem("item_not_found", f"剧本中不存在条目 {args.item_id}。"))
    except FileNotFoundError:
        return ToolOutcome(problem=ToolProblem("file_not_found", "剧本文件不存在。"))
    except ValueError as exc:
        return ToolOutcome(problem=ToolProblem("invalid_request", str(exc)))
    return ToolOutcome(value={"item_id": args.item_id, "status": "saved"})


SAVE_REFERENCE_VIDEO_PROMPT = ToolDeclaration(
    name="save_reference_video_prompt",
    description=(
        "保存 Agent 拼装的参考生视频单元完整提示词。先以 prepare_assembly=true 调用 get_prompt_preview，"
        "提交原样返回的 basis 与 revision，正文与附件选择均保持原样。保存后供当前单元的预览与生成使用，"
        "此工具只保存提示词。"
    ),
    request_model=SaveReferenceVideoPromptRequest,
    migration=BLOCKED,
    domain_key="reference_video_prompt",
    handler=save_reference_video_prompt,
)
