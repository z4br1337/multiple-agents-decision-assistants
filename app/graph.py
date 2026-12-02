import asyncio
import uuid
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from .agents.analyst import analyze, debate_reply
from .agents.chief import synthesize
from .agents.personas import DEFAULT_PERSONAS, PERSONA_MAP
from .config import settings
from .knowledge.store import knowledge
from .memory import store


class CabinetState(TypedDict, total=False):
    decision_id: str
    question: str
    background: str
    created_at: str
    user_id: str
    context_cases: list
    opinions: list[dict]
    debate: list[dict]
    advice: dict | None
    enable_debate: bool | None


async def _retrieve(state: CabinetState):
    cases = store.find_similar(state["question"], state.get("user_id", ""), limit=3)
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
        analyze(
            p,
            state["question"],
            state.get("background", ""),
            state.get("context_cases", []),
            knowledge.search(p.key, state["question"]),
        )
        for p in DEFAULT_PERSONAS
    ]
    contents = await asyncio.gather(*tasks)
    opinions = [
        {"agent_key": p.key, "agent_name": p.name, "angle": p.angle, "content": c}
        for p, c in zip(DEFAULT_PERSONAS, contents)
    ]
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
    latest: dict[str, str] = {op["agent_key"]: op["content"] for op in state["opinions"]}
    for r in range(1, rounds + 1):
        tasks = []
        for p in DEFAULT_PERSONAS:
            others = [
                (PERSONA_MAP[k].name, c) for k, c in latest.items() if k != p.key
            ]
            tasks.append(
                debate_reply(
                    p,
                    state["question"],
                    latest[p.key],
                    others,
                    knowledge.search(p.key, state["question"]),
                )
            )
        replies = await asyncio.gather(*tasks)
        for p, content in zip(DEFAULT_PERSONAS, replies):
            debate.append({"round": r, "agent_key": p.key, "agent_name": p.name, "content": content})
            latest[p.key] = content
    return {"debate": debate}


async def _synthesize(state: CabinetState):
    advice = await synthesize(
        question=state["question"],
        background=state.get("background", ""),
        context_cases=state.get("context_cases", []),
        opinions=state["opinions"],
        debate=state["debate"],
        knowledge=knowledge.search("chief", state["question"]),
        preference_hint=store.get_preference_hint(state.get("user_id", "")),
    )
    return {"advice": advice}


async def _persist(state: CabinetState):
    store.save_decision(
        decision_id=state["decision_id"],
        question=state["question"],
        background=state.get("background", ""),
        transcript={
            "opinions": state["opinions"],
            "debate": state["debate"],
            "advice": state["advice"],
            "context_cases": state.get("context_cases", []),
        },
        created_at=state["created_at"],
        user_id=state.get("user_id", ""),
    )
    return {}


def _build_graph():
    builder = StateGraph(CabinetState)
    builder.add_node("retrieve", _retrieve)
    builder.add_node("analyze", _analyze)
    builder.add_node("run_debate", _debate)
    builder.add_node("synthesize", _synthesize)
    builder.add_node("persist", _persist)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "analyze")
    builder.add_edge("analyze", "run_debate")
    builder.add_edge("run_debate", "synthesize")
    builder.add_edge("synthesize", "persist")
    builder.add_edge("persist", END)
    return builder.compile()


_graph = _build_graph()


async def run_decision(question: str, background: str = "", enable_debate: bool | None = None,
                       user_id: str = "") -> CabinetState:
    state: CabinetState = {
        "decision_id": uuid.uuid4().hex,
        "question": question.strip(),
        "background": background.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "context_cases": [],
        "opinions": [],
        "debate": [],
        "advice": None,
        "enable_debate": enable_debate,
    }
    return await _graph.ainvoke(state)
