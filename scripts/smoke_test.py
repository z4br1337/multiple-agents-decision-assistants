"""冒烟测试：Mock 模式跑完结构化抽取 -> 数据获取层 -> 四智能体并行票拟 -> 交叉质询 -> 决策汇总 -> 持久化。
不配置 API Key 即可运行，验证 C 端入职内阁全链路。
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.memory import store
from app.graph import run_analysis

JD = """【岗位】海外运营培训生
【工作内容】负责跨境电商平台运营、店铺日常管理、客服回复、促销活动执行。
【用工形式】劳务派遣
【薪酬】月薪 12k-18k，绩效 30%，年终奖随经营情况
【试用期】六个月
【工作地】深圳
"""

CONTRACT = """试用期八个月，试用期工资为转正后 60%；社保按最低基数缴纳；
绩效奖金受“公司经营情况”单方兜底；单方可调整岗位与薪资；
存在培训服务期，违约金 2 万元；需交纳押金 5000 元并扣留身份证复印件；
签约主体为 A 公司，实际办公地为 B 公司，劳动关系主体不一致。
"""

COMPANY_HINT = "某跨境电商有限公司"
CONSTRAINTS = "希望留一线城市，可接受月薪下限 15k，家庭落户在深圳。"


async def main():
    store.init_db()
    state = await run_analysis(
        job=JD,
        contract=CONTRACT,
        company_hint=COMPANY_HINT,
        constraints=CONSTRAINTS,
        enable_debate=True,
        user_id="smoke_user",
    )

    print("===== 关键输出 =====")
    print("analysis_id:", state["analysis_id"])
    print("verdict:", state["verdict"])
    print("risk_levels:", json.dumps(state["risk_levels"], ensure_ascii=False, indent=2))
    print("veto_flags:", json.dumps(state["veto_flags"], ensure_ascii=False, indent=2))
    print("questions count:", len(state["questions"]))
    for q in state["questions"][:5]:
        print("  Q", q["order"], q["ask_to"], q["question"])
    print("advice.summary:", (state["advice"] or {}).get("summary"))
    print("plans:", [p["key"] for p in (state["advice"] or {}).get("plans", [])])
    print("evidence_chain:", json.dumps(state["evidence_chain"], ensure_ascii=False)[:400])
    print("data_gaps:", json.dumps(state["data_gaps"], ensure_ascii=False))
    print("external_facts:", state["external_facts"])

    row = store.get_analysis(state["analysis_id"])
    print("\n===== 持久化 =====")
    print("ID:", row["id"], "status:", row["status"], "verdict:", row.get("verdict"))
    print("created_at:", row["created_at"])

    # 一致性断言：有封驳/redline 时 verdict 不得为 recommend
    assert state["verdict"] != "recommend", "存在红线时 verdict 不应为 recommend"
    assert state["verdict"] == "not_recommend", "预期 not_recommend"
    print("\n[PASS] Mock 全链路与一致性校验通过")


if __name__ == "__main__":
    asyncio.run(main())
