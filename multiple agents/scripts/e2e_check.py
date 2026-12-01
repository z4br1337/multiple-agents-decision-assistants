"""端到端验证：请求本地服务，检查提交→查询→裁决全链路（输出 ASCII 转义，避免控制台编码干扰）。"""
import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"

# 本地服务不走系统代理
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(method: str, path: str, payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    with _opener.open(req, timeout=30) as resp:
        body = resp.read().decode("utf-8")
        return resp.status, json.loads(body) if body else None


def check(cond, msg):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {msg}")
    if not cond:
        sys.exit(1)


# 1. health
_, health = call("GET", "/api/health")
check(health["mode"] == "mock", f"health mode = {health['mode']}")

# 2. 首页 HTML
with urllib.request.urlopen(BASE + "/", timeout=10) as r:
    html = r.read().decode("utf-8")
check(r.status == 200 and "Agent决策辅助平台" in html, "首页 HTML 正常，包含标题")

# 3. 提交决策
_, d = call(
    "POST",
    "/api/decisions",
    {"question": "是否为王家村引入外部企业投资建设农产品加工厂？", "background": "村集体有闲置建设用地20亩，村财政盈余约80万元。"},
)
check(d["status"] == "pending", f"提交后状态 = {d['status']}")
check(len(d["opinions"]) == 4, f"四个分析师意见数 = {len(d['opinions'])}")
check(len(d["debate"]) == 4, f"讨论记录条数 = {len(d['debate'])}")
check(bool(d["advice"]["recommendation"]), "综合建议包含推荐意见")
did = d["id"]
print("     decision_id =", did)
print("     opinion keys =", [o["agent_key"] for o in d["opinions"]])

# 4. 查询详情
_, d2 = call("GET", f"/api/decisions/{did}")
check(d2["id"] == did and d2["question"] == d["question"], "详情查询与题干一致")

# 5. 列表
_, lst = call("GET", "/api/decisions")
check(any(x["id"] == did for x in lst), f"历史列表包含新决策（共 {len(lst)} 条）")

# 6. 裁决
_, ruled = call(
    "POST",
    f"/api/decisions/{did}/ruling",
    {"conclusion": "通过", "comment": "先试点，务必稳妥。"},
)
check(ruled["status"] == "ruled", f"裁决后状态 = {ruled['status']}")
check(ruled["ruling"]["conclusion"] == "通过", "裁决结论正确")
check(ruled["ruling"]["comment"] == "先试点，务必稳妥。", "裁决批注往返一致（编码无损坏）")

# 7. 重复裁决应 409
try:
    call("POST", f"/api/decisions/{did}/ruling", {"conclusion": "驳回", "comment": ""})
    check(False, "重复裁决应被拒绝")
except urllib.error.HTTPError as e:
    check(e.code == 409, f"重复裁决被拒绝（HTTP {e.code}）")

# 8. 再次提交同类问题，应能检索到历史案例
_, d3 = call("POST", "/api/decisions", {"question": "王家村是否应该引入外部企业投资？", "background": ""})
check(len(d3["context_cases"]) >= 1, f"历史案例检索命中 {len(d3['context_cases'])} 条")

print("\nALL CHECKS PASSED")
