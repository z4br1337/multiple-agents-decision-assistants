/* =========================
   Hero 人物 3D 浮雕（无眼部跟随）
   - 按图像明暗对网格顶点做位移，配合灯光产生真实起伏与阴影（WebGL 真三维）。
   - 纯白背景用 alphaMap 透出，人物自然立在渐变背景上。
   - 整体随鼠标做轻微 3D 倾斜 + 悬浮（克制，不干扰文字）。
   - 支持 prefers-reduced-motion 静止。
   依赖：本地 /static/vendor/three.module.js
   ========================= */

import * as THREE from "/static/vendor/three.module.js";

(function () {
  var host = document.querySelector("#hero-landing .hero-character");
  if (!host) return;
  var canvasEl = host.querySelector(".character-canvas");
  if (!canvasEl) return;

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  var IMG_URL = "/static/hero-character.jpg";

  // ---------- 基础三件套 ----------
  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
  camera.position.set(0, 0, 11);

  var renderer = new THREE.WebGLRenderer({ canvas: canvasEl, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 3));

  // 灯光：主光从左上前方，补光右侧弱暖光 + 顶部聚光，营造浮雕立体感
  scene.add(new THREE.AmbientLight(0xffffff, 0.9));
  var key = new THREE.DirectionalLight(0xffffff, 1.5);
  key.position.set(-2.5, 3.5, 5);
  scene.add(key);
  var fill = new THREE.DirectionalLight(0xdfe8ff, 0.5);
  fill.position.set(4, -1, 4);
  scene.add(fill);
  var rim = new THREE.DirectionalLight(0xffe1d8, 0.55);
  rim.position.set(3, -1.5, -3);
  scene.add(rim);
  var spot = new THREE.PointLight(0xffffff, 0.6, 40);
  spot.position.set(0, 2.5, 6);
  scene.add(spot);

  var root = new THREE.Group();
  scene.add(root);

  var planeMesh = null;
  var curTiltX = 0, curTiltY = 0, normX = 0, normY = 0;

  var texLoader = new THREE.TextureLoader();
  texLoader.load(IMG_URL, onImageLoaded, undefined, function (err) {
    console.warn("[hero-3d] 纹理加载失败：", err);
  });

  // ---------- 图像处理：明暗 -> 高度 + alpha ----------
  function onImageLoaded(tex) {
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.generateMipmaps = true;
    var img = tex.image;
    var iw = img.width, ih = img.height;

    var cv = document.createElement("canvas");
    cv.width = iw; cv.height = ih;
    var ctx = cv.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(img, 0, 0);
    var src = ctx.getImageData(0, 0, iw, ih).data;

    var len = iw * ih;
    var lum = new Float32Array(len);

    var acv = document.createElement("canvas");
    acv.width = iw; acv.height = ih;
    var actx = acv.getContext("2d");
    var aid = actx.createImageData(iw, ih);

    for (var i = 0, p = 0; i < len; i++, p += 4) {
      var r = src[p], g = src[p + 1], b = src[p + 2];
      var l = (r + g + b) / 3 / 255;
      lum[i] = l;
      // 白底 -> 透明；用更宽的软过渡带，避免硬边锯齿
      var a;
      if (l > 0.97) a = 0;
      else if (l > 0.80) a = (0.97 - l) / 0.17; // 0.80~0.97 平滑过渡
      else a = 1;
      aid.data[p] = 255; aid.data[p + 1] = 255; aid.data[p + 2] = 255;
      aid.data[p + 3] = Math.round(a * 255);
    }
    actx.putImageData(aid, 0, 0);
    var alphaTex = new THREE.CanvasTexture(acv);
    alphaTex.anisotropy = renderer.capabilities.getMaxAnisotropy();
    alphaTex.minFilter = THREE.LinearMipmapLinearFilter;
    alphaTex.magFilter = THREE.LinearFilter;
    alphaTex.generateMipmaps = true;

    // ---------- 浮雕平面几何 ----------
    // 提高细分密度，使浮雕边缘与明暗过渡更平滑（减少锯齿）
    var planeH = 4.9;
    var planeW = planeH * (iw / ih);
    var segX = Math.max(160, Math.round(iw / 4));
    var segY = Math.max(160, Math.round(ih / 4));
    var geo = new THREE.PlaneGeometry(planeW, planeH, segX, segY);
    var pos = geo.attributes.position;
    var uv = geo.attributes.uv;
    var depth = 0.85; // 加深浮雕厚度，增强立体感

    for (var vi = 0; vi < pos.count; vi++) {
      var u = uv.getX(vi), v = uv.getY(vi);
      var px = Math.min(iw - 1, Math.max(0, Math.floor(u * iw)));
      var py = Math.min(ih - 1, Math.max(0, Math.floor((1 - v) * ih)));
      var lumv = lum[py * iw + px];
      // 非白区域按暗度抬高，白底保持贴合；对位移做平滑衰减避免台阶
      var t = 1 - lumv;
      var z = Math.pow(t, 0.85) * depth * (lumv > 0.93 ? 0 : 1);
      pos.setZ(vi, z);
    }
    geo.computeVertexNormals();

    var mat = new THREE.MeshStandardMaterial({
      map: tex,
      alphaMap: alphaTex,
      transparent: true,
      alphaTest: 0.02,
      roughness: 0.72,
      metalness: 0.04,
      flatShading: false
    });
    planeMesh = new THREE.Mesh(geo, mat);
    root.add(planeMesh);

    layout();
    animate();
  }

  // ---------- 尺寸/自适应 ----------
  function layout() {
    var rect = host.getBoundingClientRect();
    var w = Math.max(1, Math.round(rect.width || host.clientWidth || 380));
    var h = Math.max(1, Math.round(rect.height || host.clientHeight || 640));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", layout, { passive: true });
  if (window.ResizeObserver) {
    try { new ResizeObserver(layout).observe(host); } catch (e) {}
  }

  // ---------- 鼠标（仅用于轻微倾斜） ----------
  window.addEventListener("mousemove", function (e) {
    normX = (e.clientX / window.innerWidth) * 2 - 1;   // -1..1
    normY = -((e.clientY / window.innerHeight) * 2 - 1); // -1..1（上为正）
  }, { passive: true });

  // ---------- 渲染循环：裸眼 3D 视差（相机随鼠标移动） ----------
  function animate() {
    requestAnimationFrame(animate);

    if (!reduce.matches) {
      curTiltX += (normX - curTiltX) * 0.08;
      curTiltY += (normY - curTiltY) * 0.08;

      // 相机左右上下移动并始终看向模型中心：
      // 有真实起伏的浮雕网格会产生近大远小的位移差 -> 裸眼 3D 纵深
      camera.position.x = curTiltX * 1.6;
      camera.position.y = curTiltY * 1.0 + Math.sin(Date.now() * 0.0011) * 0.12;
      camera.position.z = 11;
      camera.lookAt(0, 0, 0);

      // 叠加一点点自身旋转，强化立体
      root.rotation.y = curTiltX * 0.12;
      root.rotation.x = -curTiltY * 0.08;
    } else {
      camera.position.set(0, 0, 11);
      camera.lookAt(0, 0, 0);
      root.rotation.set(0, 0, 0);
    }

    renderer.render(scene, camera);
  }
})();
