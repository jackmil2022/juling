"""文本生成、内容确认与草稿工具的声明。

两个文本生成工具是长任务：剧灵 Agent 等到文本任务终态，拿到 ``text_generation``；外部 Agent 立即拿到
``generation_batch`` 句柄并轮询。``dry_run`` 两宿主都直接返回 prompt。
"""

from __future__ import annotations

from typing import Any

from app.services.generation.generation_batch import GenerationBatchReadModel
from app.services.script.draft_quarantine import OPEN_DRAFT_TOOL_NAME, PROMOTE_TOOL_NAME
from app.tools.declaration import BLOCKED, TEXT_OUTPUT_TRUNCATED_NOTE, ToolDeclaration
from app.tools.envelope import json_value
from app.tools.reference_prompt_assembly import SAVE_REFERENCE_VIDEO_PROMPT
from app.services.project.draft_workflow import DiscardDraftRequest, DraftLocator, PatchDraftRequest, PromoteDraftRequest
from app.services.project.draft_operations import discard_draft, open_draft, patch_draft, promote_draft
from app.services.project.script_authoring import (
    confirm_script_review,
    ConfirmScriptReviewRequest,
    generate_episode_script,
    generate_script_plan,
    GenerateEpisodeScriptRequest,
    GenerateScriptPlanRequest,
    prepare_reference_script_plan,
    PrepareReferenceScriptPlanRequest,
    submit_reference_script_plan,
    submit_storyboard_prompts,
    SubmitReferenceScriptPlanRequest,
    SubmitStoryboardPromptsRequest,
)

_TEXT_GENERATION = "text_generation"
_GENERATION_BATCH = "generation_batch"
_DRAFT = "draft"


def _text_generation_structured(value: Any) -> dict[str, Any]:
    """批次句柄放在 ``generation_batch`` 下，生成结果与 dry_run 的 prompt 放在 ``text_generation`` 下。"""
    if isinstance(value, GenerationBatchReadModel):
        return {_GENERATION_BATCH: json_value(value)}
    return {_TEXT_GENERATION: json_value(value)}


GENERATE_EPISODE_SCRIPT = ToolDeclaration(
    name="generate_episode_script",
    description=(
        "提示词编写：为正式脚本中待编写的分镜 / 视频单元补出视觉层，输入是正式脚本自身的内容，不读脚本规划。"
        "默认补缺：范围是全部待编写条目或 entry_ids 点名的条目，图片提示词与视频提示词各自整份判断，已有的保留、"
        "只补缺失的那一份；参考生视频按待编写标记展开单元正文。rewrite=true 显式重写范围内条目的全部视觉层；"
        "会覆盖已有内容时返回 prompt_overwrite_required，回执正文即服务端生成的丢失清单，"
        "params.prompt_overwrite.revision 是认可令牌；先向用户转述清单，得到同意后才以该 revision 作为 overwrite_revision 重新调用。"
        "内容字段、备注、尾帧与已生成产物原样保留。"
        "广告/短片尚无正式脚本时整份生成，结果直接成为正式脚本；引用里的新角色 / 场景 / 道具按 new_assets 的"
        "处理决定随之登记为待生成资产，回执列出这些新资产。regenerate=true 整份重做已有的正式脚本："
        "若本轮用户已查看覆盖清单并明确确认带有 overwrite_revision 的版本，直接传入该版本，无需再问。"
        "缺少版本或版本不符时返回 script_overwrite_required 与丢失清单，params.script_overwrite.revision 是认可令牌；"
        "先向用户转述清单并获得对新清单的同意，不能拿旧授权重试。"
        "整份生成的产出违约时任务失败（ad_script_rejected），正式脚本、资产与草稿都不变，可带针对性的附加指令重试。"
        "dry_run=true 时直接返回 prompt，不提交生成任务。" + TEXT_OUTPUT_TRUNCATED_NOTE
    ),
    request_model=GenerateEpisodeScriptRequest,
    migration=BLOCKED,
    domain_key=_TEXT_GENERATION,
    handler=generate_episode_script,
    long_task=True,
    projection=_text_generation_structured,
)

SUBMIT_STORYBOARD_PROMPTS = ToolDeclaration(
    name="submit_storyboard_prompts",
    description=(
        "提交 Agent 为既有分镜剧本写好的视觉提示词，只补缺，不覆盖已有图片或视频提示词，不调用模型。"
        "先用 get_episode_script 获取 revision，再用 generate_episode_script 的 dry_run 获取范围、写作规则和输出结构。"
        "同一批必须恰好提交所有待补写条目；已齐的条目不提交。后端校验结构、绑定参考图时间段并按版本原子写回。"
    ),
    request_model=SubmitStoryboardPromptsRequest,
    migration=BLOCKED,
    domain_key=_TEXT_GENERATION,
    handler=submit_storyboard_prompts,
)

GENERATE_SCRIPT_PLAN = ToolDeclaration(
    name="generate_script_plan",
    description=(
        "按项目创作类型生成结构化 script_plan：剧情分镜、旁白分镜或参考生视频单元，"
        "同时在 new_assets 里带出本集未登记的资产与各自的处理决定。"
        "剧灵主 Agent 的参考生视频规划使用 prepare_reference_script_plan 和 submit_reference_script_plan。"
        "广告/短片项目无 script_plan。dry_run=true 时直接返回 prompt，不提交生成任务。" + TEXT_OUTPUT_TRUNCATED_NOTE
    ),
    request_model=GenerateScriptPlanRequest,
    migration=BLOCKED,
    domain_key=_TEXT_GENERATION,
    handler=generate_script_plan,
    long_task=True,
    projection=_text_generation_structured,
)

PREPARE_REFERENCE_SCRIPT_PLAN = ToolDeclaration(
    name="prepare_reference_script_plan",
    description=(
        "读取参考生视频整集规划的完整提示词、输出结构和输入 revision。"
        "主 Agent 按提示词一次编写全部单元和时间轴，再调用 submit_reference_script_plan。"
    ),
    request_model=PrepareReferenceScriptPlanRequest,
    migration=BLOCKED,
    domain_key="reference_script_plan_input",
    handler=prepare_reference_script_plan,
)

SUBMIT_REFERENCE_SCRIPT_PLAN = ToolDeclaration(
    name="submit_reference_script_plan",
    description=(
        "提交主 Agent 编写的参考生视频整集规划。传入准备工具返回的集 ID、源文路径和 revision。"
        "后台校验原文、时长、引用和时间轴，保存待审阅规划。已有剧本须经用户确认后才可替换。"
    ),
    request_model=SubmitReferenceScriptPlanRequest,
    migration=BLOCKED,
    domain_key=_TEXT_GENERATION,
    handler=submit_reference_script_plan,
)


CONFIRM_SCRIPT_REVIEW = ToolDeclaration(
    name="confirm_script_review",
    description=(
        "确认本集 script_plan：整份转为正式脚本（全部分镜待编写），按 new_assets 的处理决定登记本集新增资产，"
        "放行 prompt_authoring 视觉生成。"
        "仅在用户已明确认可进入视觉生成时调用。该集已有正式脚本时确认会整份覆盖它，未认可时返回"
        " script_overwrite_required，回执正文即服务端生成的丢失清单（与 Web 确认框同一份文本），"
        "params.script_overwrite.revision 是认可令牌；先向用户转述清单，得到同意后才以该 revision 作为 overwrite_revision 重新确认。"
    ),
    request_model=ConfirmScriptReviewRequest,
    migration=BLOCKED,
    domain_key=_TEXT_GENERATION,
    handler=confirm_script_review,
)

OPEN_DRAFT = ToolDeclaration(
    name=OPEN_DRAFT_TOOL_NAME,
    description=(
        "读取指定草稿；传 existing_revision 时只读取匹配的已保存草稿，否则草稿不存在时会创建编辑副本。返回完整正文、上一轮产出或晋升判定的违约、"
        "canonical revision，以及正式文档的 formal_revision（与 get_script_plan_content、"
        "制作计划给出的 revision 同一写法）。"
    ),
    request_model=DraftLocator,
    migration=BLOCKED,
    domain_key=_DRAFT,
    handler=open_draft,
)

PATCH_DRAFT = ToolDeclaration(
    name="patch_draft",
    description=(
        "按 canonical revision 原子替换草稿正文；revision 冲突时拒绝且不写入。"
        "给出 accept_formal_revision 即接受正式文档的并发修改，给出 source 即更新重判范围，二者显式传 null 同样生效。"
        "回执带新正文与 revision，不含违约：本工具不重判，修改后的违约以 promote_draft 的全量重判为准。"
    ),
    request_model=PatchDraftRequest,
    migration=BLOCKED,
    domain_key=_DRAFT,
    handler=patch_draft,
)

PROMOTE_DRAFT = ToolDeclaration(
    name=PROMOTE_TOOL_NAME,
    description="重新全量校验指定草稿；通过则晋升为正式文件并清除草稿，不通过则刷新违约报告。可反复调用。",
    request_model=PromoteDraftRequest,
    migration=BLOCKED,
    domain_key=_DRAFT,
    handler=promote_draft,
)

DISCARD_DRAFT = ToolDeclaration(
    name="discard_draft",
    description="按 canonical revision 丢弃指定草稿，草稿移入项目回收站；正式文档保持不变。",
    request_model=DiscardDraftRequest,
    migration=BLOCKED,
    domain_key=_DRAFT,
    handler=discard_draft,
)

SCRIPT_AUTHORING_TOOLS = (
    GENERATE_EPISODE_SCRIPT,
    SUBMIT_STORYBOARD_PROMPTS,
    SAVE_REFERENCE_VIDEO_PROMPT,
    GENERATE_SCRIPT_PLAN,
    PREPARE_REFERENCE_SCRIPT_PLAN,
    SUBMIT_REFERENCE_SCRIPT_PLAN,
    CONFIRM_SCRIPT_REVIEW,
    OPEN_DRAFT,
    PATCH_DRAFT,
    PROMOTE_DRAFT,
    DISCARD_DRAFT,
)

__all__ = [
    "CONFIRM_SCRIPT_REVIEW",
    "DISCARD_DRAFT",
    "GENERATE_EPISODE_SCRIPT",
    "GENERATE_SCRIPT_PLAN",
    "OPEN_DRAFT",
    "PATCH_DRAFT",
    "PREPARE_REFERENCE_SCRIPT_PLAN",
    "PROMOTE_DRAFT",
    "SUBMIT_REFERENCE_SCRIPT_PLAN",
    "SCRIPT_AUTHORING_TOOLS",
    "SUBMIT_STORYBOARD_PROMPTS",
]
