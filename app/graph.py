"""LangGraph 编排：结构化抽取 -> 数据获取层 -> 四智能体并行票拟 -> 交叉质询 -> 决策汇总 -> 持久化。

外部检索集中在数据获取层（仅 stability 可能使用），其余四路票拟并行执行。
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from .agents.analyst import analyze as agent_analyze, debate_reply as agent_debate
from .agents.chief import synthesize
from .agents.personas import DEFAULT_PERSONAS, PERSONA_MAP
from .config import settings
from .datasvc import lookup
from .ingest import extract
from .knowledge.store import knowledge
from .memory import store


class CabinetState(TypedDict, total=False):
    analysis_id: str
    job: str
    contract: str
    company_hint: str
    constraints: str
    created_at: str
    user_id: str
    extracted: dict
    external_facts: dict
    data_gaps: list
    context_cases: list
    opinions: list[dict]
    debate: list[dict]
    verdict: str
    risk_levels: dict
    veto_flags: list
    questions: list[dict]
    advice: dict | None
    evidence_chain: list[dict]
    enable_debate: bool | None


async def _extract(state: CabinetState):
    extracted = extract(state["job"], state.get("contract", ""), state.get("company_hint", ""),
                        state.get("constraints", ""))
    return {"extracted": extracted}


async def _take_data(state: CabinetState):
    res = lookup(state.get("company_hint", ""))
    return {
        "external_facts": res["external_facts"],
        "data_gaps": res["data_gaps"],
    }


async def _retrieve(state: CabinetState):
    cases = store.find_similar(state["job"], state.get("user_id", ""), limit=3)
    return {
        "context_cases": [
            {
                "id": c["id"],
                "question": c["question"],
                "conclusion": c["conclusion"],
                "comment": c.get("comment", ""),
            }
            for c in cases
        ]
    }


async def _analyze(state: CabinetState):
    tasks = [
        agent_analyze(
            p,
            state["job"],
            state.get("contract", ""),
            state.get("company_hint", ""),
            state.get("constraints", ""),
            state.get("context_cases", []),
            knowledge.search(p.key, state["job"]),
        )
        for p in DEFAULT_PERSONAS
    ]
    if settings.agent_parallel:
        results = await asyncio.gather(*tasks)
    else:
        results = []
        for t in tasks:
            results.append(await t)

    opinions = []
    for p, r in zip(DEFAULT_PERSONAS, results):
        opinions.append(
            {
                "agent_key": p.key,
                "agent_name": p.name,
                "angle": p.angle,
                "content": r["content"],
                "confidence": r.get("confidence", "medium"),
                "veto": bool(p.has_veto),
            }
        )
    return {"opinions": opinions}


async def _debate(state: CabinetState):
    if state.get("enable_debate") is False:
        return {}
    rounds = settings.debate_rounds
    if state.get("enable_debate") is True and rounds <= 0:
        rounds = 1
    if rounds <= 0:
        return {}
    debate: list[dict] = []
    latest = {op["agent_key"]: op["content"] for op in state["opinions"]}
    for rnd in range(1, rounds + 1):
        others = [(PERSONA_MAP[k].name, c) for k, c in latest.items()]
        tasks = [
            agent_debate(p, state["job"], latest[p.key], others, knowledge.search(p.key, state["job"]))
            for p in DEFAULT_PERSONAS
        ]
        if settings.agent_parallel:
            replies = await asyncio.gather(*tasks)
        else:
            replies = [await t for t in tasks]
        for p, content in zip(DEFAULT_PERSONAS, replies):
            # 他人：除自己外最近的一位
            other_name, other_content = others[0]
            debate.append(
                {
                    "round": rnd,
                    "agent_key": p.key,
                    "agent_name": p.name,
                    "against": other_name,
                    "issue": "观点分歧与修正",
                    "content": content,
                    "revised": False,
                }
            )
            latest[p.key] = content
    return {"debate": debate}


async def _synthesize(state: CabinetState):
    result = await synthesize(
        question=state["job"],
        contract=state.get("contract", ""),
        company_hint=state.get("company_hint", ""),
        constraints=state.get("constraints", ""),
        context_cases=state.get("context_cases", []),
        opinions=state["opinions"],
        debate=state["debate"],
        knowledge=knowledge.search("chief", state["job"]),
        preference_hint=store.get_preference_hint(state.get("user_id", "")),
        external_facts=state.get("external_facts", {}),
        data_gaps=state.get("data_gaps", []),
    )
    return {
        "verdict": result["verdict"],
        "risk_levels": result["risk_levels"],
        "veto_flags": result["veto_flags"],
        "questions": result["questions"],
        "advice": result["advice"],
        "evidence_chain": result["evidence_chain"],
        "data_gaps": result["data_gaps"],
        "external_facts": result["external_facts"],
    }


async def _persist(state: CabinetState):
    store.save_analysis(
        analysis_id=state["analysis_id"],
        job=state["job"],
        contract=state.get("contract", ""),
        company_hint=state.get("company_hint", ""),
        constraints=state.get("constraints", ""),
        transcript={
            "opinions": state["opinions"],
            "debate": state["debate"],
            "advice": state["advice"],
            "evidence_chain": state.get("evidence_chain", []),
            "data_gaps": state.get("data_gaps", []),
            "risk_levels": state["risk_levels"],
            "veto_flags": state["veto_flags"],
            "questions": state.get("questions", []),
            "external_facts": state.get("external_facts", {}),
            "context_cases": state.get("context_cases", []),
            "verdict": state["verdict"],
        },
        created_at=state["created_at"],
        user_id=state.get("user_id", ""),
    )
    return {}


def _build_graph():
    builder = StateGraph(CabinetState)
    builder.add_node("extract", _extract)
    builder.add_node("take_data", _take_data)
    builder.add_node("retrieve", _retrieve)
    builder.add_node("analyze", _analyze)
    builder.add_node("run_debate", _debate)
    builder.add_node("synthesize", _synthesize)
    builder.add_node("persist", _persist)
    builder.add_edge(START, "extract")
    builder.add_edge("extract", "take_data")
    builder.add_edge("extract", "retrieve")
    builder.add_edge("take_data", "analyze")
    builder.add_edge("retrieve", "analyze")
    builder.add_edge("analyze", "run_debate")
    builder.add_edge("run_debate", "synthesize")
    builder.add_edge("synthesize", "persist")
    builder.add_edge("persist", END)
    return builder.compile()


_graph = _build_graph()


async def run_analysis(job: str, contract: str = "", company_hint: str = "",
                       constraints: str = "", enable_debate: bool | None = None,
                       user_id: str = "") -> CabinetState:
    state: CabinetState = {
        "analysis_id": uuid.uuid4().hex,
        "job": job.strip(),
        "contract": contract.strip(),
        "company_hint": company_hint.strip(),
        "constraints": constraints.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "extracted": {},
        "external_facts": {},
        "data_gaps": [],
        "context_cases": [],
        "opinions": [],
        "debate": [],
        "verdict": "",
        "risk_levels": {},
        "veto_flags": [],
        "questions": [],
        "advice": None,
        "evidence_chain": [],
        "enable_debate": enable_debate,
    }
    return await _graph.ainvoke(state)
