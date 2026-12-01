/* =========================
   Hero 元素：背景视频（独立可编辑）
   桌面端：鼠标移动 scrubbing 视频进度
   移动端：自动播放
   ========================= */

(function() {
  const video = document.getElementById("hero-video");
  if (!video) return;

  let isScrubbing = false;
  let prevX = 0;
  let targetTime = 0;

  function clamp(val, min, max) {
    return Math.min(Math.max(val, min), max);
  }

  function onMouseMove(e) {
    if (window.innerWidth < 1024) return;
    if (!isScrubbing) {
      isScrubbing = true;
      prevX = e.clientX;
    }
    const currentX = e.clientX;
    const delta = currentX - prevX;
    prevX = currentX;
    if (video.duration) {
      targetTime = clamp(
        targetTime + (delta / window.innerWidth) * 0.8 * video.duration,
        0,
        video.duration
      );
      video.currentTime = targetTime;
    }
  }

  function onSeeked() {
    // 帧对齐，保持平滑追踪
  }

  function enableDesktop() {
    window.addEventListener("mousemove", onMouseMove);
    video.addEventListener("seeked", onSeeked);
    video.autoplay = false;
    video.pause();
  }

  function enableMobile() {
    window.removeEventListener("mousemove", onMouseMove);
    video.removeEventListener("seeked", onSeeked);
    video.autoplay = true;
    video.play().catch(function() {});
  }

  video.addEventListener("loadedmetadata", function() {
    if (window.innerWidth >= 1024) {
      enableDesktop();
    } else {
      enableMobile();
    }
  });

  window.addEventListener("resize", function() {
    if (window.innerWidth >= 1024) {
      enableDesktop();
    } else {
      enableMobile();
    }
  });
})();
