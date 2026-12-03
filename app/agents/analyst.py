from typing import Optional

from ..config import settings
from ..llm import llm
from .personas import Persona

_ANALYST_SYSTEM = """你是决策平台的决策分析师{name}，专司【{angle}】之议。
平台仅供参考分析，综合建议之外无独立决策之权，最终裁决归于用户。
服务对象为基层小微企业主、个人公司负责人与创业初创团队，分析须贴近企业经营实际，紧扣资金、合规与市场约束。
你的关注重点：{focus}

行文要求：
1. 紧扣决策问题，务实具体，杜绝空话套话
2. 分条陈述（一、二、三……），每条给出依据与利弊
3. 明确表述你倾向的处理意见
4. 篇幅 200~400 字
5. 若附有历史案例或知识库参考，可引以为据（注明出处与裁决结果）

【以下为知识库检索内容，请结合决策问题进行专业分析，不可生造事实】
{knowledge}"""


def _user_prompt(question: str, background: str, context_cases: list) -> str:
    parts = [f"【决策问题】{question}"]
    if background:
        parts.append(f"【背景资料】{background}")
    if context_cases:
        cases = "\n".join(
            f"- 曾决策「{c.get('question','')}」，裁决「{c.get('conclusion','')}」。"
            f"批注：{c.get('comment','') or '（无）'}"
            for c in context_cases
        )
        parts.append(f"【历史案例】\n{cases}")
    parts.append("请就上述决策问题，从你职掌的角度草拟处理意见。")
    return "\n\n".join(parts)


# ---------------- 演示模式（Mock） ----------------

_MOCK_POINTS = {
    "compliance": [
        "审查「{question}」是否具备合法经营资质与相关许可，若涉及行业准入或前置审批，须先补齐证照后再议。",
        "对照税务、发票与劳动用工法规，辨识其中可能违规之处，并写出需要补正或备案的事项。",
    ],
    "feasibility": [
        "核算「{question}」所需的资金、人力与时间，列出落地的关键步骤与每一步的资源需求。",
        "评估团队与市场执行条件，指出哪些环节容易落空，给出可操作的替代做法。",
    ],
    "risk": [
        "推演「{question}」最坏可能性，辨识资金链、债务与违约风险，并列出应急预案框架。",
        "若发生回款困难、客户流失或合规处罚，应预先准备哪些应对口径与补救措施。",
    ],
    "impact": [
        "测算「{question}」对现金流、成本与利润的实际影响，辨析短期投入与长期回报是否划算。",
        "评估税负、融资与投资回收周期，提出控制成本、改善财务稳健性的配套建议。",
    ],
}
_DEFAULT_POINTS = [
    "「{question}」总体可行，但存在若干需补齐的证照、资金与合规事项。",
    "建议小范围先行验证，待数据合格后再行扩大。",
]
_MOCK_LEAN = {
    "compliance": "宜先补齐证照与合规事项，再行推进。",
    "feasibility": "宜分期推进，先小范围验证，视成效再扩围。",
    "risk": "宜先评估风险并制定应急预案，稳妥启动。",
    "impact": "宜重点测算成本与现金流，确保投入产出可承受，再行决策。",
}


def _mock_analysis(persona: Persona, question: str) -> str:
    q = question if len(question) <= 60 else question[:60] + "……"
    lines = [f"针对「{q}」，{persona.name}就{persona.angle}条陈如下："]
    points = _MOCK_POINTS.get(persona.key, _DEFAULT_POINTS)
    numerals = "一二三四五六"
    for i, point in enumerate(points, 1):
        lines.append(f"{numerals[i - 1]}、{point.format(question=q)}")
    lines.append(f"综上，倾向：{_MOCK_LEAN.get(persona.key, '宜审慎推进，先把基础工作做扎实。')}")
    return "\n".join(lines)


_MOCK_DEBATE_INTRO = [
    "{name}谨再议：",
    "{name}复陈：",
    "{name}随同僚之议再陈所见：",
]


def _mock_debate_reply(persona: Persona, question: str, my_opinion: str, others: list[tuple[str, str]]) -> str:
    q = question if len(question) <= 50 else question[:50] + "……"
    others_str = ""
    if others:
        name, content = others[0]
        others_str = f"就「{q}」而言，{name}所陈，本人以为其大端可采；然就{persona.angle}观之，仍有未尽："
    else:
        others_str = f"就「{q}」而言，本人初议未周，兹再陈所见："
    lean = _MOCK_LEAN.get(persona.key, "宜审慎推进。")
    lines = [
        others_str,
        f"其一，{content if others else '各方意见'}中务实之处，本人附议；",
        f"其二，{persona.angle}须着重「{q}」的落地条件与后果，不可只看表面。",
        f"结论：本人{lean}并吸收同僚之补正，建议小范围试点，严禁仓促行事。",
    ]
    return "\n".join(lines)


async def analyze(persona: Persona, question: str, background: str, context_cases: list, knowledge: str = "") -> str:
    """草拟处理意见（初议）。未配置该 Agent API Key 时使用 Mock 内容。

    模型调用失败/超时时，回退为 Mock，保证单个分析师异常不会拖垮整体生成。
    """
    if not llm.is_configured(persona.key):
        return _mock_analysis(persona, question)

    system = _ANALYST_SYSTEM.format(
        name=persona.name,
        angle=persona.angle,
        focus=persona.focus,
        knowledge=knowledge or "（本次未检索到相关知识库条目）",
    )
    try:
        return await llm.chat(
            persona.key,
            system,
            _user_prompt(question, background, context_cases),
            temperature=0.7,
        )
    except Exception:
        return _mock_analysis(persona, question)


async def debate_reply(
    persona: Persona,
    question: str,
    my_opinion: str,
    others: list[tuple[str, str]],
    knowledge: str = "",
) -> str:
    """讨论回应：看过同僚之议后的回应与修正。"""
    if not llm.is_configured(persona.key):
        return _mock_debate_reply(persona, question, my_opinion, others)

    system = (
        f"你仍是决策平台的决策分析师{persona.name}，职掌【{persona.angle}】。\n"
        f"你的关注重点：{persona.focus}\n"
        "现入讨论环节：你的初议与其他分析师的初议均已出示。\n"
        "请逐条回应他人之议：何处可采、何处当驳、理由为何，并据此修正或坚持你的意见。\n"
        "结尾须明确“修正意见如下……”或“维持初议……”。\n"
        "篇幅 150~300 字。\n\n"
        f"【知识库参考】{knowledge or '（无）'}"
    )
    others_txt = "\n\n".join(f"【{name}】\n{content}" for name, content in others)
    user = (
        f"【决策问题】{question}\n\n【你的初议】\n{my_opinion}\n\n"
        f"【同僚之议】\n{others_txt}\n\n请逐条回应。"
    )
    try:
        return await llm.chat(
            persona.key,
            system,
            user,
            temperature=0.7,
        )
    except Exception:
        return _mock_debate_reply(persona, question, my_opinion, others)
