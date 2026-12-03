const BASE = "";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

let currentId = null;

/* ---------- 分页切换 ---------- */
function showPage(page) {
  document.querySelectorAll(".page").forEach(el => el.classList.add("hidden"));
  document.querySelectorAll(".nav-item").forEach(el => el.classList.remove("active"));
  $(`page-${page}`).classList.remove("hidden");
  const active = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (active) active.classList.add("active");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ---------- 健康检查 ---------- */
async function loadHealth() {
  try {
    const r = await fetch(`${BASE}/api/health`);
    const h = await r.json();
    const badge = $("mode-badge");
    if (h.mode === "mock") {
      badge.textContent = "演示模式（未配置大模型 API Key）";
    } else {
      badge.textContent = `实模型：${h.model || "default"}`;
    }
    // 状态药丸（呈递页）
    const pill = $("status-pill");
    if (pill) pill.textContent = h.mode === "mock" ? "演示模式" : "实模型";
  } catch (_) { /* 服务未启动时忽略 */ }
}

/* ---------- 工具 ---------- */
function showError(msg) {
  const el = $("error-msg");
  el.textContent = msg;
  el.classList.remove("hidden");
}

/* ---------- 呈递奏疏 ---------- */
const AGENT_LABELS = [
  { name: "林分析师", angle: "合规与法务" },
  { name: "沈分析师", angle: "经营与可行" },
  { name: "赵分析师", angle: "经营风险" },
  { name: "顾分析师", angle: "公司财政" },
];
let _genTimer = null;
let _consoleTimer = null;

function _genMilestones(enableDebate) {
  const base = [
    { t: "检索", m: "检索历史案例库与知识库…" },
    { t: "检索", m: "已命中若干相关历史裁决记录" },
    { t: "分析", m: "林分析师 开始从合规与法务角度推演…" },
    { t: "分析", m: "沈分析师 评估经营条件与资源投入…" },
    { t: "分析", m: "赵分析师 推演经营风险与资金底线…" },
    { t: "分析", m: "顾分析师 测算公司财政影响与成本收益…" },
    { t: "分析", m: "四位分析师初议已成形" },
  ];
  const debate = enableDebate
    ? [
        { t: "辩论", m: "讨论辩论 · 第 1 轮开始" },
        { t: "辩论", m: "林分析师 回应同僚之议，坚持合规前置…" },
        { t: "辩论", m: "沈分析师 就推进节奏提出修正意见…" },
        { t: "辩论", m: "赵分析师 补充风险兜底与应急预案…" },
        { t: "辩论", m: "顾分析师 强调现金流稳健与成本可控…" },
        { t: "辩论", m: "四方分歧已梳理，进入汇总…" },
      ]
    : [{ t: "汇总", m: "本次跳过讨论辩论，直接汇总裁定…" }];
  const synth = [
    { t: "汇总", m: "决策汇总 · 提炼四方共识…" },
    { t: "汇总", m: "梳理主要分歧焦点…" },
    { t: "汇总", m: "形成综合建议与风险应对…" },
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

  const steps = ["检索历史案例", "四位分析师分析", enableDebate ? "讨论辩论" : "跳过辩论", "汇总决策建议"];
  $("gen-steps").innerHTML = steps.map(s => `<div class="gen-step"><span class="gen-step-dot"></span>${esc(s)}</div>`).join("");

  $("gen-status-label").textContent = "决策生成中";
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
        tx.textContent = "正在思考…";
      }
    });
    const si = Math.min(steps.length - 1, Math.floor(el / 4));
    stepEls.forEach((s, i) => { s.classList.toggle("active", i === si); s.classList.toggle("done", i < si); });
  }, 250);

  // 思考工作台：按里程碑逐步滚动呈现
  const log = $("gen-console-log");
  log.innerHTML = "";
  $("gen-console-status").textContent = "运行中";
  $("gen-console").classList.remove("is-done", "is-error");
  const milestones = _genMilestones(enableDebate);
  let idx = 0;
  if (_consoleTimer) clearInterval(_consoleTimer);
  _appendConsole("系统", "已接收决策问题，启动多 Agent 协作…", "sys");
  _consoleTimer = setInterval(() => {
    if (idx < milestones.length) {
      _appendConsole(milestones[idx].t, milestones[idx].m);
      idx++;
    } else {
      // 里程碑已全部呈现但仍在等待模型：追加心跳，避免冷场
      const hearts = ["仍在权衡各方利弊…", "继续深入推演边界情形…", "核对共识与分歧的措辞…", "打磨综合建议…"];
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
  $("gen-status-label").textContent = success ? "决策生成成功" : "决策生成失败";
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
  _appendConsole(
    success ? "完成" : "失败",
    success ? "决策生成成功，正在呈现结果…" : "生成过程中出现异常。",
    success ? "ok" : "err"
  );
}

async function submitDecision() {
  const question = $("question").value.trim();
  const background = $("background").value.trim();
  if (!question) {
    showError("请先填写决策问题");
    return;
  }
  const btn = $("submit-btn");
  btn.disabled = true;
  showError("");

  const enableDebate = $("enable-debate") ? $("enable-debate").checked : true;

  _startGenerating(enableDebate);
  const controller = new AbortController();
  let timeoutId = setTimeout(() => controller.abort(), 100000);
  try {
    const r = await fetch(`${BASE}/api/decisions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, background, enable_debate: enableDebate }),
      signal: controller.signal,
    });
    clearTimeout(timeoutId);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    currentId = data.id;
    _finishGenerating(true);
    await new Promise(res => setTimeout(res, 750));
    // 入口分离：若用户在等待期间已切去查看历史或其它页面，不强制跳转，
    // 结果已保存至后端，用户可在历史决策中找到；否则再展示结果。
    const stillOnGen = !$("page-answer").classList.contains("hidden") && !$("answer-loading").classList.contains("hidden");
    if (stillOnGen) {
      renderDecision(data, "answer");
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
    btn.textContent = "提交决策";
  }
}

let _renderTarget = "answer";
function renderDecision(d, target) {
  if (target === "history" || target === "answer") _renderTarget = target;
  const pfx = (id) => (_renderTarget === "history" ? "hist-" + id : id);
  $(pfx("result-header")).innerHTML = `
    <p class="q-text">${esc(d.question)}</p>
    <span class="q-tag">决策编号：${esc(d.id)}</span>
    <span class="q-tag">${d.status === "ruled" ? "已裁决" : "待裁决"}</span>
  `;

  const ctx = $(pfx("context-box"));
  if (d.context_cases && d.context_cases.length) {
    ctx.classList.remove("hidden");
    ctx.innerHTML = `
      <strong>参考案例（历史决策）：</strong>
      <ul style="margin:6px 0 0;padding-left:18px;font-size:12px;color:#a1a1aa;">
        ${d.context_cases.map(c =>
          `<li>${esc(c.question)} → <strong>${esc(c.conclusion)}</strong>${c.comment ? `（${esc(c.comment)}）` : ""}</li>`
        ).join("")}
      </ul>`;
  } else {
    ctx.classList.add("hidden");
  }

  $(pfx("opinions")).innerHTML = (d.opinions || []).map(op => `
    <div class="opinion-card">
      <div class="opinion-head">
        <span class="opinion-name">${esc(op.agent_name)}</span>
        <span class="opinion-angle">${esc(op.angle)}</span>
      </div>
      <div class="opinion-body">${esc(op.content)}</div>
      <button type="button" class="opinion-toggle">了解详细回答</button>
    </div>
  `).join("");

  if (d.debate && d.debate.length) {
    $(pfx("debate")).innerHTML = (d.debate || []).map(t => `
      <div class="debate-turn">
        <div class="meta">第${t.round}轮 · ${esc(t.agent_name)}</div>
        <div>${esc(t.content)}</div>
      </div>
    `).join("");
  } else {
    $(pfx("debate")).innerHTML = `<p style="color:#71717a;font-size:13px;">本次无讨论环节（可在 .env 中设置 DEBATE_ROUNDS 开启）。</p>`;
  }

  let a = d.advice || {};
  if (a && typeof a.summary === "string" && a.summary.trim().startsWith("{")) {
    try { const parsed = JSON.parse(a.summary); if (parsed && typeof parsed === "object") a = parsed; } catch (_) { /* 保留原文 */ }
  }
  const h4 = (t) => `<h4 class="advice-h">${t}</h4>`;
  const boldLead = (s) => {
    const t = esc(s);
    const m = t.match(/^([^：:，,。；;]{2,28})([：:，,。；;])([\s\S]*)$/);
    return m ? `<strong>${m[1]}</strong>${m[2]}${m[3]}` : t;
  };
  const parts = [];
  if (a.summary) parts.push(h4("总结") + `<p class="advice-lead">${boldLead(a.summary)}</p>`);
  if ((a.consensus || []).length) {
    parts.push(h4("共识") + `<ul class="advice-list">${a.consensus.map(c => `<li>${boldLead(c)}</li>`).join("")}</ul>`);
  }
  if ((a.conflicts || []).length) {
    parts.push(h4("分歧点") + a.conflicts.map(c => `<div class="conflict"><strong>${esc(c.issue)}</strong><span>${esc(c.positions)}</span></div>`).join(""));
  }
  if (a.recommendation) parts.push(h4("综合建议") + `<p class="advice-summary">${boldLead(a.recommendation)}</p>`);
  if ((a.action_plan || []).length) {
    parts.push(h4("建议步骤") + `<ol class="advice-list advice-ordered">${a.action_plan.map(s => `<li>${boldLead(s)}</li>`).join("")}</ol>`);
  }
  if ((a.risks || []).length) {
    parts.push(h4("风险与应对") + `<ul class="advice-list">${a.risks.map(r => `<li>${boldLead(r)}</li>`).join("")}</ul>`);
  }
  $(pfx("advice")) && ($(pfx("advice")).innerHTML = parts.join(""));
  renderPlans(pfx, d, a);

  const rulingBox = $(pfx("ruling"));
  if (d.ruling) {
    rulingBox.innerHTML = `
      <div class="ruling-record">
        <span class="ruling-conclusion">${esc(d.ruling.conclusion)}</span>
        ${esc(d.ruling.comment ? "裁决：" + d.ruling.comment : "")}
        <span style="font-size:11px;margin-left:10px;opacity:0.8;">(${esc(d.ruling.ruled_at)})</span>
      </div>
      <p style="font-size:11px;margin-top:8px;color:rgba(255,255,255,0.8);">此决策已有裁决，决策已归档。</p>
    `;
  } else {
    rulingBox.innerHTML = `
      <div class="ruling-actions">
        <button class="btn-ruling btn-approve" onclick="submitRuling('通过', '${_renderTarget}')">通过</button>
        <button class="btn-ruling btn-reject" onclick="submitRuling('驳回', '${_renderTarget}')">驳回</button>
        <button class="btn-ruling" onclick="submitRuling('修改', '${_renderTarget}')">修改</button>
      </div>
      <div class="ruling-form">
        <label class="label">裁决批注（可选）</label>
        <textarea id="${pfx("ruling-comment")}" placeholder="您对该建议的裁决意见……"></textarea>
        <p class="hint" style="margin-top:6px;">提交后，该决策将标记为已裁决并保存入档，供后续决策参考。</p>
      </div>`;
  }
}

function renderPlans(pfx, d, a) {
  const box = $(pfx("plans"));
  if (!box) return;
  const plans = Array.isArray(a.plans) ? a.plans : [];
  if (!plans.length) {
    box.innerHTML = `<div class="plans-empty">本次未生成备选方案。${a.summary ? esc(a.summary) : ""}</div>`;
    return;
  }
  const chosen = d.chosen_plan;
  const bl = (s) => {
    const t = esc(s);
    const m = t.match(/^([^<，。；;:：]{2,28})([，。；;:：])([\s\S]*)$/);
    return m ? `<strong>${m[1]}</strong>${m[2]}${m[3]}` : t;
  };
  const listLi = (arr, ordered) => {
    const tag = ordered ? "ol" : "ul";
    return `<${tag} class="plan-list">${arr.map(x => `<li>${bl(x)}</li>`).join("")}</${tag}>`;
  };
  box.innerHTML = plans.map((p, i) => {
    const sel = chosen && chosen === p.key;
    const folds = [];
    if ((p.consensus || []).length) folds.push(`<div class="plan-fold-sec"><h6>共识</h6>${listLi(p.consensus, false)}</div>`);
    if ((p.conflicts || []).length) folds.push(`<div class="plan-fold-sec"><h6>分歧</h6>${p.conflicts.map(c => `<div class="plan-conflict"><strong>${esc(c.issue)}</strong><span>${esc(c.positions)}</span></div>`).join("")}</div>`);
    const fold = folds.length ? `<details class="plan-fold"><summary>共识与分歧（点击展开）</summary>${folds.join("")}</details>` : "";
    return `
      <div class="plan-card${sel ? " selected" : ""}" data-plan-key="${esc(p.key || "")}">
        <div class="plan-head">
          <div class="plan-title">
            <span class="plan-index">方案 ${String.fromCharCode(65 + i)}</span>
            <span class="plan-name">${esc(p.name || ("方案" + (i + 1)))}</span>
          </div>
          <button type="button" class="plan-select-btn${sel ? " is-selected" : ""}" data-plan-key="${esc(p.key || "")}" data-plan-name="${esc(p.name || "")}" ${sel ? "disabled" : ""}>${sel ? "已选择" : "选择此方案"}</button>
        </div>
        ${p.bias ? `<p class="plan-bias"><span class="plan-bias-tag">偏向</span>${esc(p.bias)}</p>` : ""}
        ${p.summary ? `<p class="plan-summary">${bl(p.summary)}</p>` : ""}
        ${p.recommendation ? `<div class="plan-block"><h5>综合建议</h5><p class="plan-rec">${bl(p.recommendation)}</p></div>` : ""}
        ${(p.action_plan || []).length ? `<div class="plan-block"><h5>建议步骤</h5>${listLi(p.action_plan, true)}</div>` : ""}
        ${(p.risks || []).length ? `<div class="plan-block"><h5>风险与应对</h5>${listLi(p.risks, false)}</div>` : ""}
        ${fold}
      </div>`;
  }).join("");
}

async function submitRuling(conclusion, target) {
  if (target === "history" || target === "answer") _renderTarget = target;
  const pfx = (id) => (_renderTarget === "history" ? "hist-" + id : id);
  const comment = $(pfx("ruling-comment")) ? $(pfx("ruling-comment")).value.trim() : "";
  try {
    const r = await fetch(`${BASE}/api/decisions/${currentId}/ruling`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conclusion, comment }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    renderDecision(data, _renderTarget);
    loadHistory();
  } catch (err) {
    alert("裁决提交失败：" + err.message);
  }
}

/* ---------- 历史 ---------- */
async function loadHistory() {
  try {
    const r = await fetch(`${BASE}/api/decisions`);
    const list = await r.json();
    const ul = $("history-list");
    ul.innerHTML = list.map(d => {
      const meta = [];
      if (d.status === "ruled") meta.push(`裁决：${d.ruling_conclusion}`);
      meta.push(new Date(d.created_at).toLocaleString("zh-CN"));
      return `
        <li onclick="loadDecision('${escAttr(d.id)}')">
          <div class="history-q">${esc(d.question)}</div>
          <div class="history-meta">${meta.join("  ·  ")}</div>
        </li>`;
    }).join("");
  } catch (_) { /* 忽略，首次加载时历史可能为空 */ }
}

async function loadDecision(id) {
  try {
    const r = await fetch(`${BASE}/api/decisions/${id}`);
    const d = await r.json();
    currentId = id;
    // 渲染到独立的历史详情页，与生成分析页(#page-answer)完全隔离，互不影响。
    renderDecision(d, "history");
    showPage("history-detail");
  } catch (err) {
    alert("加载失败：" + err.message);
  }
}

function escAttr(s) { return String(s).replace(/'/g, "&#39;"); }

/* ---------- 绑定 ---------- */
document.querySelectorAll(".nav-item").forEach(btn => {
  btn.addEventListener("click", () => showPage(btn.dataset.page));
});
$("submit-btn").addEventListener("click", submitDecision);
$("back-to-input").addEventListener("click", () => showPage("input"));
$("refresh-history").addEventListener("click", loadHistory);
$("back-to-history").addEventListener("click", () => showPage("history"));

/* 意见卡片：点击展开 / 收起详细回答（生成分析页 与 历史详情页 各自独立绑定） */
const bindOpinionToggle = (elId) => {
  const el = $(elId);
  if (!el) return;
  el.addEventListener("click", (e) => {
    const btn = e.target.closest(".opinion-toggle");
    if (!btn) return;
    const card = btn.closest(".opinion-card");
    const expanded = card.classList.toggle("expanded");
    btn.textContent = expanded ? "收起" : "了解详细回答";
  });
};
bindOpinionToggle("opinions");
bindOpinionToggle("hist-opinions");

/* 方案选择：点击记录用户偏好，平台由此学习其决策偏向 */
const bindPlanSelect = (elId) => {
  const el = $(elId);
  if (!el) return;
  el.addEventListener("click", async (e) => {
    const btn = e.target.closest(".plan-select-btn");
    if (!btn || btn.disabled) return;
    if (!currentId) { alert("决策尚未生成完成，请稍候再选。"); return; }
    const key = btn.dataset.planKey;
    const name = btn.dataset.planName || "";
    btn.disabled = true;
    btn.textContent = "记录中…";
    try {
      const r = await fetch(`${BASE}/api/decisions/${currentId}/preference`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plan_key: key, plan_name: name }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const data = await r.json();
      renderDecision(data, el.id.startsWith("hist-") ? "history" : "answer");
    } catch (err) {
      btn.disabled = false;
      btn.textContent = "选择此方案";
      alert("记录偏好失败：" + err.message);
    }
  });
};
bindPlanSelect("plans");
bindPlanSelect("hist-plans");

/* 讨论辩论默认折叠，点击「查看详情」展开 */
document.querySelectorAll(".block-toggle").forEach(btn => {
  btn.addEventListener("click", () => {
    const list = $(btn.dataset.target);
    const section = btn.closest(".debate-block");
    if (!list || !section) return;
    const collapsed = section.classList.toggle("collapsed");
    btn.textContent = collapsed ? "查看详情" : "收起";
  });
});

/* ---------- Hero 启动页 ---------- */
function showHero() {
  const hero = $("hero-landing");
  const shell = document.querySelector(".app-shell");
  if (hero) { hero.style.display = "flex"; hero.classList.remove("hidden"); }
  if (shell) shell.style.display = "none";
}

function enterWork(page) {
  const hero = $("hero-landing");
  const shell = document.querySelector(".app-shell");
  if (hero) { hero.style.display = "none"; hero.classList.add("hidden"); }
  if (shell) shell.style.display = "flex";
  if (page) showPage(page);
  loadHealth();
  loadHistory();
}
window.enterWork = enterWork;
window.showPage = showPage;

function initHeroLanding() {
  const hero = $("hero-landing");
  if (!hero) return;
  hero.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      enterWork();
    });
  });
}

/* ---------- 认证门禁（登录页 · 按账号分离数据） ---------- */
let authMode = "login"; // login | register
let currentUsername = "";

function setAuthMode(mode) {
  authMode = mode;
  const isLogin = mode === "login";
  const submit = $("login-submit");
  if (submit) submit.textContent = isLogin ? "登 录" : "注 册";
  const st = $("login-switch-text");
  if (st) st.textContent = isLogin ? "没有账号？" : "已有账号？";
  const sb = $("login-switch-btn");
  if (sb) sb.textContent = isLogin ? "立即注册" : "去登录";
  const pw = $("login-password");
  if (pw) pw.setAttribute("autocomplete", isLogin ? "current-password" : "new-password");
  const wt = $("login-welcome-title");
  if (wt) wt.textContent = isLogin ? "欢迎回来" : "创建账号";
  const ws = $("login-welcome-sub");
  if (ws) ws.textContent = isLogin ? "登录后，您的决策记录将按账号独立保存" : "注册后，您的决策记录将按新账号独立保存";
  hideLoginError();
}

function showLoginError(msg) {
  const el = $("login-error");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
}
function hideLoginError() {
  const el = $("login-error");
  if (!el) return;
  el.textContent = "";
  el.classList.add("hidden");
}

function showLoginPage() {
  const login = $("login-page");
  const hero = $("hero-landing");
  const shell = document.querySelector(".app-shell");
  if (login) { login.classList.remove("hidden"); login.style.display = "flex"; }
  if (hero) hero.style.display = "none";
  if (shell) shell.style.display = "none";
  hideLoginError();
}

function enterLoggedIn(username) {
  currentUsername = username || "";
  const uEl = $("current-user");
  if (uEl) uEl.textContent = currentUsername;
  const login = $("login-page");
  if (login) { login.classList.add("hidden"); login.style.display = "none"; }
  showHero();
}

async function submitAuth() {
  const username = $("login-username").value.trim();
  const password = $("login-password").value;
  if (!username) return showLoginError("请输入用户名");
  if (!password) return showLoginError("请输入密码");
  if (authMode === "register" && password.length < 6) return showLoginError("密码至少 6 位");

  const btn = $("login-submit");
  btn.disabled = true;
  const label = btn.textContent;
  hideLoginError();
  const endpoint = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
  try {
    const r = await fetch(BASE + endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || ("HTTP " + r.status));
    enterLoggedIn(data.username || username);
  } catch (err) {
    showLoginError(err.message || "操作失败，请稍后重试");
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}

async function doLogout() {
  try { await fetch(BASE + "/api/auth/logout", { method: "POST" }); } catch (_) { /* 忽略 */ }
  const up = $("login-username"); if (up) up.value = "";
  const pp = $("login-password");
  if (pp) { pp.value = ""; pp.type = "password"; }
  const pt = $("login-toggle-pw");
  if (pt) {
    pt.setAttribute("aria-pressed", "false");
    pt.setAttribute("aria-label", "显示密码");
    const ic = pt.querySelector(".ph");
    if (ic) { ic.classList.add("ph-eye"); ic.classList.remove("ph-eye-slash"); }
  }
  if ($("login-submit")) $("login-submit").textContent = "登 录";
  showLoginPage();
  setAuthMode("login");
}

async function initAuth() {
  try {
    const r = await fetch(BASE + "/api/auth/me");
    if (r.ok) {
      const data = await r.json();
      enterLoggedIn(data.username);
      return;
    }
  } catch (_) { /* 未登录或服务异常，回落到登录页 */ }
  showLoginPage();
}

function initAuthUI() {
  const form = $("login-form");
  if (form) form.addEventListener("submit", (e) => { e.preventDefault(); submitAuth(); });
  const pwToggle = $("login-toggle-pw");
  if (pwToggle) {
    pwToggle.addEventListener("click", () => {
      const pw = $("login-password");
      if (!pw) return;
      const show = pw.type === "password";
      pw.type = show ? "text" : "password";
      pwToggle.setAttribute("aria-pressed", String(show));
      pwToggle.setAttribute("aria-label", show ? "隐藏密码" : "显示密码");
      const icon = pwToggle.querySelector(".ph");
      if (icon) {
        icon.classList.toggle("ph-eye", !show);
        icon.classList.toggle("ph-eye-slash", show);
      }
    });
  }
  const sw = $("login-switch-btn");
  if (sw) sw.addEventListener("click", () => setAuthMode(authMode === "login" ? "register" : "login"));
  const lo = $("logout-btn");
  if (lo) lo.addEventListener("click", doLogout);
  setAuthMode("login");
}

/* 首屏：先鉴权，再决定进入登录页还是 Hero 启动页 */
initHeroLanding();
initAuthUI();
initAuth();
