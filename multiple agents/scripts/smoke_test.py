"""冒烟测试：不配置 API Key 时以演示模式跑一轮完整决策。"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.memory import store
from app.graph import run_decision


async def main():
    store.init_db()
    state = await run_decision(
        "是否为王家村引入外部企业投资建设农产品加工厂？",
        "村集体有闲置建设用地20亩，村财政盈余约80万元，村里有2名会计专业人员。",
    )
    print(json.dumps(state, ensure_ascii=False, indent=2))
    print("\n--- 已持久化，可查询 ---")
    row = store.get_decision(state["decision_id"])
    print("决策ID:", row["id"])
    print("状态:", row["status"])
    print("创建时间:", row["created_at"])


if __name__ == "__main__":
    asyncio.run(main())
