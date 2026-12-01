/* =========================
   Hero 模块：轻量鼠标视差（替代视频 scrubbing，零视频解码）
   驱动 .hs-grid 背景网格的 transform，保持合成层渲染，不触发布局
   ========================= */

(function () {
  var grid = document.getElementById("hero-grid");
  if (!grid) return;

  var rafId = null;
  var targetX = 0;
  var targetY = 0;
  var currentX = 0;
  var currentY = 0;

  function onMouseMove(e) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    // 鼠标相对视口的百分比，映射到 -12..12 px 视差
    var px = (e.clientX / window.innerWidth - 0.5) * 24;
    var py = (e.clientY / window.innerHeight - 0.5) * 24;
    targetX = px;
    targetY = py;
    if (!rafId) rafId = requestAnimationFrame(loop);
  }

  function loop() {
    currentX += (targetX - currentX) * 0.18;
    currentY += (targetY - currentY) * 0.18;
    grid.style.transform = "translate(" + currentX.toFixed(2) + "px," + currentY.toFixed(2) + "px)";
    if (Math.abs(targetX - currentX) > 0.05 || Math.abs(targetY - currentY) > 0.05) {
      rafId = requestAnimationFrame(loop);
    } else {
      rafId = null;
    }
  }

  window.addEventListener("mousemove", onMouseMove, { passive: true });
  window.addEventListener("beforeunload", function () {
    if (rafId) cancelAnimationFrame(rafId);
  });
})();
