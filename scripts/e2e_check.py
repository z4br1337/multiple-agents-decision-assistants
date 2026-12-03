"""端到端验证：请求本地服务，覆盖 注册 -> 提交分析 -> 查询 -> 处置选择 -> 批红 -> 回填答复 -> 企业查询 全链路。"""
import http.cookiejar
import json
import secrets
import sys
from urllib.parse import quote
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"

_cookiejar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(_cookiejar),
)


def call(method: str, path: str, payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    with _opener.open(req, timeout=180) as resp:
        body = resp.read().decode("utf-8")
        return resp.status, json.loads(body) if body else None


def check(cond, msg):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {msg}")
    if not cond:
        sys.exit(1)


# 1. health（本地可能已配置 Key，故 mock / live 均可）
_, health = call("GET", "/api/health")
check(health["mode"] in ("mock", "live"), f"health mode = {health['mode']}")

# 2. 首页 HTML
with urllib.request.urlopen(BASE + "/", timeout=10) as r:
    html = r.read().decode("utf-8")
check(r.status == 200 and "入职内阁" in html or "入职" in html, "首页 HTML 正常")

# 3. 注册（随机账号）
uname = "u_" + secrets.token_hex(4)
_, user = call("POST", "/api/auth/register", {"username": uname, "password": "P@ssw0rd123"})
check(user["username"] == uname, f"注册成功 {uname}")

# 4. 提交分析
_, ana = call("POST", "/api/analyses", {
    "job": "【岗位】运营培训生\n【用工形式】外包\n【试用期】六个月\n工作内容为一线客服外呼。",
    "contract": "试用期六个月，工资为转正后60%，社保按最低基数缴纳，存在竞业限制、培训服务期违约金。",
    "company_hint": "某电商有限公司",
    "constraints": "希望留在一线城市，可接受月薪下限12k。",
    "enable_debate": False,
})
aid = ana["id"]
check(ana["verdict"] in ("recommend", "conditional", "not_recommend"), f"verdict = {ana['verdict']}")
check(isinstance(ana.get("risk_levels"), dict), "risk_levels 存在")
check(len(ana.get("opinions", [])) == 4, "四位智能体票拟齐全")
check(len(ana.get("questions", [])) >= 1, "生成追问清单")
if ana.get("veto_flags"):
    check(ana["verdict"] != "recommend", "存在封驳时 verdict 不得为 recommend")

# 5. 查询详情
_, detail = call("GET", f"/api/analyses/{aid}")
check(detail["id"] == aid, "详情查询成功")

# 6. 处置选择
_, choice = call("POST", f"/api/analyses/{aid}/choice", {"choice_key": "conditional", "choice_name": "追问后再定"})
check(choice["choice_key"] == "conditional", "处置选择已记录")

# 7. 批红（accept / hold / decline）
_, ruled = call("POST", f"/api/analyses/{aid}/ruling", {"conclusion": "hold", "comment": "先按追问清单核实后再定。"})
check(ruled["status"] == "ruled" and ruled["ruling"]["conclusion"] == "hold", "批红成功")

# 8. 重复批红应 409
try:
    call("POST", f"/api/analyses/{aid}/ruling", {"conclusion": "accept", "comment": "x"})
    check(False, "重复批红应返回 409")
except urllib.error.HTTPError as e:
    check(e.code == 409, "重复批红返回 409")

# 9. 回填答复
_, answered = call("POST", f"/api/analyses/{aid}/answers", {"answers": ["签约主体为 A 公司", "按实际工资缴纳"]})
check(answered["id"] == aid, "答复回填成功")

# 10. 企业查询
_, lookup = call("GET", "/api/companies/lookup?company=" + quote("某电商有限公司"))
check("external_facts" in lookup and "data_gaps" in lookup, "企业查询返回结构正常")

# 11. 历史列表
_, lst = call("GET", "/api/analyses")
check(any(x["id"] == aid for x in lst), "历史列表包含本次记录")

print("\n[PASS] 端到端全链路通过")
