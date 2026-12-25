const BASE = "";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));
const escAttr = (s) => String(s).replace(/'/g, "&#39;");

let currentId = null;

/* ---------- 认证（按账号隔离） ---------- */
let username = null;
let isRegister = false;
const loginPage = $("login-page");
const loginForm = $("login-form");
const loginSubmit = $("login-submit");
const loginSwitchBtn = $("login-switch-btn");
const loginSwitchText = $("login-switch-text");
const loginWelcomeTitle = $("login-welcome-title");
const loginWelcomeSub = $("login-welcome-sub");
const loginError = $("login-error");
const loginTogglePw = $("login-toggle-pw");
const loginPassword = $("login-password");
const currentUserEl = $("current-user");
const logoutBtn = $("logout-btn");

async function checkAuth() {
  try {
    const r = await fetch(`${BASE}/api/auth/me`, { credentials: "include" });
    if (r.ok) {
      const d = await r.json();
      username = d.username || null;
      if (currentUserEl) currentUserEl.textContent = username || "";
      showWorkbench();
      return;
    }
  } catch (_) { /* 未登录或服务未启动 */ }
  showLogin();
}

function showLoginError(msg) {
  if (!loginError) return;
  loginError.textContent = msg || "";
  loginError.classList.toggle("hidden", !msg);
}

async function doAuth(isReg) {
  const u = $("login-username").value.trim();
  const p = $("login-password").value;
  if (!u || !p) { showLoginError("请填写用户名与密码"); return; }
  try {
    const endpoint = isReg ? "/api/auth/register" : "/api/auth/login";
    const r = await fetch(`${BASE}${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ username: u, password: p }),
    });
    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      const fallback = isReg ? "注册失败" : "登录失败";
      showLoginError(e.detail || fallback);
      return;
    }
    await checkAuth();
  } catch (_) {
    showLoginError("网络错误，请确认后端服务已启动");
  }
}

function showLogin() {
  if (loginPage) loginPage.classList.remove("hidden");
  const hero = $("hero-landing");
  if (hero) hero.classList.add("hidden");
  document.querySelectorAll(".nav-item").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(".page").forEach(el => el.classList.add("hidden"));
  if (loginSubmit) loginSubmit.textContent = isRegister ? "注 册" : "登 录";
  if (loginSwitchText) loginSwitchText.textContent = isRegister ? "已有账号？" : "没有账号？";
  if (loginWelcomeTitle) loginWelcomeTitle.textContent = isRegister ? "创建账号" : "欢迎回来";
  if (loginWelcomeSub) loginWelcomeSub.textContent = isRegister
    ? "填写信息，注册后即可登录并保存您的决策记录"
    : "登录后，您的决策记录将按账号独立保存";
  if (loginError) { loginError.textContent = ""; loginError.classList.add("hidden"); }
}

function showWorkbench() {
  if (loginPage) loginPage.classList.add("hidden");
  const hero = $("hero-landing");
  if (hero) hero.classList.remove("hidden");
  if (currentUserEl) currentUserEl.textContent = username || "";
  loadHealth();
}

/* ---------- 分页切换 ---------- */
function showPage(page) {
  document.querySelectorAll(".page").forEach(el => el.classList.add("hidden"));
  document.querySelectorAll(".nav-item").forEach(el => el.classList.remove("active"));
  const target = $(`page-${page}`);
  if (target) target.classList.remove("hidden");
  const active = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (active) active.classList.add("active");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ---------- Hero 首屏 → 工作台 ---------- */
window.enterWork = function (page) {
  const hero = $("hero-landing");
  if (hero) hero.classList.add("hidden");
  const shell = document.querySelector(".app-shell");
  if (shell) shell.classList.remove("hidden");
  showPage(page || "input");
  window.scrollTo({ top: 0, behavior: "smooth" });
};

/* ---------- 健康检查 ---------- */
async function loadHealth() {
  try {
    const r = await fetch(`${BASE}/api/health`);
    const h = await r.json();
    const badge = $("mode-badge");
    if (badge) badge.textContent = h.mode === "mock" ? "演示模式（未配置大模型 API Key）" : "实模型模式";
    const pill = $("status-pill");
    if (pill) pill.textContent = h.mode === "mock" ? "演示模式" : "实模型";
  } catch (_) { /* 服务未启动时忽略 */ }
}

/* ---------- 工具 ---------- */
function showError(msg) {
  const el = $("error-msg");
  if (!el) return;
  el.textContent = msg;
  el.classList.toggle("hidden", !msg);
}

/* ---------- 生成进度 ---------- */
const AGENT_LABELS = [
  { name: "岗位与发展", angle: "值不值得干" },
  { name: "薪酬与成本", angle: "划不划算" },
  { name: "权益与合规", angle: "有没有坑" },
  { name: "组织与稳定", angle: "会不会塌" },
];
let _genTimer = null;
let _consoleTimer = null;

function _genMilestones(enableDebate) {
  const base = [
    { t: "抽取", m: "结构化抽取 JD / 合同条款 / 企业线索…" },
    { t: "取数", m: "数据获取层：缓存优先，核实企业公开信息…" },
    { t: "建议", m: "岗位与发展 · 从岗位真实性与成长空间推演…" },
    { t: "建议", m: "薪酬与成本 · 拆解现金结构与真实时薪…" },
    { t: "建议", m: "权益与合规 · 审查合同要件与用工形式…" },
    { t: "建议", m: "组织与稳定 · 评估企业存续与工作环境…" },
  ];
  const debate = enableDebate
    ? [
        { t: "质询", m: "交叉质询 · 第 1 轮开始" },
        { t: "质询", m: "权益与合规 质询 岗位与发展：发展性不能抵消用工形式风险…" },
        { t: "质询", m: "薪酬与成本 回应：真实时薪与隐性成本需先厘清…" },
        { t: "质询", m: "各方分歧已梳理，进入汇总…" },
      ]
    : [{ t: "汇总", m: "本次关闭交叉质询，直接进入汇总…" }];
  const synth = [
    { t: "汇总", m: "覆盖校验 · 检查四类议题是否全部作答…" },
    { t: "汇总", m: "生成三档结论、追问清单与证据链…" },
    { t: "落库", m: "结果已持久化，准备呈现…" },
  ];
  return base.concat(debate, synth);
}

function _appendConsole(tag, text, kind) {
  const log = $("gen-console-log");
  if (!log) return;
  const t = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  const line = document.createElement("div");
  line.className = "gen-log-line" + (kind ? " " + kind : "");
  line.innerHTML =
    `<span class="gen-log-time">${t}</span>` +
    `<span class="gen-log-tag">${esc(tag)}</span>` +
    `<span class="gen-log-text">${esc(text)}</span>`;
  log.appendChild(line);
  requestAnimationFrame(() => line.classList.add("in"));
  log.scrollTop = log.scrollHeight;
}

function _startGenerating(enableDebate) {
  showPage("answer");
  $("answer-loading").classList.remove("hidden");
  $("answer-result").classList.add("hidden");
  document.querySelector(".gen-progress").classList.remove("is-done", "is-error");

  $("gen-agents").innerHTML = AGENT_LABELS.map(a => `
    <div class="gen-agent-card">
      <div class="gen-agent-head"><span class="gen-agent-name">${esc(a.name)}</span><span class="gen-agent-angle">${esc(a.angle)}</span></div>
      <div class="gen-agent-status"><span class="gen-dot"></span><span class="gen-status-tx">排队等待…</span></div>
      <div class="gen-agent-bar"><span></span></div>
    </div>`).join("");

  const steps = ["结构化抽取", "外部核实", "四路建议", enableDebate ? "交叉质询" : "跳过质询", "汇总落库"];
  $("gen-steps").innerHTML = steps.map(s => `<div class="gen-step"><span class="gen-step-dot"></span>${esc(s)}</div>`).join("");

  $("gen-status-label").textContent = "分析生成中";
  $("gen-percent").textContent = "0%";
  $("gen-bar-fill").style.width = "0%";

  const cards = $("gen-agents").querySelectorAll(".gen-agent-card");
  const txs = $("gen-agents").querySelectorAll(".gen-status-tx");
  const stepEls = $("gen-steps").querySelectorAll(".gen-step");
  const start = Date.now();
  let pct = 0;
  if (_genTimer) clearInterval(_genTimer);
  _genTimer = setInterval(() => {
    const el = (Date.now() - start) / 1000;
    pct = Math.max(pct, 92 * (1 - Math.exp(-el / 14)));
    $("gen-percent").textContent = Math.round(pct) + "%";
    $("gen-bar-fill").style.width = pct.toFixed(1) + "%";
    txs.forEach((tx, i) => {
      if (el >= i * 1.1 && tx.textContent !== "已完成") {
        cards[i].classList.add("thinking");
        tx.textContent = "正在分析…";
      }
    });
    const si = Math.min(steps.length - 1, Math.floor(el / 4));
    stepEls.forEach((s, i) => { s.classList.toggle("active", i === si); s.classList.toggle("done", i < si); });
  }, 250);

  const log = $("gen-console-log");
  log.innerHTML = "";
  $("gen-console-status").textContent = "运行中";
  $("gen-console").classList.remove("is-done", "is-error");
  const milestones = _genMilestones(enableDebate);
  let idx = 0;
  if (_consoleTimer) clearInterval(_consoleTimer);
  _appendConsole("系统", "已接收 offer 材料，启动入职内阁协作…", "sys");
  _consoleTimer = setInterval(() => {
    if (idx < milestones.length) {
      _appendConsole(milestones[idx].t, milestones[idx].m);
      idx++;
    } else {
      const hearts = ["仍在核实关键条款…", "继续交叉验证企业公开信息…", "核对红线与三档结论…", "打磨追问清单…"];
      _appendConsole("…", hearts[(idx - milestones.length) % hearts.length], "live");
      idx++;
    }
  }, 2200);
}

function _finishGenerating(success) {
  if (_genTimer) { clearInterval(_genTimer); _genTimer = null; }
  if (_consoleTimer) { clearInterval(_consoleTimer); _consoleTimer = null; }
  $("gen-percent").textContent = "100%";
  $("gen-bar-fill").style.width = "100%";
  $("gen-status-label").textContent = success ? "分析生成成功" : "分析生成失败";
  document.querySelector(".gen-progress").classList.add(success ? "is-done" : "is-error");
  document.querySelectorAll(".gen-agent-card").forEach(c => {
    c.classList.remove("thinking");
    c.classList.add(success ? "done" : "error");
    const tx = c.querySelector(".gen-status-tx");
    if (tx) tx.textContent = success ? "已完成" : "失败";
  });
  document.querySelectorAll(".gen-step").forEach(s => { s.classList.remove("active"); s.classList.add("done"); });
  $("gen-console-status").textContent = success ? "已完成" : "异常终止";
  $("gen-console").classList.add(success ? "is-done" : "is-error");
  _appendConsole(success ? "完成" : "失败", success ? "分析生成成功，正在呈现结果…" : "生成过程中出现异常。", success ? "ok" : "err");
}

async function submitAnalysis() {
  const job = $("job").value.trim();
  if (!job) { showError("请先粘贴岗位描述"); return; }
  const contract = $("contract").value.trim();
  const company_hint = $("company_hint").value.trim();
  const constraints = $("constraints").value.trim();
  const enableDebate = $("enable-debate") ? $("enable-debate").checked : true;

  const btn = $("submit-btn");
  btn.disabled = true;
  showError("");

  _startGenerating(enableDebate);
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 120000);
  try {
    const r = await fetch(`${BASE}/api/analyses`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job, contract, company_hint, constraints, enable_debate: enableDebate }),
      signal: controller.signal,
    });
    clearTimeout(timeoutId);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    currentId = data.id;
    _finishGenerating(true);
    await new Promise(res => setTimeout(res, 700));
    const stillOnGen = !$("page-answer").classList.contains("hidden") && !$("answer-loading").classList.contains("hidden");
    if (stillOnGen) {
      renderAnalysis(data, "answer");
      $("answer-loading").classList.add("hidden");
      $("answer-result").classList.remove("hidden");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } else {
      loadHistory();
    }
  } catch (err) {
    clearTimeout(timeoutId);
    _finishGenerating(false);
    setTimeout(() => {
      const stillOnGen = !$("page-answer").classList.contains("hidden") && !$("answer-loading").classList.contains("hidden");
      if (stillOnGen) {
        showPage("input");
        showError(err.name === "AbortError" ? "提交失败：生成超时，请稍后重试" : "提交失败：" + err.message);
      } else {
        alert(err.name === "AbortError" ? "提交失败：生成超时，请稍后重试" : "提交失败：" + err.message);
      }
    }, 900);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span class="ph ph-arrow-up"></span>';
  }
}

/* ---------- 结果渲染 ---------- */
const VERDICT_LABEL = { recommend: "建议入职", conditional: "有条件入职", not_recommend: "不建议入职" };
const VERDICT_CLASS = { recommend: "verdict-recommend", conditional: "verdict-conditional", not_recommend: "verdict-not-recommend" };
const CONF_LABEL = { high: "高置信", medium: "中置信", low: "低置信" };

let _renderTarget = "answer";

function _pfxFn(target) {
  return (id) => (target === "history" ? "hist-" + id : id);
}

function renderAnalysis(d, target) {
  if (target === "history" || target === "answer") _renderTarget = target;
  const pfx = _pfxFn(_renderTarget);

  const verdict = d.verdict || "conditional";
  const jobShort = (d.job || "").split("\n")[0].slice(0, 80);
  const company = d.company_hint || "";
  const statusTxt = d.status === "ruled" ? "已决定" : "待决定";

  $(pfx("result-header")).innerHTML = `
    <div class="result-headline">
      <span class="verdict-pill ${VERDICT_CLASS[verdict] || ""}">${VERDICT_LABEL[verdict] || verdict}</span>
      ${company ? `<span class="q-tag">${esc(company)}</span>` : ""}
      <span class="q-tag">${esc(statusTxt)}</span>
      <span class="q-tag">编号 ${esc(d.id)}</span>
    </div>
    <p class="result-job">${esc(jobShort || "（未提供岗位标题）")}</p>
  `;

  const banner = $(pfx("verdict-banner"));
  if (banner) {
    const summary = (d.advice && d.advice.summary) || "";
    banner.className = "verdict-banner " + (VERDICT_CLASS[verdict] || "");
    banner.innerHTML = `<div class="verdict-banner-label">${VERDICT_LABEL[verdict] || verdict}</div><p>${esc(summary)}</p>`;
  }

  const vetoBox = $(pfx("veto-warning"));
  if (vetoBox) {
    const hasVeto = (d.veto_flags || []).length || ((d.risk_levels || {}).redline || []).length;
    vetoBox.classList.toggle("hidden", !hasVeto);
  }

  renderRiskChips(pfx, d.risk_levels || {});
  renderQuestions(pfx, d.questions || []);
  renderOpinions(pfx, d.opinions || []);
  renderDebate(pfx, d.debate || []);
  renderAdvice(pfx, d.advice || {});
  renderEvidence(pfx, d.evidence_chain || [], d.data_gaps || []);
  renderExternalFacts(pfx, d.external_facts || {});
  renderPlans(pfx, d);
  renderRuling(pfx, d);
}

function renderRiskChips(pfx, risk) {
  const box = $(pfx("risk-chips"));
  if (!box) return;
  const groups = [
    { key: "redline", label: "红线", cls: "risk-redline" },
    { key: "high", label: "高风险", cls: "risk-high" },
    { key: "notice", label: "提示", cls: "risk-notice" },
    { key: "unknown", label: "待核实", cls: "risk-unknown" },
  ];
  let html = "";
  groups.forEach(g => {
    const items = risk[g.key] || [];
    if (!items.length) return;
    html += `<div class="risk-group"><span class="risk-group-title ${g.cls}">${g.label} · ${items.length}</span><div class="risk-items">${
      items.map(x => `<span class="risk-chip ${g.cls}">${esc(x)}</span>`).join("")
    }</div></div>`;
  });
  box.innerHTML = html || `<p class="risk-empty">未识别到明显风险条目（仍建议按追问清单核实关键事项）。</p>`;
}

function renderQuestions(pfx, questions) {
  const block = $(pfx("questions-list"));
  if (!block) return;
  const wrap = block.closest(".questions-block");
  if (!questions.length) { if (wrap) wrap.classList.add("hidden"); block.innerHTML = ""; return; }
  if (wrap) wrap.classList.remove("hidden");
  block.innerHTML = questions.map(q => `
    <li class="question-item">
      <div class="q-head"><span class="q-order">${q.order}</span><span class="q-ask">问 ${esc(q.ask_to || "HR")}</span></div>
      <p class="q-ask-text">${esc(q.question)}</p>
      <p class="q-why"><strong>为什么问：</strong>${esc(q.why || "")}</p>
      <p class="q-bad"><strong>答得不合格意味着：</strong>${esc(q.bad_answer_signal || "")}</p>
    </li>`).join("");
}

function renderOpinions(pfx, opinions) {
  const box = $(pfx("opinions"));
  if (!box) return;
  box.innerHTML = opinions.map(op => `
    <div class="opinion-card${op.veto ? " has-veto" : ""}">
      <div class="opinion-head">
        <span class="opinion-name">${esc(op.agent_name)}${op.veto ? ' <span class="veto-tag">否决权</span>' : ""}</span>
        <span class="confidence-badge conf-${esc(op.confidence || "medium")}">${esc(CONF_LABEL[op.confidence] || op.confidence || "")}</span>
      </div>
      <div class="opinion-angle-line">${esc(op.angle || "")}</div>
      <div class="opinion-body">${esc(op.content)}</div>
      <button type="button" class="opinion-toggle">展开详细回答</button>
    </div>`).join("");
}

function renderDebate(pfx, debate) {
  const box = $(pfx("debate"));
  if (!box) return;
  if (!debate.length) {
    box.innerHTML = `<p class="debate-empty">本次无交叉质询（可在新建分析时关闭，或 DEBATE_ROUNDS=0）。</p>`;
    return;
  }
  box.innerHTML = debate.map(t => `
    <div class="debate-turn">
      <div class="debate-meta">第${t.round}轮 · ${esc(t.agent_name)}${t.against ? " → 质询 " + esc(t.against) : ""}</div>
      <div class="debate-body">${esc(t.content)}</div>
    </div>`).join("");
}

function renderAdvice(pfx, a) {
  const box = $(pfx("advice"));
  if (!box) return;
  const parts = [];
  const h4 = (t) => `<h4 class="advice-h">${t}</h4>`;
  if (a.summary) parts.push(h4("核心矛盾") + `<p class="advice-lead">${esc(a.summary)}</p>`);
  if (a.conditional_advice) parts.push(h4("条件化建议") + `<p class="advice-cond">${esc(a.conditional_advice)}</p>`);
  if ((a.consensus || []).length) parts.push(h4("共识") + `<ul class="advice-list">${a.consensus.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`);
  if ((a.conflicts || []).length) parts.push(h4("分歧焦点（保留双方立场）") + a.conflicts.map(c => `<div class="conflict"><strong>${esc(c.issue)}</strong><span>${esc(c.positions)}</span></div>`).join(""));
  if ((a.action_plan || []).length) parts.push(h4("入职前应做") + `<ol class="advice-list advice-ordered">${a.action_plan.map(s => `<li>${esc(s)}</li>`).join("")}</ol>`);
  if ((a.risks || []).length) parts.push(h4("主要风险") + `<ul class="advice-list">${a.risks.map(r => `<li>${esc(r)}</li>`).join("")}</ul>`);
  box.innerHTML = parts.join("") || `<p class="advice-empty">暂无可显示的汇总结论。</p>`;
}

function renderEvidence(pfx, chain, gaps) {
  const box = $(pfx("evidence"));
  if (box) {
    if (!chain.length) {
      box.innerHTML = `<p class="evidence-empty">无证据链条目。</p>`;
    } else {
      box.innerHTML = chain.map(e => `
        <div class="evidence-row">
          <div class="ev-conclusion">${esc(e.conclusion)}</div>
          <div class="ev-meta">
            <span class="ev-agent">${esc(e.agent_key)}</span>
            <span class="ev-type ev-type-${esc(e.evidence_type || "fact")}">${e.evidence_type === "missing" ? "信息缺失" : e.evidence_type === "inference" ? "推断" : "事实"}</span>
            ${e.confidence ? `<span class="ev-conf">${esc(CONF_LABEL[e.confidence] || e.confidence)}</span>` : ""}
          </div>
          <div class="ev-basis">依据：${esc(e.evidence || "")}</div>
        </div>`).join("");
    }
  }
  const gapBox = $(pfx("gaps"));
  if (gapBox) {
    if (!gaps.length) {
      gapBox.innerHTML = `<p class="evidence-empty">无信息缺口。</p>`;
    } else {
      gapBox.innerHTML = `<div class="gaps-title">信息缺口（data_gaps）</div>` +
        gaps.map(g => `<div class="gap-row"><span class="gap-item">${esc(g.item)}</span><span class="gap-reason">${esc(g.reason)}</span></div>`).join("");
    }
  }
}

function renderExternalFacts(pfx, ext) {
  const box = $(pfx("external-facts"));
  if (!box) return;
  const src = ext.source || "offline";
  const srcLabel = src === "cache" ? "缓存命中（不联网）" : src === "offline" ? "离线（未联网）" : "未核实";
  const when = ext.fetched_at ? ` · ${new Date(ext.fetched_at).toLocaleString("zh-CN")}` : "";
  box.innerHTML = `<div class="external-facts-line"><span class="ph ph-database"></span> 企业外部信息：<strong>${srcLabel}</strong>${when}</div>`;
}

function renderPlans(pfx, d) {
  const box = $(pfx("plans"));
  if (!box) return;
  const plans = (d.advice && Array.isArray(d.advice.plans)) ? d.advice.plans : [];
  if (!plans.length) { box.innerHTML = `<p class="plans-empty">本次未生成处置策略。</p>`; return; }
  const chosen = d.choice_key;
  box.innerHTML = plans.map((p, i) => {
    const sel = chosen && chosen === p.key;
    const lists = [];
    if ((p.action_plan || []).length) lists.push(`<div class="plan-block"><h5>执行步骤</h5><ol class="plan-list">${p.action_plan.map(x => `<li>${esc(x)}</li>`).join("")}</ol></div>`);
    if ((p.risks || []).length) lists.push(`<div class="plan-block"><h5>风险与应对</h5><ul class="plan-list">${p.risks.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`);
    return `
      <div class="plan-card${sel ? " selected" : ""}" data-plan-key="${esc(p.key)}">
        <div class="plan-head">
          <div class="plan-title">
            <span class="plan-index">策略 ${String.fromCharCode(65 + i)}</span>
            <span class="plan-name">${esc(p.name || "")}</span>
          </div>
          <button type="button" class="plan-select-btn${sel ? " is-selected" : ""}" data-choice-key="${esc(p.key)}" data-choice-name="${esc(p.name || "")}" ${sel ? "disabled" : ""}>${sel ? "已选择" : "选择此策略"}</button>
        </div>
        ${p.condition ? `<p class="plan-cond"><span class="plan-cond-tag">适用条件</span>${esc(p.condition)}</p>` : ""}
        ${p.summary ? `<p class="plan-summary">${esc(p.summary)}</p>` : ""}
        ${p.recommendation ? `<div class="plan-block"><h5>建议</h5><p class="plan-rec">${esc(p.recommendation)}</p></div>` : ""}
        ${lists.join("")}
      </div>`;
  }).join("");
}

function renderRuling(pfx, d) {
  const box = $(pfx("ruling"));
  if (!box) return;
  const label = { accept: "接受入职", hold: "追问后再定", decline: "放弃该 offer" };
  if (d.ruling) {
    box.innerHTML = `
      <div class="ruling-record">
        <span class="ruling-conclusion">${esc(label[d.ruling.conclusion] || d.ruling.conclusion)}</span>
        <span>${esc(d.ruling.comment || "（无批注）")}</span>
        <span class="ruling-time">${esc(d.ruling.ruled_at || "")}</span>
      </div>
      <p class="ruling-done-hint">此记录已有决定，已归档。</p>`;
    return;
  }
  box.innerHTML = `
    <div class="ruling-actions">
      <button class="btn-ruling btn-approve" data-ruling="accept">接受入职</button>
      <button class="btn-ruling" data-ruling="hold">追问后再定</button>
      <button class="btn-ruling btn-reject" data-ruling="decline">放弃该 offer</button>
    </div>
    <div class="ruling-form">
      <label class="label">批注（可选）</label>
      <textarea id="${pfx("ruling-comment")}" placeholder="您对该结论的判断或备注……"></textarea>
    </div>`;
}

/* ---------- 交互：决定 / 处置选择 / 答复回填 ---------- */
async function submitRuling(conclusion, target) {
  if (target === "history" || target === "answer") _renderTarget = target;
  const pfx = _pfxFn(_renderTarget);
  const commentEl = $(pfx("ruling-comment"));
  const comment = commentEl ? commentEl.value.trim() : "";
  try {
    const r = await fetch(`${BASE}/api/analyses/${currentId}/ruling`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conclusion, comment }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    renderAnalysis(data, _renderTarget);
    loadHistory();
  } catch (err) {
    alert("决定提交失败：" + err.message);
  }
}

async function submitChoice(key, name, target) {
  if (target === "history" || target === "answer") _renderTarget = target;
  try {
    const r = await fetch(`${BASE}/api/analyses/${currentId}/choice`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ choice_key: key, choice_name: name }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    renderAnalysis(data, _renderTarget);
  } catch (err) {
    alert("记录处置偏好失败：" + err.message);
  }
}

async function submitAnswers() {
  const ta = $("answer-answers");
  if (!ta) return;
  const answers = ta.value.split("\n").map(s => s.trim()).filter(Boolean);
  if (!answers.length) { alert("请先填写答复内容"); return; }
  try {
    const r = await fetch(`${BASE}/api/analyses/${currentId}/answers`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    alert("答复已回填，系统将据此做增量复核（复用同一记录）。");
    const data = await r.json();
    renderAnalysis(data, "answer");
    loadHistory();
  } catch (err) {
    alert("答复回填失败：" + err.message);
  }
}

/* ---------- 历史 ---------- */
async function loadHistory() {
  try {
    const r = await fetch(`${BASE}/api/analyses`);
    const list = await r.json();
    const ul = $("history-list");
    ul.innerHTML = list.map(d => {
      const v = d.verdict || "conditional";
      const redline = ((d.risk_levels || {}).redline || []).length;
      const meta = [];
      meta.push(`<span class="hist-verdict ${VERDICT_CLASS[v] || ""}">${VERDICT_LABEL[v] || v}</span>`);
      if (redline) meta.push(`<span class="hist-redline">红线 ${redline}</span>`);
      if (d.status === "ruled") meta.push(`决定：${esc(d.ruling.conclusion)}`);
      meta.push(new Date(d.created_at).toLocaleString("zh-CN"));
      const title = (d.job || "").split("\n")[0].slice(0, 60);
      return `
        <li onclick="loadAnalysis('${escAttr(d.id)}')">
          <div class="history-q">${esc(title)}${d.company_hint ? " · " + esc(d.company_hint) : ""}</div>
          <div class="history-meta">${meta.join(" &nbsp; ")}</div>
        </li>`;
    }).join("") || `<li class="history-empty">暂无记录，去「新建分析」提交第一份 offer 吧。</li>`;
  } catch (_) { /* 忽略 */ }
}

async function loadAnalysis(id) {
  try {
    const r = await fetch(`${BASE}/api/analyses/${id}`);
    const d = await r.json();
    currentId = id;
    renderAnalysis(d, "history");
    showPage("history-detail");
  } catch (err) {
    alert("加载失败：" + err.message);
  }
}

/* ---------- 事件绑定 ---------- */
document.querySelectorAll(".nav-item").forEach(btn => {
  btn.addEventListener("click", () => showPage(btn.dataset.page));
});
$("analysis-form") && $("analysis-form").addEventListener("submit", (e) => { e.preventDefault(); submitAnalysis(); });
$("back-to-input") && $("back-to-input").addEventListener("click", () => showPage("input"));
$("back-to-history") && $("back-to-history").addEventListener("click", () => showPage("history"));
$("refresh-history") && $("refresh-history").addEventListener("click", loadHistory);
$("submit-answers") && $("submit-answers").addEventListener("click", submitAnswers);

/* 意见卡片展开（answer / history 各自独立） */
const bindOpinionToggle = (elId, target) => {
  const el = $(elId);
  if (!el) return;
  el.addEventListener("click", (e) => {
    const btn = e.target.closest(".opinion-toggle");
    if (!btn) return;
    const card = btn.closest(".opinion-card");
    const expanded = card.classList.toggle("expanded");
    btn.textContent = expanded ? "收起" : "展开详细回答";
  });
};
bindOpinionToggle("opinions", "answer");
bindOpinionToggle("hist-opinions", "history");

/* 处置策略选择 */
const bindPlanSelect = (elId, target) => {
  const el = $(elId);
  if (!el) return;
  el.addEventListener("click", (e) => {
    const btn = e.target.closest(".plan-select-btn");
    if (!btn || btn.disabled) return;
    if (!currentId) { alert("分析尚未生成完成，请稍候。"); return; }
    submitChoice(btn.dataset.choiceKey, btn.dataset.choiceName || "", target);
  });
};
bindPlanSelect("plans", "answer");
bindPlanSelect("hist-plans", "history");

/* 决定按钮（answer / history） */
const bindRuling = (elId, target) => {
  const el = $(elId);
  if (!el) return;
  el.addEventListener("click", (e) => {
    const btn = e.target.closest(".btn-ruling");
    if (!btn) return;
    submitRuling(btn.dataset.ruling, target);
  });
};
bindRuling("ruling", "answer");
bindRuling("hist-ruling", "history");

/* 交叉质询折叠 */
document.querySelectorAll(".block-toggle").forEach(btn => {
  btn.addEventListener("click", () => {
    const list = $(btn.dataset.target);
    if (!list) return;
    const section = btn.closest(".debate-block");
    const collapsed = section.classList.toggle("collapsed");
    btn.textContent = collapsed ? "查看详情" : "收起";
  });
});

/* ---------- 登录 / 注册绑定 ---------- */
loginSwitchBtn && loginSwitchBtn.addEventListener("click", () => {
  isRegister = !isRegister;
  showLogin();
});
loginForm && loginForm.addEventListener("submit", (e) => {
  e.preventDefault();
  doAuth(isRegister);
});
loginTogglePw && loginTogglePw.addEventListener("click", () => {
  if (!loginPassword) return;
  const show = loginPassword.type === "password";
  loginPassword.type = show ? "text" : "password";
  loginTogglePw.setAttribute("aria-pressed", String(!show));
});
logoutBtn && logoutBtn.addEventListener("click", async () => {
  try {
    await fetch(`${BASE}/api/auth/logout`, { method: "POST", credentials: "include" });
  } catch (_) { /* 忽略 */ }
  username = null;
  showLogin();
});

/* ---------- 移动端侧栏抽屉 ---------- */
(function initSidebarDrawer() {
  const toggle = $("sidebar-toggle");
  const backdrop = $("sidebar-backdrop");
  const sidebar = document.querySelector(".sidebar");
  if (!toggle || !sidebar) return;
  const setOpen = (open) => {
    sidebar.classList.toggle("open", open);
    backdrop && backdrop.classList.toggle("show", open);
    toggle.setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("drawer-open", open);
  };
  const isOpen = () => sidebar.classList.contains("open");
  toggle.addEventListener("click", () => setOpen(!isOpen()));
  backdrop && backdrop.addEventListener("click", () => setOpen(false));
  document.querySelectorAll(".nav-item").forEach((btn) =>
    btn.addEventListener("click", () => setOpen(false))
  );
  // 窗口变宽时自动收起抽屉
  window.addEventListener("resize", () => { if (window.innerWidth > 760 && isOpen()) setOpen(false); });
})();

/* ---------- 新建分析 composer 展开 + 自动增高 ---------- */
(function initComposer() {
  const form = $("analysis-form");
  const moreBtn = $("composer-more-btn");
  const job = $("job");
  if (!form) return;
  const setExpanded = (open) => {
    form.classList.toggle("expanded", open);
    if (moreBtn) moreBtn.setAttribute("aria-expanded", String(open));
  };
  if (moreBtn) {
    moreBtn.addEventListener("click", () => setExpanded(!form.classList.contains("expanded")));
  }
  if (job) {
    job.addEventListener("focus", () => setExpanded(true));
    const grow = () => {
      job.style.height = "auto";
      job.style.height = Math.min(job.scrollHeight, window.innerHeight * 0.5) + "px";
    };
    job.addEventListener("input", grow);
    grow();
  }
})();

/* ---------- 初始化 ---------- */
checkAuth();
