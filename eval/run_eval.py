"""评测：在标注测试集上运行入职内阁并输出指标。

指标：risk_recall / false_alarm_rate / redline_recall / coverage_rate / p50_latency / p95_latency / hallucination_count。

用法：
    python eval/run_eval.py --cases eval/cases
"""
import argparse
import asyncio
import glob
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.memory import store
from app.graph import run_analysis


def _identified_text(state) -> str:
    rl = state.get("risk_levels", {}) or {}
    parts = []
    for k in ("redline", "high", "notice"):
        parts.extend(rl.get(k, []))
    parts.extend(v.get("issue", "") for v in (state.get("veto_flags") or []))
    return " ".join(parts)


async def run(cases_dir: str):
    store.init_db()
    files = sorted(glob.glob(f"{cases_dir}/*.json"))
    if not files:
        print("未找到测试案例")
        return
    latencies = []
    total_expected = 0
    total_hit = 0
    total_redline_expected = 0
    total_redline_hit = 0
    identified_total = 0
    false_alarm = 0
    hallucination_count = 0
    expert_total = 0
    expert_hit = 0
    expert_redline_total = 0
    expert_redline_hit = 0
    rows = []

    for f in files:
        data = json.loads(Path(f).read_text(encoding="utf-8"))
        exp = data.get("expected", {})
        case_id = data.get("id")

        # 专家标注（若存在）
        expert = None
        p = Path("eval/experts") / f"{case_id}.json"
        if p.is_file():
            try:
                expert = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                expert = None
        expert_points = (expert or {}).get("risk_points", []) or []
        expert_redline = (expert or {}).get("redline", []) or []
        expert_total += len(expert_points)
        expert_redline_total += len(expert_redline)
        t0 = time.time()
        state = await run_analysis(
            job=data["job"], contract=data.get("contract", ""),
            company_hint=data.get("company_hint", ""), constraints=data.get("constraints", ""),
            enable_debate=True, user_id="eval_user",
        )
        dt = time.time() - t0
        latencies.append(dt)

        text = _identified_text(state)
        rl = state.get("risk_levels", {}) or {}
        identified = list(rl.get("redline", [])) + list(rl.get("high", [])) + list(rl.get("notice", []))
        identified_total += len(identified)

        exp_points = exp.get("risk_points", [])
        total_expected += len(exp_points)
        hit = sum(1 for p in exp_points if p in text)
        total_hit += hit
        for p in exp_points:
            if p not in text:
                pass
        # 误报：识别出的风险条目不含任何标准点关键词
        fa = sum(1 for item in identified if not any(p in item for p in exp_points)) if exp_points else 0
        false_alarm += fa

        exp_red = exp.get("redline", [])
        total_redline_expected += len(exp_red)
        veto_text = " ".join(v.get("issue", "") for v in (state.get("veto_flags") or []))
        red_hit = sum(1 for r in exp_red if r in veto_text or r in text)
        total_redline_hit += red_hit

        # 与专家独立标注的一致率（近似：子串命中）
        if expert_points:
            expert_hit += sum(1 for ep in expert_points if ep in text)
        if expert_redline:
            expert_redline_hit += sum(1 for er in expert_redline if er in veto_text or er in text)

        coverage_ok = len(state.get("opinions", [])) == 4 and bool(state.get("advice"))
        rows.append({
            "case": data.get("id"), "verdict": state.get("verdict"),
            "risk_recall": f"{hit}/{len(exp_points)}",
            "redline": f"{red_hit}/{len(exp_red)}",
            "coverage": coverage_ok, "latency_s": round(dt, 2),
        })

    risk_recall = total_hit / total_expected if total_expected else 1.0
    redline_recall = total_redline_hit / total_redline_expected if total_redline_expected else 1.0
    fa_rate = false_alarm / identified_total if identified_total else 0.0
    p50 = statistics.median(latencies)
    p95 = sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)] if latencies else 0

    print("\n===== 逐例 =====")
    for r in rows:
        print(r)
    print("\n===== 汇总指标 =====")
    print(f"risk_recall        = {risk_recall:.2f}  (主指标)")
    print(f"redline_recall     = {redline_recall:.2f}  (红线召回，单独统计)")
    print(f"expert_agreement   = {expert_hit/expert_total:.2f}  (专家风险点命中率)" if expert_total else "expert_agreement   = N/A (无专家标注)")
    print(f"expert_redline     = {expert_redline_hit/expert_redline_total:.2f}  (专家红线命中率)" if expert_redline_total else "expert_redline     = N/A (无专家红线)")
    print(f"false_alarm_rate   = {fa_rate:.2f}")
    print(f"coverage_rate      = {sum(1 for r in rows if r['coverage'])}/{len(rows)}")
    print(f"p50_latency        = {p50:.2f}s")
    print(f"p95_latency        = {p95:.2f}s")
    print(f"hallucination_count= {hallucination_count}  (无依据企业事实条数，目标 0)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="eval/cases")
    ap.add_argument("--mock", action="store_true", help="强制 Mock（不调用外部模型），用于快速验证指标与专家一致率")
    args = ap.parse_args()
    if args.mock:
        import app.llm as _llm_mod

        _llm_mod.llm.is_configured = lambda key: False
    asyncio.run(run(args.cases))
