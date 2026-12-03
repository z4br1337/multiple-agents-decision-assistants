"""消融实验：逐个关闭四个智能体后的指标降幅，用于证明四维分工的必要性。

通过将 app.llm.llm.is_configured 对指定 key 返回 False，迫使该智能体走 Mock；
对比 baseline 与关闭单智能体后的 verdict / 风险点覆盖变化。
"""
import asyncio
import glob
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.llm as llm_mod
from app.memory import store
from app.graph import run_analysis


def _identified(state) -> str:
    rl = state.get("risk_levels", {}) or {}
    parts = []
    for k in ("redline", "high", "notice"):
        parts.extend(rl.get(k, []))
    parts.extend(v.get("issue", "") for v in state.get("veto_flags", []) or [])
    return " ".join(parts)


async def run_case(state_kwargs, disabled_key=None):
    orig = llm_mod.llm.is_configured
    if disabled_key:
        llm_mod.llm.is_configured = lambda key: False if key == disabled_key else orig(key)
    try:
        return await run_analysis(**state_kwargs)
    finally:
        llm_mod.llm.is_configured = orig


async def main():
    store.init_db()
    files = sorted(glob.glob("eval/cases/*.json"))
    if not files:
        print("未找到案例")
        return
    cases = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
    base_state_kwargs = {k: cases[0].get(k, "") for k in ("job", "contract", "company_hint", "constraints")}
    base_state_kwargs["enable_debate"] = True
    base_state_kwargs["user_id"] = "ablation_user"

    baseline = await run_case(base_state_kwargs)
    print("baseline verdict:", baseline["verdict"])
    print("baseline identified risks:", _identified(baseline)[:200])

    for key in ("job", "comp", "compliance", "stability"):
        state = await run_case(base_state_kwargs, disabled_key=key)
        changed = state["verdict"] != baseline["verdict"]
        ident = _identified(state)
        print(f"\n[disable {key}] verdict={state['verdict']} changed={changed}")
        print("  identified:", ident[:200])
    print("\n[PASS] 消融实验脚本可运行")


if __name__ == "__main__":
    asyncio.run(main())
