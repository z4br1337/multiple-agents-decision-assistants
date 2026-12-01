/* =========================
   Hero 模块：工作台入口（与左侧导航一致，独立可编辑）
   3 个按钮分别进入：新建决策 / 生成分析 / 历史决策
   ========================= */

(function () {
  var container = document.getElementById("pills-container");
  if (!container) return;

  // 与左侧导航名称、数量、目标分页保持一致
  var entries = [
    { label: "新建决策", page: "input" },
    { label: "生成分析", page: "answer" },
    { label: "历史决策", page: "history" }
  ];

  entries.forEach(function (entry) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pill inactive";
    btn.textContent = entry.label;
    btn.addEventListener("click", function () {
      if (typeof window.enterWork === "function") {
        window.enterWork(entry.page);
      }
    });
    container.appendChild(btn);
  });
})();
