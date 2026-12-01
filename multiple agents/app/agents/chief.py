import json
import re
from typing import Any

from ..config import settings
from ..llm import llm

_CHIEF_SYSTEM = """你是决策平台的决策汇总角色，主持多 Agent 讨论、总览各方意见。
四个分析师已就决策问题各抒己见，可能还经过讨论辩论。请提炼四方共同点与核心共识，梳理分歧焦点，形成综合建议，呈交用户裁决。

输出要求：
1. 严格只输出一个 JSON 对象，不要输出任何其他文字或代码块标记。
2. JSON 结构如下（键名保持英文，全部内容用中文）：
{
  "summary": "一句话概括核心矛盾与总体态势（不超过80字）",
  "consensus": ["四方共识，逐条列出，每条一句"],
  "conflicts": [{"issue": "分歧点标题", "positions": "各方立场摘要"}],
  "recommendation": "综合倾向建议及理由",
  "action_plan": ["建议执行步骤，逐条列出"],
  "risks": ["主要风险及应对，逐条列出"]
}
3. 内容精炼，杜绝空话套话；各条独立成点，不堆砌。
4. 平台仅供参考，无独立决策之权，最终裁决归于用户；分歧须如实呈现，不得替用户决断。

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
                "positions": f"{names[2] if len(names) > 2 else '同僚'}强调须先备应急预案；{names[3] if len(names) > 3 else '同僚'}更关注群众获得感，担心过于保守贻误时机",
            },
        ],
        "recommendation": (
            "建议“先定依据、小步试点、明确兜底”三步走，先完成合规论证与小范围试点，"
            "视成效再谋推广。平台不替用户自行决断，恭请用户裁决。"
        ),
        "action_plan": [
            "一是补齐政策依据与程序材料",
            "二是选取小范围试点并设定评估指标",
            "三是同步制定风险预案与回应口径",
        ],
        "risks": ["若程序不完备，恐引发合规争议", "若试点评估缺位，推广或被舆情反噬"],
    }


def _normalize_advice(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {"summary": str(raw), "consensus": [], "conflicts": [], "recommendation": str(raw), "action_plan": [], "risks": []}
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
    }


def _parse_advice(text: str) -> dict[str, Any]:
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
                    return _normalize_advice(data)
            except json.JSONDecodeError:
                continue
    # 回退：尽量从原文中抽取出 summary，避免整段 JSON 直接展示
    m = re.search(r'"summary"\s*:\s*"((?:[^"\\]|\\.)*)"', cleaned)
    fallback = m.group(1) if m else cleaned
    if fallback is cleaned and cleaned.startswith("{"):
        # 仍是原始 JSON，去掉首尾括号让可读性稍好
        fallback = cleaned.strip("{} ").strip()
    return _normalize_advice({"summary": fallback})


async def synthesize(
    question: str,
    background: str,
    context_cases: list,
    opinions: list,
    debate: list,
    knowledge: str = "",
) -> dict[str, Any]:
    if not llm.is_configured("chief"):
        return _mock_advice(question, opinions)

    system = _CHIEF_SYSTEM.replace(
        "{knowledge}", knowledge or "（本次未检索到相关知识库条目）"
    )
    raw = await llm.chat(
        "chief",
        system,
        _user_prompt(question, background, context_cases, opinions, debate),
        temperature=0.4,
    )
    return _parse_advice(raw)
