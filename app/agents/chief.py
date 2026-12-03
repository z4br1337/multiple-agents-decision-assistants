"""决策汇总：覆盖校验、冲突保留、三档结论、证据链、追问清单。

只做四件事，不重新分析：
1. 覆盖校验（缺项回退）；
2. 冲突仲裁但不抹平（保留双方立场原文）；
3. 生成条件化结论（三档 + 前置条件 + 追问清单）；
4. 留痕与置信度（evidence_chain）。
红线优先：存在 veto_flags / redline 时 verdict 不得为 recommend，本模块用规则层强制保证。
"""

from typing import Any

from ..llm import llm
from ..rules import classify, compute_verdict, risk_conditions
from .personas import CHIEF_KEY, CHIEF_NAME

_CHIEF_SYSTEM = """你是入职内阁的决策汇总大臣，主持廷议、总览四方票拟。
服务对象为中国高校毕业生/应届生，站在**劳动者一侧**：你不替企业筛选或背书，只为毕业生把风险、利弊与追问讲清楚。
四方大臣（岗位与发展 / 薪酬与成本 / 权益与合规 / 组织与稳定）已各抒己见，可能还经过交叉质询。
请提炼共识、梳理分歧焦点、生成条件化结论与追问清单，呈交用户本人批红。
平台只票拟、不批红，输出为风险提示与决策依据，不构成法律意见。
红线优先：权益与合规的红线/封驳项必须原样保留、置于最前，不得以共识或加权平均抵消。

输出要求：
1. 严格只输出一个 JSON 对象，不要输出任何其他文字或代码块标记。
2. JSON 结构（键名英文，内容中文）：
{
  "summary": "一句话概括核心矛盾（不超过80字）",
  "consensus": ["四方共识，逐条"],
  "conflicts": [{"issue": "分歧点", "positions": "各方立场原文摘要"}],
  "conditional_advice": "条件化建议：满足哪些前置条件可转为有条件入职/接受",
  "action_plan": ["入职前应做的事，逐条"],
  "risks": ["主要风险及应对，逐条"]
}
3. 分歧须如实呈现，不得替用户决断；不得编造材料之外的企业事实。
4. 条件化建议要具体、可核验。

【用户处置偏好参考】{preference}
【知识库参考】{knowledge}"""

# 处置策略（三档备选方案）语义固定，内容随结论动态区分
_PLAN_META = {
    "accept": ("接受入职", "红线条目全部消除、高风险条款书面整改"),
    "conditional": ("追问后再定", "按追问清单取得书面答复后复评"),
    "decline": ("放弃该 offer", "红线不可整改或企业拒绝说明"),
}


def _questions(risk_levels: dict, extracted: dict) -> list[dict]:
    qs: list[dict] = []
    order = 1

    def add(ask_to, question, why, bad):
        nonlocal order
        qs.append(
            {
                "order": order,
                "ask_to": ask_to,
                "question": question,
                "why": why,
                "bad_answer_signal": bad,
            }
        )
        order += 1

    # 红线 / 高风险优先
    for issue in risk_levels.get("redline", []):
        add("HR / 法务", f"请就『{issue}』给出书面说明与整改方案。", "红线条目直接影响是否可入职与后续维权", "回避、口头承诺或拒绝书面化")
    for issue in risk_levels.get("high", []):
        add("HR", f"请书面澄清：{issue} 的具体安排与合规依据。", "高风险条款须书面澄清后才能评估", "答非所问或与合同不一致")

    # 通用必问
    add("HR", "劳动合同的签约主体全称与统一社会信用代码是什么？", "决定劳动关系相对方与后续维权对象", "回避或与实际用工方不一致")
    add("HR", "社保与公积金是否以实际工资为基数缴纳？缴纳地在哪里？", "低基数缴纳会造成隐性损失", "含糊其辞或承认按最低基数")
    add("HR", "试用期工资比例、绩效占比与发放条件如何书面约定？", "直接影响真实收入与试用期风险", "仅口头说明、不写入合同")

    if risk_levels.get("unknown"):
        add("HR / 老板", "针对材料未载明的事项，能否提供补充材料或书面说明？", "信息缺失会影响判断完整性", "拒绝提供或拖延")

    return qs


def _evidence_chain(risk_levels: dict, veto_flags: list, opinions: list) -> list[dict]:
    chain: list[dict] = []
    basis_by_issue = {v["issue"]: v.get("basis", "") for v in veto_flags}
    for issue in risk_levels.get("redline", []):
        chain.append({
            "conclusion": issue,
            "agent_key": "compliance",
            "evidence": basis_by_issue.get(issue, "材料中的条款/表述"),
            "evidence_type": "fact",
            "rule_ref": "knowledge/compliance/",
            "confidence": "high",
        })
    for issue in risk_levels.get("high", []):
        chain.append({
            "conclusion": issue,
            "agent_key": "compliance",
            "evidence": basis_by_issue.get(issue, "材料中的条款/表述"),
            "evidence_type": "fact",
            "rule_ref": "knowledge/compliance/",
            "confidence": "high",
        })
    for issue in risk_levels.get("unknown", []):
        chain.append({
            "conclusion": issue,
            "agent_key": "compliance",
            "evidence": "材料未载明，暂无依据",
            "evidence_type": "missing",
            "rule_ref": None,
            "confidence": "low",
        })
    return chain


def _build_plans(verdict: str, risk_levels: dict, conditions: list[str]) -> list[dict]:
    risk_line = "；".join(risk_levels.get("redline", [])[:2]) or "无红线条目"
    high_line = "；".join(risk_levels.get("high", [])[:2]) or "无高风险条目"
    cond_text = "；".join(conditions[:2])
    return [
        {
            "key": "accept",
            "name": _PLAN_META["accept"][0],
            "condition": _PLAN_META["accept"][1],
            "summary": f"若红线条目全部消除，可接受入职；当前红线：{risk_line}。",
            "recommendation": "以书面整改为前置：先消除红线与高风险条款，再按合同逐条确认后入职。",
            "action_plan": ["索取签约主体全称并核对信用代码", "要求书面整改试用期与绩效条款", "确认社保以实际工资为基数缴纳"],
            "risks": ["若仅口头承诺而未整改，风险依旧", "整改后仍需复核实际执行"],
            "consensus": ["各方均认同须先厘清用工主体与合同要件"],
            "conflicts": [{"issue": "是否值得等待整改", "positions": "岗位派认为可等；合规派认为红线不整改不应等"}],
        },
        {
            "key": "conditional",
            "name": _PLAN_META["conditional"][0],
            "condition": _PLAN_META["conditional"][1],
            "summary": "先按追问清单取得书面答复，满足条件后再决定是否入职。",
            "recommendation": f"以答复质量作为判断阈值：{cond_text}。",
            "action_plan": ["按追问清单逐条向 HR 取得书面答复", "核对答复与合同条款是否一致", "保留沟通记录以备维权"],
            "risks": ["企业拖延或拒绝书面答复本身即为风险信号", "答复合格仍需入职后核验"],
            "consensus": ["各方均接受『先追问后决定』的分步思路"],
            "conflicts": [{"issue": "追问的严格程度", "positions": f"合规派要求红线必答；经营派担心追问过多影响 offer"}],
        },
        {
            "key": "decline",
            "name": _PLAN_META["decline"][0],
            "condition": _PLAN_META["decline"][1],
            "summary": f"若红线不可整改或企业拒绝书面说明，放弃该 offer；当前红线：{risk_line}。",
            "recommendation": "红线和主体不一致属于实质合规问题，建议放弃，转向其他更稳妥的机会。",
            "action_plan": ["书面记录企业拒绝整改的事实", "转向其他 offer / 升学 / 考公等备选", "避免在无书面保障下签约"],
            "risks": ["放弃存在沉没成本", "但可避免入职后更大的维权成本"],
            "consensus": ["各方均认同红线不可降级处理"],
            "conflicts": [{"issue": "放弃的时机", "positions": "合规派主张立即止损；岗位派主张再争取一次书面答复"}],
        },
    ]


def _mock_advice(question: str, opinions: list, risk_levels: dict, veto_flags: list, conditions: list) -> dict:
    names = [o["agent_name"] for o in opinions]
    risk_line = "、".join(risk_levels.get("redline", [])) or "无明确红线"
    high_line = "、".join(risk_levels.get("high", [])) or "无高风险"
    return {
        "summary": f"核心矛盾集中在岗位成长性可谈，但用工形式与条款存在实质合规问题（红线：{risk_line}）。",
        "consensus": [
            "须先书面确认签约主体与用工形式一致",
            "试用期与绩效条款须整改为合规表述后再评估",
            "在红线条目消除前，不应给出推荐入职结论",
        ],
        "conflicts": [
            {
                "issue": "是否值得为成长性接受当前用工形式",
                "positions": f"{names[0] if names else '岗位与发展'}认为可谈；{names[2] if len(names) > 2 else '权益与合规'}认为红线不可谈",
            },
            {
                "issue": "推进节奏与追问尺度",
                "positions": "薪酬派要求先细化条款；稳定派担心企业存续风险，主张谨慎",
            },
        ],
        "conditional_advice": f"若签约主体一致、且以下条件满足，可转为有条件入职：{ '；'.join(conditions) }。",
        "action_plan": [
            "向 HR 索取签约主体全称并核对统一社会信用代码",
            "要求书面说明试用期、绩效与社保基数",
            "保留全部沟通记录，作为后续维权依据",
        ],
        "risks": [
            f"高风险条款未整改：{high_line}",
            "若仅口头承诺，入职后维权成本升高",
        ],
        "plans": _build_plans("", risk_levels, conditions),
    }


def _normalize_advice(raw: Any, risk_levels: dict, veto_flags: list, conditions: list) -> dict:
    if not isinstance(raw, dict):
        raw = {"summary": str(raw)}
    return {
        "summary": str(raw.get("summary", "")) or "四方票拟已呈，请用户批红定夺。",
        "consensus": [str(c) for c in (raw.get("consensus") or [])][:10],
        "conflicts": [
            {"issue": str(c.get("issue", "分歧点")), "positions": str(c.get("positions", ""))}
            for c in (raw.get("conflicts") or [])
            if isinstance(c, dict)
        ][:6],
        "conditional_advice": str(raw.get("conditional_advice", "")) or f"前置条件：{'；'.join(conditions)}",
        "action_plan": [str(s) for s in (raw.get("action_plan") or [])][:8],
        "risks": [str(s) for s in (raw.get("risks") or [])][:6],
        "plans": _build_plans("", risk_levels, conditions),
    }


def _parse_advice(text: str, risk_levels: dict, veto_flags: list, conditions: list) -> dict:
    import json
    import re

    cleaned = text.strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        snippet = cleaned[start:end + 1]
        no_trailing = re.sub(r",(\s*[}\]])", r"\1", snippet)
        for cand in (snippet, no_trailing):
            try:
                data = json.loads(cand, strict=False)
                if isinstance(data, dict):
                    return _normalize_advice(data, risk_levels, veto_flags, conditions)
            except json.JSONDecodeError:
                continue
    return _normalize_advice({"summary": cleaned[:200]}, risk_levels, veto_flags, conditions)


async def synthesize(
    question: str,
    contract: str,
    company_hint: str,
    constraints: str,
    context_cases: list,
    opinions: list,
    debate: list,
    knowledge: str = "",
    preference_hint: str = "",
    external_facts: dict | None = None,
    data_gaps: list | None = None,
) -> dict:
    """汇总：返回 verdict / risk_levels / veto_flags / questions / advice / evidence_chain / data_gaps。"""
    risk = classify(question, contract)
    risk_levels = {
        "redline": risk["redline"],
        "high": risk["high"],
        "notice": risk["notice"],
        "unknown": risk["unknown"],
    }
    veto_flags = risk["veto_flags"]
    verdict = compute_verdict(risk_levels, veto_flags)
    conditions = risk_conditions(risk_levels, veto_flags)

    data_gaps = data_gaps or []
    external_facts = external_facts or {"source": "offline", "fetched_at": "", "facts": {}}

    if not llm.is_configured(CHIEF_KEY):
        advice = _mock_advice(question, opinions, risk_levels, veto_flags, conditions)
    else:
        system = (
            _CHIEF_SYSTEM.replace("{knowledge}", knowledge or "（本次未检索到相关知识库条目）")
            .replace("{preference}", preference_hint or "（暂无该用户的历史处置偏好记录）")
        )
        others = "\n\n".join(f"【{o['agent_name']}（{o['angle']}）】\n{o['content']}" for o in opinions)
        debate_txt = ""
        if debate:
            debate_txt = "\n\n【交叉质询记录】\n" + "\n".join(
                f"第{t['round']}轮·{t['agent_name']}：{t['content']}" for t in debate
            )
        user = (
            f"【岗位/决策问题】{question}\n"
            f"【合同条款】{contract or '（未提供）'}\n"
            f"【企业线索】{company_hint or '（未提供）'}\n"
            f"【个人约束】{constraints or '（未提供）'}\n"
            f"【四方票拟】\n{others}{debate_txt}\n\n请输出汇总 JSON。"
        )
        try:
            raw = await llm.chat(CHIEF_KEY, system, user, temperature=0.4)
            advice = _parse_advice(raw, risk_levels, veto_flags, conditions)
        except Exception:
            advice = _mock_advice(question, opinions, risk_levels, veto_flags, conditions)

    questions = _questions(risk_levels, {})
    evidence_chain = _evidence_chain(risk_levels, veto_flags, opinions)

    return {
        "verdict": verdict,
        "risk_levels": risk_levels,
        "veto_flags": veto_flags,
        "questions": questions,
        "advice": advice,
        "evidence_chain": evidence_chain,
        "data_gaps": data_gaps,
        "external_facts": external_facts,
        "conditions": conditions,
    }
