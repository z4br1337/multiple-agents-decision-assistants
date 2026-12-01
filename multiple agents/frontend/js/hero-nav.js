/* =========================
   Hero 模块：导航栏 + 移动端菜单（独立可编辑）
   ========================= */

(function () {
  var burger = document.getElementById("mobile-burger");
  var menu = document.getElementById("mobile-menu");
  if (!burger || !menu) return;

  burger.addEventListener("click", function () {
    var open = burger.classList.toggle("open");
    if (open) {
      menu.classList.add("open");
    } else {
      menu.classList.remove("open");
    }
  });

  // 点击菜单项后自动关闭移动端菜单
  menu.querySelectorAll("a").forEach(function (link) {
    link.addEventListener("click", function () {
      burger.classList.remove("open");
      menu.classList.remove("open");
    });
  });
})();
