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
        "小型餐饮店是否值得投入约 20 万元升级堂食与外卖形象，以应对周边竞争？",
        "位于县城社区，月营收约 8 万元，现有员工 4 人，现金流较为紧张。",
    )
    print(json.dumps(state, ensure_ascii=False, indent=2))
    print("\n--- 已持久化，可查询 ---")
    row = store.get_decision(state["decision_id"])
    print("决策ID:", row["id"])
    print("状态:", row["status"])
    print("创建时间:", row["created_at"])


if __name__ == "__main__":
    asyncio.run(main())
