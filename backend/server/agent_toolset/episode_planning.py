"""分集规划工具的声明：规划下一源文窗口的分集，以及把账本退回未规划状态。

``plan_episodes`` 是长任务：剧灵 Agent 等到规划完成，拿到 ``episode_plan``；外部 Agent 立即拿到
``generation_batch`` 句柄并轮询。重置不调用文本模型，两宿主都同步返回。
"""

from __future__ import annotations

from typing import Any

from lib.generation.generation_batch import GenerationBatchReadModel
from server.agent_toolset.declaration import BLOCKED, TEXT_OUTPUT_TRUNCATED_NOTE, ToolDeclaration
from server.agent_toolset.envelope import json_value
from server.tool_runtime import (
    PlanEpisodesRequest,
    PlanEpisodesResult,
    ResetEpisodePlanningRequest,
    plan_episodes,
    reset_episode_planning,
)


def _plan_structured(value: PlanEpisodesResult | GenerationBatchReadModel) -> dict[str, Any]:
    """批次句柄投到 ``generation_batch``，规划完成的账本摘要投到 ``episode_plan``。"""
    if isinstance(value, GenerationBatchReadModel):
        return {"generation_batch": json_value(value)}
    return {"episode_plan": json_value(value)}


PLAN_EPISODES = ToolDeclaration(
    name="plan_episodes",
    description=(
        "分集规划：按项目登记的整本源文文件清单顺序，从最后一个切出集的结尾起读一个源文窗口，调用项目配置的文本模型一次"
        "规划出窗口内所有剧情弧完整的集（标题 / 钩子 / 原文范围；drama 另含分集大纲），在同一把项目锁内写账本、派生 "
        "source/episode_{集 ID}.txt 并清理残留派生文件。新切出的集排在最后一个切出集之后，自带原文与无原文的集不参与"
        "切分、位置不变。source/ 里未登记进文件清单的文件不是整本源文，不会被读取。返回账本摘要（每集标题、集 ID 与播出位置、钩子、体量，以及本集原文的首句与尾句，超长句截断），首尾句供用户核对"
        "分集边界。新集按项目历史最高集 ID 递增分配，集 ID 不代表播出顺序，向用户指称一集用标题与播出位置。"
        "源文窗口固定 50000 字符，每批最多规划的集数由当前文本模型登记的最大输出长度推导，二者都不可配置。"
        "模型返回空 episodes 时，规划器会附原因自动重试最多三次。仍返回 episode_planning_no_cut_point 时，调用方可沿用相同范围并用"
        "instructions 明确要求重新检查全文，优先选择剧情弧完整的自然场景或段落边界，再调用一次；再次失败才报告源文件与偏移，"
        "不得伪造规划结果。"
        + TEXT_OUTPUT_TRUNCATED_NOTE
        + "同一项目同一时间只能有一个分集规划，Web 端「AI 规划分集」进行中时调用会被拒。"
        "每集目标体量取 episode_target_units，未设时按 episode_target_duration 经口播语速折算（折算值在返回的核对材料里"
        "标明来源）。用户提供分集附加指令（如按章节对齐切分、指定某处收尾）时经 instructions 传入原文，规划 prompt 另附"
        "已规划集数、未规划余量、本窗口体量供换算切分节奏。可选 gap={source_file,end} 只规划指定文件中截至 end 的未切分原文；"
        "若该段超过一个窗口，后续调用沿用相同 gap。规划按窗口分多批（长篇会多次调用本工具），instructions "
        "不持久化，规划全部完成前每一批调用都要重复带上同一附加指令。末批即全部源文规划完毕、或再次调用已无新内容时，"
        "返回会额外附全局体量核对材料（累计集数、体量最小几集、体量中位数、目标体量）：若用户给过总集数、按章节对齐等"
        "结构性偏好，须对照核对、有偏差明确告知用户；常规批次只报累计已规划集数。提交时按参与源文件记录内容指纹；若检测到"
        "已记录的源文件内容被改动或消失（源文被替换 / 编辑 / 删除，即使账本坐标仍在界内），会拒绝规划并指名变动文件，"
        "此时需调用 reset_episode_planning 做全量重置后才能重新规划。Web 端「分集」视图有一份等待处理的「新的分集方案」"
        "（重新规划的候选）时也会拒绝，请用户先在「分集」视图里采纳或放弃它。"
    ),
    request_model=PlanEpisodesRequest,
    migration=BLOCKED,
    domain_key="episode_plan",
    handler=plan_episodes,
    long_task=True,
    projection=_plan_structured,
)

RESET_EPISODE_PLANNING = ToolDeclaration(
    name="reset_episode_planning",
    description=(
        "重置分集规划：不调用文本模型，不受供应商配置影响。省略 episode_id（或给播出顺序中第一个切出集的集 ID）是全量重置："
        "把账本中的所有旧分集（包括自带原文集、无原文集和已制作集）全部移出分集列表，逐集移入项目回收站。每集原文、剧本、"
        "脚本规划、媒体、版本历史与产物登记随集保留，可从回收站恢复。整本源文文件保留，历史最高集 ID 不回退，后续新规划从"
        "整本源文开头开始并使用新集 ID。全量重置适用于源文被替换/删除重建，或账本损坏导致规划无法继续的情况。"
        "给其他切出集的 episode_id 是部分重置：保留播出顺序中该集之前的集，只清除该集及之后的切出集，下一批规划的起点"
        "随之退到保留段最后一个切出集的结尾；这条路径有前置校验（全部已记录源文指纹须与当前源文一致，且保留段坐标须在当前源文"
        "界内、依次推进不重叠），任一不满足会拒绝执行并指明具体原因，此时改用全量重置。之后 plan_episodes 规划的集分配"
        "新的集 ID，被清除的集 ID 不再复用。部分重置若波及已消费集（已有 script_plan / 剧本 / 媒体产物），返回"
        "confirmation_required=true 与受影响清单；说明后获确认，再带 confirm_consumed=true 重试。部分重置确认后已消费集转为"
        "无原文 stale 集并保留产物；没有产物的切出集移出账本。若有排队或执行中的集任务，全量重置会整体拒绝，等待任务结束或取消后重试。"
    ),
    request_model=ResetEpisodePlanningRequest,
    migration=BLOCKED,
    domain_key="episode_reset",
    handler=reset_episode_planning,
)

EPISODE_PLANNING_TOOLS = (PLAN_EPISODES, RESET_EPISODE_PLANNING)

__all__ = ["EPISODE_PLANNING_TOOLS", "PLAN_EPISODES", "RESET_EPISODE_PLANNING"]
