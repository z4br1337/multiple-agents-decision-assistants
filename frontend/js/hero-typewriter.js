/* =========================
   Hero 模块：打字机标题（独立可编辑）
   光标只创建一次，每字仅更新文本节点，避免布局抖动
   ========================= */

(function () {
  var el = document.getElementById("typewriter-output");
  if (!el) return;

  // 显示内容，用 \n 换行
  var text = "元小芳\n基于多智能体协同的决策辅助平台";
  var speed = 55;       // 每字间隔 ms
  var startDelay = 600; // 首字延迟 ms

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    // 减少动画偏好：直接完整显示，不逐字
    el.textContent = text;
    return;
  }

  var textNode = document.createTextNode("");
  var cursor = document.createElement("span");
  cursor.className = "typewriter-cursor";
  cursor.innerHTML = "&nbsp;";
  el.appendChild(textNode);
  el.appendChild(cursor);

  var index = 0;

  function type() {
    if (index >= text.length) {
      cursor.remove();
      return;
    }
    index++;
    textNode.nodeValue = text.slice(0, index);
    setTimeout(type, speed);
  }

  setTimeout(type, startDelay);
})();
