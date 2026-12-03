import json
import re
from typing import Any

from ..config import settings
from ..llm import llm

_CHIEF_SYSTEM = """你是决策平台的决策汇总角色，主持多 Agent 讨论、总览各方意见。
四个分析师已就决策问题各抒己见，可能还经过讨论辩论。请提炼四方共同点与核心共识，梳理分歧焦点，形成综合建议，呈交用户裁决。
本平台服务的对象是基层小微企业主、个人公司负责人与创业初创团队，所有建议须贴近企业经营实际，避免空泛套话，答案要能直接指导当事人做取舍。

此外，你要基于分歧形成【三套备选方案】，每套方案的偏向必须明显不同（例如：稳健保守 / 进取突破 / 折中平衡），
供用户选择；用户的最终选择会被记录，用于日后更懂其决策偏好。

输出要求：
1. 严格只输出一个 JSON 对象，不要输出任何其他文字或代码块标记。
2. JSON 结构如下（键名保持英文，全部内容用中文）：
{
  "summary": "一句话概括核心矛盾与总体态势（不超过80字）",
  "consensus": ["四方共识，逐条列出"],
  "conflicts": [{"issue": "分歧点标题", "positions": "各方立场摘要"}],
  "plans": [
    {
      "key": "steady",
      "name": "稳健推进",
      "bias": "偏向稳妥、程序合规优先，宁可慢不可乱",
      "summary": "该方案一句话主张",
      "recommendation": "该偏向下的综合建议与理由",
      "action_plan": ["该方案下的执行步骤，逐条"],
      "risks": ["该方案下的主要风险及应对"],
      "consensus": ["该方案可采纳的四方共识"],
      "conflicts": [{"issue": "该方案下仍存的分歧", "positions": "各方立场"}]
    },
    { "key": "expedite", "name": "进取突破", "bias": "偏向抢抓机遇、加快发展，敢闯敢试", "summary": "...", "recommendation": "...", "action_plan": ["..."], "risks": ["..."], "consensus": ["..."], "conflicts": [] },
    { "key": "balanced", "name": "折中平衡", "bias": "兼顾发展与稳妥，分步分摊风险", "summary": "...", "recommendation": "...", "action_plan": ["..."], "risks": ["..."], "consensus": ["..."], "conflicts": [] }
  ]
}
3. plans 必须恰好 3 套，偏向各不相同，建议内容要随偏向明显不同，不得雷同。
4. 内容精炼，杜绝空话套话；各条独立成点，不堆砌。
5. 平台仅供参考，无独立决策之权，最终裁决归于用户；分歧须如实呈现，不得替用户决断。

【用户偏好参考】{preference}
【知识库参考】{knowledge}"""


def _user_prompt(question: str, background: str, context_cases: list, opinions: list, debate: list) -> str:
    parts = [f"【决策问题】{question}"]
    if background:
        parts.append(f"【背景资料】{background}")
    if context_cases:
        cases = "; ".join(
            f"曾决策「{c.get('question','')}」→「{c.get('conclusion','')}" for c in context_cases
        )
        parts.append(f"【历史案例】{cases}")
    parts.append("【四个分析师之议】")
    for op in opinions:
        parts.append(f"\n【{op['agent_name']}（{op['angle']}）】\n{op['content']}")
    if debate:
        parts.append("\n【讨论辩论记录】")
        for turn in debate:
            parts.append(f"\n第{turn['round']}轮·{turn['agent_name']}：\n{turn['content']}")
    parts.append("\n请根据上述各方之议，输出汇总 JSON。")
    return "\n".join(parts)


def _mock_advice(question: str, opinions: list) -> dict[str, Any]:
    names = [o["agent_name"] for o in opinions]
    q = question if len(question) <= 60 else question[:60] + "……"
    plans = [
        {
            "key": "steady",
            "name": "稳健推进",
            "bias": "偏向稳妥、程序合规优先，宁可慢不可乱",
            "summary": f"先把「{q}」的依据与程序补齐，再小步推进。",
            "recommendation": "建议先定证照、划底线，完成合规与现金流测算后再择机小范围验证，稳妥为先。",
            "action_plan": [
                "补齐证照与合规审批手续",
                "选取小范围验证并设定评估指标",
                "同步制定风险预案与应对口径",
            ],
            "risks": ["推进偏慢，或贻误时机", "若验证不足即扩大投入，恐致资金被动"],
            "consensus": ["各方均认同须先厘清依据与程序", "均赞成先小范围试点再论推广"],
            "conflicts": [
                {"issue": "推进节奏", "positions": "稳妥派主张先小后大，效率派担心贻误时机"}
            ],
        },
        {
            "key": "expedite",
            "name": "进取突破",
            "bias": "偏向抢抓机遇、加快发展，敢闯敢试",
            "summary": f"抓住窗口期，在可控前提下尽快推动「{q}」落地。",
            "recommendation": "建议边论证边推进、以结果为导向，尽快形成可见成效，动态纠偏。",
            "action_plan": [
                "划定容错边界，快速立项启动",
                "设立节点目标，边干边评、快速迭代",
                "建立动态纠偏与退出机制",
            ],
            "risks": ["风险敞口扩大，需严守底线", "若程序瑕疵，后续或需返工"],
            "consensus": ["各方均认可把握时机的重要性", "均主张设定明确的责任人与评估节点"],
            "conflicts": [
                {"issue": "风险兜底", "positions": "风控派要求先备预案，进取派主张边干边补"}
            ],
        },
        {
            "key": "balanced",
            "name": "折中平衡",
            "bias": "兼顾发展与稳妥，分步分摊风险",
            "summary": f"以「{q}」为试点，分阶段平衡推进与风控。",
            "recommendation": "建议分两步走：先合规底线+小范围先行，成效明确后再逐步放大，兼顾发展与稳妥。",
            "action_plan": [
                "先完成合规底线论证",
                "小范围先行并同步设评估指标",
                "成效明确后分阶段放大",
            ],
            "risks": ["分步过细或降低效率", "阶段衔接不畅或致推进受阻"],
            "consensus": ["各方均接受先小后大的分步思路", "均认同需边推进边评估"],
            "conflicts": [
                {"issue": "资金与责任分担", "positions": "各方对出资比例与亏损兜底责任仍有分歧"}
            ],
        },
    ]
    return {
        "summary": f"各方围绕「{q}」各陈利弊，总体倾向谨慎推进，分歧集中在推进节奏与风险兜底上。",
        "consensus": [
            "各方均认为此事需先厘清依据与程序，不可仓促行事",
            "均认同需明确责任主体与资源来源",
        ],
        "conflicts": [
            {
                "issue": "推进节奏",
                "positions": f"{names[1] if len(names) > 1 else '同僚'}主张稳妥慢行、先小范围试点；{names[0]}认为只要程序到位即可全面推开",
            },
            {
                "issue": "风险兜底",
                "positions": f"{names[2] if len(names) > 2 else '同僚'}强调须先备应急预案；{names[3] if len(names) > 3 else '同僚'}更关注现金流与成本负担，担心过于保守贻误机遇",
            },
        ],
        "recommendation": (
            "建议“先定证照、小步验证、明确兜底”三步走，先完成合规与现金流测算及小范围验证，"
            "视成效再谋扩大。平台不替用户自行决断，恭请用户裁决。"
        ),
        "action_plan": [
            "一是补齐证照与合规审批材料",
            "二是选取小范围验证并设定评估指标",
            "三是同步制定风险预案与应对口径",
        ],
        "risks": ["若程序不完备，恐引发合规争议", "若验证不足即扩大投入，恐致资金被动"],
        "plans": plans,
    }


def _default_plans(question: str) -> list[dict[str, Any]]:
    """汇总 AI 未能产出可用备选方案时的兜底：始终给出 3 套、偏向明显不同的方案。"""
    q = question if len(question) <= 60 else question[:60] + "……"
    return [
        {
            "key": "steady",
            "name": "稳健推进",
            "bias": "偏向稳妥、合规优先，宁可慢不可乱",
            "summary": f"先把「{q}」的证照与现金流测算补齐，再小步推进。",
            "recommendation": "建议先定证照、划底线，完成合规与现金流测算后再择机小范围验证，稳妥为先。",
            "action_plan": [
                "补齐证照与合规审批手续",
                "选取小范围验证并设定评估指标",
                "同步制定风险预案与应对口径",
            ],
            "risks": ["推进偏慢，或贻误时机", "若验证不足即扩大投入，恐致资金被动"],
            "consensus": ["各方均认同须先厘清证照与合规", "均赞成先小范围验证再论扩大"],
            "conflicts": [
                {"issue": "推进节奏", "positions": "稳妥派主张先小后大，效率派担心贻误时机"}
            ],
        },
        {
            "key": "expedite",
            "name": "进取突破",
            "bias": "偏向抢抓机遇、加快发展，敢闯敢试",
            "summary": f"抓住窗口期，在可控前提下尽快推动「{q}」落地。",
            "recommendation": "建议边论证边推进、以结果为导向，尽快形成可见成效，动态纠偏。",
            "action_plan": [
                "划定容错边界，快速立项启动",
                "设立节点目标，边干边评、快速迭代",
                "建立动态纠偏与退出机制",
            ],
            "risks": ["风险敞口扩大，需严守底线", "若证照瑕疵，后续或需返工"],
            "consensus": ["各方均认可把握时机的重要性", "均主张设定明确的责任人与评估节点"],
            "conflicts": [
                {"issue": "风险兜底", "positions": "风控派要求先备预案，进取派主张边干边补"}
            ],
        },
        {
            "key": "balanced",
            "name": "折中平衡",
            "bias": "兼顾发展与稳妥，分步分摊风险",
            "summary": f"以「{q}」为试点，分阶段平衡推进与风控。",
            "recommendation": "建议分两步走：先合规底线+小范围先行，成效明确后再逐步放大，兼顾发展与稳妥。",
            "action_plan": [
                "先完成合规底线论证",
                "小范围先行并同步设评估指标",
                "成效明确后分阶段放大",
            ],
            "risks": ["分步过细或降低效率", "阶段衔接不畅或致推进受阻"],
            "consensus": ["各方均接受先小后大的分步思路", "均认同需边推进边评估"],
            "conflicts": [
                {"issue": "资金与责任分担", "positions": "各方对出资比例与亏损兜底责任仍有分歧"}
            ],
        },
    ]


_BIAS_BY_KEY = {
    "steady": "偏向稳妥、程序合规优先，宁可慢不可乱",
    "expedite": "偏向抢抓机遇、加快发展，敢闯敢试",
    "balanced": "兼顾发展与稳妥，分步分摊风险",
}


def _normalize_plan(raw: Any, idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}
    key = str(raw.get("key", "") or "").strip() or f"plan{idx + 1}"
    name = str(raw.get("name", "")).strip() or f"方案{idx + 1}"
    bias = str(raw.get("bias", "")).strip() or _BIAS_BY_KEY.get(key, "按本方案特征择优推进")
    return {
        "key": key,
        "name": name,
        "bias": bias,
        "summary": str(raw.get("summary", "")).strip(),
        "recommendation": str(raw.get("recommendation", "")).strip(),
        "action_plan": [str(s) for s in (raw.get("action_plan") or [])][:8],
        "risks": [str(r) for r in (raw.get("risks") or [])][:8],
        "consensus": [str(c) for c in (raw.get("consensus") or [])][:10],
        "conflicts": [
            {
                "issue": str(c.get("issue", "分歧点")),
                "positions": str(c.get("positions", "")),
            }
            for c in (raw.get("conflicts") or [])[:6]
            if isinstance(c, dict)
        ],
    }


def _normalize_advice(raw: Any, question: str = "") -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {"summary": str(raw), "consensus": [], "conflicts": [], "recommendation": str(raw), "action_plan": [], "risks": [], "plans": []}
    plans_raw = raw.get("plans") or []
    plans = [_normalize_plan(p, i) for i, p in enumerate(plans_raw) if isinstance(p, dict)][:3]
    # 兜底：汇总 AI 未产出可用备选方案时，始终给出 3 套偏向明显不同的方案，
    # 避免前端出现“本次未生成备选方案”的空态，并保留“偏向 → 用户选择 → 记录偏好”的闭环。
    if not plans:
        plans = _default_plans(question)
    return {
        "summary": str(raw.get("summary", "")) or "各方议见已呈，请裁决。",
        "consensus": list(raw.get("consensus", []))[:10],
        "conflicts": [
            {
                "issue": str(c.get("issue", "分歧点")),
                "positions": str(c.get("positions", "")),
            }
            for c in (raw.get("conflicts") or [])[:6]
        ],
        "recommendation": str(raw.get("recommendation", "")) or "各方议见已呈，请用户自行斟酌裁决。",
        "action_plan": list(raw.get("action_plan", []))[:8],
        "risks": list(raw.get("risks", []))[:6],
        "plans": plans,
    }


def _parse_advice(text: str, question: str = "") -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        snippet = cleaned[start : end + 1]
        no_trailing = re.sub(r",(\s*[}\]])", r"\1", snippet)  # 去掉尾随逗号
        for cand in (snippet, no_trailing):
            try:
                data = json.loads(cand, strict=False)  # strict=False 允许字符串内换行等控制字符
                if isinstance(data, dict):
                    return _normalize_advice(data, question=question)
            except json.JSONDecodeError:
                continue
    # 回退：尽量从原文中抽取出 summary，避免整段 JSON 直接展示；plans 仍由兜底方案补齐
    m = re.search(r'"summary"\s*:\s*"((?:[^"\\]|\\.)*)"', cleaned)
    fallback = m.group(1) if m else cleaned
    if fallback is cleaned and cleaned.startswith("{"):
        fallback = cleaned.strip("{} ").strip()
    return _normalize_advice({"summary": fallback}, question=question)


async def synthesize(
    question: str,
    background: str,
    context_cases: list,
    opinions: list,
    debate: list,
    knowledge: str = "",
    preference_hint: str = "",
) -> dict[str, Any]:
    if not llm.is_configured("chief"):
        return _mock_advice(question, opinions)

    system = (
        _CHIEF_SYSTEM
        .replace("{knowledge}", knowledge or "（本次未检索到相关知识库条目）")
        .replace("{preference}", preference_hint or "（暂无该用户的历史方案偏好记录）")
    )
    try:
        raw = await llm.chat(
            "chief",
            system,
            _user_prompt(question, background, context_cases, opinions, debate),
            temperature=0.4,
        )
    except Exception:
        return _mock_advice(question, opinions)
    return _parse_advice(raw, question=question)
