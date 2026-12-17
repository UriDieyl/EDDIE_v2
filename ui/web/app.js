/* EDDIE AI — Desktop Dashboard Controller v7.0.0
 * Manages: Reactive UI State, Smooth Collapsible Sidebar, Animated 3D Holographic Orb Canvas,
 * Live Waveform Equalizer, Python PyWebView Bridge, and All 6 Application Pages.
 */

const state = {
  version: "26.12.17.23.01",
  lang: "vi",
  activePage: "dashboard",
  sidebarCollapsed: false,
  mode: "idle", // idle | listening | processing | speaking
  micCalibrated: true,
  dryRun: false,
  wakeEnabled: true,
  config: {},
  voices: [],
  history: [],
  chatMessages: [],
  openWindows: [],
  installedApps: [],
};

const PAGE_TITLES = {
  vi: {
    dashboard: "Trang chủ",
    assistant: "Trợ lý giọng nói",
    tasks: "Tác vụ",
    history: "Lịch sử",
    apps: "Ứng dụng",
    settings: "Cài đặt",
  },
  en: {
    dashboard: "Dashboard",
    assistant: "Assistant",
    tasks: "Task Center",
    history: "History",
    apps: "Applications",
    settings: "Settings",
  },
};

function api() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

/* ============================================================
 * 1. ANIMATED 3D HOLOGRAPHIC AI ORB + LIGHT TRAILS + PEDESTAL
 * ============================================================ */
class HolographicOrbRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.t = 0;
    this.isVisible = true;
    this._lastFrameTs = 0;
    this._rafId = null;
    this.particles = [];
    this.globeDots = [];
    this._initGeometry();
    this.resize();
    window.addEventListener("resize", () => this.resize());
    const stageEl = document.getElementById("dash-main-stage");
    if (stageEl && typeof ResizeObserver !== "undefined") {
      this._ro = new ResizeObserver(() => this.resize());
      this._ro.observe(stageEl);
    }
    document.addEventListener("visibilitychange", () => this.setVisible(!document.hidden));
    this._rafId = requestAnimationFrame((ts) => this._loop(ts));
  }

  _initGeometry() {
    // 260 Fibonacci sphere points with bright continent-like clusters for a crisp holographic globe
    const N = 260;
    const phi = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = phi * i;
      const x = Math.cos(theta) * r;
      const z = Math.sin(theta) * r;
      // Pseudo-continent density modulation so clusters glow brighter like a digital Earth
      const cluster =
        Math.sin(theta * 2.1 + y * 2.4) * Math.cos(theta * 1.4 - y * 3.1) +
        0.4 * Math.sin(theta * 4.5 + y * 1.9);
      const isBright = cluster > 0.22;
      this.globeDots.push({
        x,
        y,
        z,
        bright: isBright,
        hue: isBright ? (i % 4 === 0 ? "#ffffff" : "#67e8f9") : (i % 3 === 0 ? "#c084fc" : "#38bdf8"),
      });
    }
    // Floating luminous stardust particles
    for (let i = 0; i < 48; i++) {
      this.particles.push({
        x: Math.random(),
        y: Math.random(),
        size: 1.0 + Math.random() * 2.2,
        speed: 0.00025 + Math.random() * 0.00055,
        phase: Math.random() * Math.PI * 2,
        color: i % 3 === 0 ? "#d946ef" : i % 2 === 0 ? "#67e8f9" : "#60a5fa",
      });
    }
  }

  resize() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    const dpr = 1;
    this.w = Math.max(320, parent.clientWidth);
    this.h = Math.max(320, parent.clientHeight);
    this.canvas.width = Math.floor(this.w * dpr);
    this.canvas.height = Math.floor(this.h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  setVisible(visible) {
    this.isVisible = Boolean(visible);
    if (this.isVisible && !this._rafId) {
      this._lastFrameTs = 0;
      this._rafId = requestAnimationFrame((ts) => this._loop(ts));
    } else if (!this.isVisible && this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  _drawEnergyRibbons(ctx, cx, cy, w, h, t) {
    // Sweeping luminous cyan, electric blue, and vivid violet-magenta energy ribbons (matching Reference Image 2)
    const ribbons = [
      { color: "rgba(0, 229, 255, 0.55)", glow: "#00e5ff", width: 2.6, amp: 44, yOff: 46, phase: 0.0 },
      { color: "rgba(56, 189, 248, 0.72)", glow: "#38bdf8", width: 1.7, amp: 52, yOff: 36, phase: 0.55 },
      { color: "rgba(37, 99, 235, 0.60)", glow: "#3b82f6", width: 3.2, amp: 60, yOff: 28, phase: 1.1 },
      { color: "rgba(168, 85, 247, 0.72)", glow: "#a855f7", width: 2.8, amp: 64, yOff: 14, phase: 1.75 },
      { color: "rgba(217, 70, 239, 0.45)", glow: "#d946ef", width: 1.6, amp: 48, yOff: 56, phase: 2.4 },
      { color: "rgba(224, 242, 254, 0.75)", glow: "#67e8f9", width: 1.0, amp: 44, yOff: 44, phase: 0.05 },
    ];
    ctx.save();
    for (const r of ribbons) {
      ctx.beginPath();
      ctx.strokeStyle = r.color;
      ctx.lineWidth = r.width;
      ctx.shadowBlur = 18;
      ctx.shadowColor = r.glow;
      for (let x = 0; x <= w; x += 16) {
        const nx = x / w;
        const slope = (0.48 - nx) * 165;
        const y = cy + r.yOff + slope + Math.sin(nx * 5.0 + t * 0.85 + r.phase) * r.amp;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    ctx.restore();
  }

  _drawPedestal(ctx, cx, py, baseR, t, activeBoost) {
    ctx.save();
    // Intense luminous cyan-violet floor reflection directly beneath the orb
    const floorGlow = ctx.createRadialGradient(cx, py, 4, cx, py, baseR * 2.25);
    floorGlow.addColorStop(0, `rgba(103, 232, 249, ${0.58 + activeBoost * 0.16})`);
    floorGlow.addColorStop(0.28, `rgba(14, 165, 233, ${0.34 + activeBoost * 0.1})`);
    floorGlow.addColorStop(0.62, `rgba(147, 51, 234, ${0.22 + activeBoost * 0.08})`);
    floorGlow.addColorStop(1, "rgba(2, 6, 20, 0)");
    ctx.fillStyle = floorGlow;
    ctx.beginPath();
    ctx.ellipse(cx, py, baseR * 2.25, baseR * 0.56, 0, 0, Math.PI * 2);
    ctx.fill();

    // Subtle radial tech rays on the holographic platform
    ctx.strokeStyle = "rgba(56, 189, 248, 0.18)";
    ctx.lineWidth = 1;
    for (let k = 0; k < 12; k++) {
      const a = (Math.PI * 2 * k) / 12 + t * 0.08;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * baseR * 0.65, py + Math.sin(a) * baseR * 0.14);
      ctx.lineTo(cx + Math.cos(a) * baseR * 2.08, py + Math.sin(a) * baseR * 0.45);
      ctx.stroke();
    }

    const rings = [
      { rx: baseR * 2.02, ry: baseR * 0.43, c1: "#00e5ff", c2: "#d946ef", lw: 1.5, dash: [18, 10] },
      { rx: baseR * 1.66, ry: baseR * 0.35, c1: "#38bdf8", c2: "#a855f7", lw: 2.2, dash: [] },
      { rx: baseR * 1.32, ry: baseR * 0.27, c1: "#a5f3fc", c2: "#c084fc", lw: 2.3, dash: [28, 7] },
      { rx: baseR * 0.96, ry: baseR * 0.20, c1: "#67e8f9", c2: "#3b82f6", lw: 2.0, dash: [] },
      { rx: baseR * 0.58, ry: baseR * 0.12, c1: "#ffffff", c2: "#22d3ee", lw: 1.6, dash: [] },
    ];

    rings.forEach((r, idx) => {
      const grad = ctx.createLinearGradient(cx - r.rx, py, cx + r.rx, py);
      grad.addColorStop(0, r.c1);
      grad.addColorStop(0.45, "#3b82f6");
      grad.addColorStop(1, r.c2);
      ctx.beginPath();
      ctx.setLineDash(r.dash);
      ctx.lineDashOffset = (idx % 2 === 0 ? 1 : -1) * t * 22;
      ctx.strokeStyle = grad;
      ctx.lineWidth = r.lw;
      ctx.shadowBlur = 16;
      ctx.shadowColor = idx % 2 === 0 ? "#00e5ff" : "#a855f7";
      ctx.ellipse(cx, py, r.rx, r.ry, 0, 0, Math.PI * 2);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.restore();
  }

  _drawCrystallineHexE(ctx, cx, cy, scaleR) {
    // Exact 3D Faceted Isometric Crystalline Hexagonal 'E' emblem matching Reference Image 2
    const P = (nx, ny) => [cx + nx * scaleR, cy + ny * scaleR];
    const drawPoly = (pts, fillStyle, strokeStyle, lw = 1.4) => {
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.closePath();
      if (fillStyle) {
        ctx.fillStyle = fillStyle;
        ctx.fill();
      }
      if (strokeStyle) {
        ctx.strokeStyle = strokeStyle;
        ctx.lineWidth = lw;
        ctx.stroke();
      }
    };

    const fTopLeft = [P(0.0, -0.88), P(-0.76, -0.44), P(-0.47, -0.27), P(0.0, -0.55)];
    const fTopRight = [P(0.0, -0.88), P(0.76, -0.44), P(0.56, -0.21), P(0.0, -0.55)];
    const fLeftSpine = [P(-0.76, -0.44), P(-0.76, 0.44), P(-0.47, 0.27), P(-0.47, -0.27)];
    const fBotLeft = [P(-0.76, 0.44), P(0.0, 0.88), P(0.0, 0.55), P(-0.47, 0.27)];
    const fBotRight = [P(0.0, 0.88), P(0.76, 0.44), P(0.76, 0.14), P(0.0, 0.55)];
    const fMidTop = [P(-0.47, 0.02), P(0.52, -0.31), P(0.76, -0.14), P(-0.24, 0.19)];
    const fMidBot = [P(-0.47, 0.02), P(-0.24, 0.19), P(0.76, -0.14), P(0.62, 0.05), P(-0.47, 0.27)];

    ctx.save();
    // Bright neon crystal glow
    ctx.shadowBlur = 26;
    ctx.shadowColor = "#00e5ff";

    // Inner dark glass hexagon silhouette for 3D depth contrast
    const innerHex = [P(0, -0.56), P(0.49, -0.28), P(0.49, 0.28), P(0, 0.56), P(-0.49, 0.28), P(-0.49, -0.28)];
    drawPoly(innerHex, "rgba(6, 18, 52, 0.62)", null);

    // Paint faceted faces with vivid gradients
    const gSpine = ctx.createLinearGradient(...P(-0.76, -0.44), ...P(-0.47, 0.44));
    gSpine.addColorStop(0, "#38bdf8");
    gSpine.addColorStop(0.55, "#4f46e5");
    gSpine.addColorStop(1, "#a855f7");
    drawPoly(fLeftSpine, gSpine, "rgba(186, 230, 253, 0.85)", 1.3);

    const gBotL = ctx.createLinearGradient(...P(-0.76, 0.44), ...P(0, 0.88));
    gBotL.addColorStop(0, "#c084fc");
    gBotL.addColorStop(1, "#7c3aed");
    ctx.shadowColor = "#c084fc";
    drawPoly(fBotLeft, gBotL, "rgba(233, 213, 255, 0.9)", 1.4);

    const gBotR = ctx.createLinearGradient(...P(0, 0.88), ...P(0.76, 0.14));
    gBotR.addColorStop(0, "#3b82f6");
    gBotR.addColorStop(1, "#22d3ee");
    ctx.shadowColor = "#38bdf8";
    drawPoly(fBotRight, gBotR, "rgba(165, 243, 252, 0.9)", 1.4);

    const gTopR = ctx.createLinearGradient(...P(0, -0.88), ...P(0.76, -0.44));
    gTopR.addColorStop(0, "#67e8f9");
    gTopR.addColorStop(1, "#0284c7");
    drawPoly(fTopRight, gTopR, "rgba(207, 250, 254, 0.9)", 1.4);

    const gTopL = ctx.createLinearGradient(...P(0, -0.88), ...P(-0.76, -0.44));
    gTopL.addColorStop(0, "#e0f2fe");
    gTopL.addColorStop(0.5, "#22d3ee");
    gTopL.addColorStop(1, "#38bdf8");
    drawPoly(fTopLeft, gTopL, "#ffffff", 1.5);

    drawPoly(fMidBot, "rgba(56, 189, 248, 0.88)", "rgba(165, 243, 252, 0.8)", 1.2);

    const gMidTop = ctx.createLinearGradient(...P(-0.47, 0.02), ...P(0.76, -0.14));
    gMidTop.addColorStop(0, "#cffafe");
    gMidTop.addColorStop(0.5, "#ffffff");
    gMidTop.addColorStop(1, "#67e8f9");
    ctx.shadowColor = "#67e8f9";
    drawPoly(fMidTop, gMidTop, "#ffffff", 1.6);

    ctx.restore();
  }

  _drawOrb(ctx, cx, cy, R, t, mode) {
    const speed = mode === "processing" ? 2.4 : mode === "listening" ? 1.7 : 0.78;
    const pulse = 1 + Math.sin(t * (mode === "listening" ? 5 : 2.2)) * (mode === "listening" ? 0.042 : 0.016);
    const radius = R * pulse;

    ctx.save();
    // Vivid outer atmosphere halo (bright cyan-blue + neon magenta-purple)
    const halo = ctx.createRadialGradient(cx, cy, radius * 0.22, cx, cy, radius * 1.95);
    if (mode === "listening") {
      halo.addColorStop(0, "rgba(52, 211, 153, 0.48)");
      halo.addColorStop(0.42, "rgba(0, 229, 255, 0.30)");
      halo.addColorStop(1, "rgba(2, 6, 20, 0)");
    } else {
      halo.addColorStop(0, "rgba(0, 229, 255, 0.48)");
      halo.addColorStop(0.38, "rgba(37, 99, 235, 0.32)");
      halo.addColorStop(0.66, "rgba(168, 85, 247, 0.22)");
      halo.addColorStop(1, "rgba(2, 6, 20, 0)");
    }
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 1.95, 0, Math.PI * 2);
    ctx.fill();

    // Luminous inner 3D glass sphere body (rich bright cyan top-right + neon violet lower-left)
    const bodyGrad = ctx.createRadialGradient(cx - radius * 0.26, cy - radius * 0.32, radius * 0.08, cx, cy, radius);
    bodyGrad.addColorStop(0, "rgba(207, 250, 254, 0.56)");
    bodyGrad.addColorStop(0.35, "rgba(14, 165, 233, 0.38)");
    bodyGrad.addColorStop(0.74, "rgba(124, 58, 237, 0.42)");
    bodyGrad.addColorStop(1, "rgba(0, 229, 255, 0.72)");
    ctx.fillStyle = bodyGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    // Subtle internal glowing latitude/longitude wireframe arcs clipped inside sphere
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.98, 0, Math.PI * 2);
    ctx.clip();
    ctx.strokeStyle = "rgba(103, 232, 249, 0.24)";
    ctx.lineWidth = 1.0;
    for (let m = -2; m <= 2; m++) {
      ctx.beginPath();
      ctx.ellipse(cx, cy + m * radius * 0.32, radius * Math.cos(m * 0.34), radius * 0.16, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    for (let l = 0; l < 4; l++) {
      const ang = (Math.PI / 4) * l + t * 0.22;
      ctx.beginPath();
      ctx.ellipse(cx, cy, Math.abs(Math.cos(ang)) * radius, radius, 0, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Rotating 3D holographic digital globe dots
    const rotY = t * 0.42 * speed;
    const rotX = 0.26;
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);

    for (const p of this.globeDots) {
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      if (z2 < -0.3) continue;
      const alpha = Math.min(1, Math.max(0.18, (z2 + 0.55) * (p.bright ? 0.85 : 0.48)));
      const px = cx + x1 * radius * 0.93;
      const py = cy + y2 * radius * 0.93;
      ctx.fillStyle = p.hue;
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(px, py, p.bright ? 2.1 : 1.25, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    ctx.restore();

    // 3 Vivid Glowing Tilted Orbital Rings + Bright Orbiting Energy Nodes
    const orbits = [
      { tilt: -0.44, rx: radius * 1.34, ry: radius * 0.46, color: "#00e5ff", phase: 0 },
      { tilt: 0.48, rx: radius * 1.30, ry: radius * 0.44, color: "#d946ef", phase: 2.1 },
      { tilt: 0.06, rx: radius * 1.18, ry: radius * 0.52, color: "#60a5fa", phase: 4.0 },
    ];
    orbits.forEach((o, i) => {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(o.tilt + Math.sin(t * 0.35 + i) * 0.04);
      ctx.beginPath();
      ctx.strokeStyle = o.color;
      ctx.globalAlpha = 0.86;
      ctx.lineWidth = 1.85;
      ctx.shadowBlur = 16;
      ctx.shadowColor = o.color;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, Math.PI * 2);
      ctx.stroke();

      const ang = t * (1.1 + i * 0.3) * speed + o.phase;
      const nx = Math.cos(ang) * o.rx;
      const ny = Math.sin(ang) * o.ry;
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#ffffff";
      ctx.shadowBlur = 18;
      ctx.beginPath();
      ctx.arc(nx, ny, 4.0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    });

    // Radiant double neon rim around the sphere
    const rimGrad = ctx.createLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius);
    rimGrad.addColorStop(0, "#a5f3fc");
    rimGrad.addColorStop(0.38, "#00e5ff");
    rimGrad.addColorStop(0.72, "#3b82f6");
    rimGrad.addColorStop(1, "#e879f9");
    ctx.strokeStyle = rimGrad;
    ctx.lineWidth = 2.8;
    ctx.shadowBlur = 26;
    ctx.shadowColor = "#00e5ff";
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.stroke();

    // Central 3D Faceted Crystalline Hexagonal 'E' Emblem
    this._drawCrystallineHexE(ctx, cx, cy, radius * 0.52);

    ctx.restore();
  }

  _drawParticles(ctx, w, h, t) {
    ctx.save();
    for (const p of this.particles) {
      p.y -= p.speed;
      if (p.y < 0) p.y = 1;
      const x = p.x * w + Math.sin(t + p.phase) * 8;
      const y = p.y * h;
      ctx.fillStyle = p.color;
      ctx.globalAlpha = 0.35 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2 + p.phase));
      ctx.beginPath();
      ctx.arc(x, y, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  _loop(ts = 0) {
    if (!this.isVisible || document.hidden) {
      this._rafId = null;
      return;
    }
    this._rafId = requestAnimationFrame((nextTs) => this._loop(nextTs));
    if (ts && this._lastFrameTs && (ts - this._lastFrameTs) < 34) {
      return;
    }
    this._lastFrameTs = ts;
    this.t += 0.032;

    if (state.activePage === "dashboard" && this.w > 0 && this.h > 0) {
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.w, this.h);

      // Căn chính giữa không gian mở giữa thanh bên trái và cột bảng bên phải (KHÔNG BAO GIỜ bị bảng che khuất!)
      const stageEl = document.getElementById("dash-main-stage");
      const stageW = stageEl && stageEl.clientWidth > 200 ? stageEl.clientWidth : this.w;
      const stageLeft = stageEl ? stageEl.offsetLeft : 0;
      const cx = stageLeft + stageW * 0.5;
      const orbR = Math.max(58, Math.min(stageW * 0.24, this.h * 0.185));
      const cy = this.h * 0.455;
      const pedestalY = cy + orbR * 1.40;
      const boost = state.mode === "listening" || state.mode === "processing" ? 1 : 0;

      this._drawEnergyRibbons(ctx, cx, cy, this.w, this.h, this.t);
      this._drawParticles(ctx, this.w, this.h, this.t);
      this._drawPedestal(ctx, cx, pedestalY, orbR, this.t, boost);
      this._drawOrb(ctx, cx, cy, orbR, this.t, state.mode);
    }
  }
}

/* ============================================================
 * 2. WAVEFORM BARS BUILDER
 * ============================================================ */
function buildWaveformBars() {
  const heights = [6, 10, 15, 22, 32, 24, 38, 28, 18, 26, 16, 11, 7];
  const left = document.getElementById("wave-left");
  const right = document.getElementById("wave-right");
  left.innerHTML = "";
  right.innerHTML = "";
  heights.forEach((h, i) => {
    const b1 = document.createElement("div");
    b1.className = "wave-bar";
    b1.style.height = `${h}px`;
    b1.style.animationDelay = `${(i * 0.06).toFixed(2)}s`;
    left.appendChild(b1);

    const b2 = document.createElement("div");
    b2.className = "wave-bar";
    b2.style.height = `${heights[heights.length - 1 - i]}px`;
    b2.style.animationDelay = `${(i * 0.07).toFixed(2)}s`;
    right.appendChild(b2);
  });
}

/* ============================================================
 * 3. NAVIGATION & COLLAPSIBLE SIDEBAR STATE
 * ============================================================ */
function setSidebarCollapsed(collapsed, persist = true) {
  state.sidebarCollapsed = Boolean(collapsed);
  const sidebar = document.getElementById("sidebar");
  sidebar.classList.toggle("collapsed", state.sidebarCollapsed);
  if (persist && api()) {
    api().set_sidebar_collapsed(state.sidebarCollapsed);
  }
  setTimeout(() => orbRenderer && orbRenderer.resize(), 300);
}

function navigateTo(pageId) {
  state.activePage = pageId;
  document.querySelectorAll(".page").forEach((el) => {
    el.classList.toggle("active", el.id === `page-${pageId}`);
  });
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === pageId);
  });
  const titles = PAGE_TITLES[state.lang] || PAGE_TITLES.vi;
  document.getElementById("breadcrumb-current").textContent = titles[pageId] || pageId;

  if (pageId === "dashboard" && orbRenderer) {
    setTimeout(() => orbRenderer.resize(), 50);
  } else if (pageId === "history") {
    refreshHistoryView();
  } else if (pageId === "apps") {
    refreshAppsView();
  } else if (pageId === "tasks") {
    refreshTasksView();
  } else if (pageId === "settings") {
    populateSettingsForm();
  }
}

/* ============================================================
 * 4. LIVE BRIDGE EVENTS FROM PYTHON BACKEND
 * ============================================================ */
window.eddieOnStatus = function (payload) {
  state.mode = payload.mode || "idle";
  const deck = document.getElementById("mic-deck");
  const micBtn = document.getElementById("btn-orb-mic");
  const cancelBtn = document.getElementById("btn-orb-cancel");
  const voiceTxt = document.getElementById("voice-status-text");
  const sysDot = document.getElementById("sys-dot");
  const sysState = document.getElementById("sys-state-text");

  const isListening = state.mode === "listening";
  const isBusy = state.mode === "processing";

  deck.classList.toggle("listening", isListening || state.mode === "speaking");
  micBtn.classList.toggle("listening", isListening);
  cancelBtn.classList.toggle("visible", isListening);
  sysDot.classList.toggle("busy", isListening || isBusy);

  if (payload.voice_text) {
    voiceTxt.textContent = payload.voice_text;
  }
  if (payload.sys_text) {
    sysState.textContent = payload.sys_text;
  }
};

function applyThermalBadge(el, tempVal) {
  if (!el) return;
  if (tempVal === null || tempVal === undefined || Number.isNaN(Number(tempVal))) {
    el.textContent = "--°C";
    el.className = "hw-temp-badge na";
    return;
  }
  const t = Math.round(Number(tempVal));
  el.textContent = `${t}°C`;
  if (t >= 80) el.className = "hw-temp-badge hot";
  else if (t >= 65) el.className = "hw-temp-badge warm";
  else el.className = "hw-temp-badge";
}

function applyUsageBar(barEl, pctVal) {
  if (!barEl) return;
  const v = pctVal === null || pctVal === undefined ? 0 : Math.max(0, Math.min(100, Number(pctVal)));
  barEl.style.width = `${v}%`;
  if (v >= 90) barEl.className = "hw-bar-fill hot";
  else if (v >= 75) barEl.className = "hw-bar-fill warm";
  else barEl.className = "hw-bar-fill";
}

window.eddieOnMetrics = function (metrics) {
  if (!metrics) return;
  const cpu = metrics.cpu ?? "--";
  const ram = metrics.ram ?? "--";
  const gpu = metrics.gpu;

  // 1. Topbar compact status pill
  document.getElementById("sys-cpu-text").textContent =
    metrics.cpu_temp != null ? `CPU: ${cpu}% (${metrics.cpu_temp}°C)` : `CPU: ${cpu}%`;
  document.getElementById("sys-ram-text").textContent = `RAM: ${ram}%`;
  const topGpu = document.getElementById("sys-gpu-text");
  if (topGpu) {
    if (gpu != null) {
      topGpu.textContent = metrics.gpu_temp != null ? `GPU: ${gpu}% (${metrics.gpu_temp}°C)` : `GPU: ${gpu}%`;
    } else if (metrics.gpu_temp != null) {
      topGpu.textContent = `GPU: ${metrics.gpu_temp}°C`;
    } else {
      topGpu.textContent = "GPU: --";
    }
  }
  if (metrics.mic_text) {
    document.getElementById("sys-mic-text").textContent = metrics.mic_text;
  }

  // 2. Dashboard System Overview Panel (CPU, RAM, GPU usage + temperature)
  const cpuPctEl = document.getElementById("hw-cpu-pct");
  if (cpuPctEl) {
    cpuPctEl.textContent = `${cpu}%`;
    applyThermalBadge(document.getElementById("hw-cpu-temp"), metrics.cpu_temp);
    applyUsageBar(document.getElementById("hw-cpu-bar"), metrics.cpu);
  }

  const ramPctEl = document.getElementById("hw-ram-pct");
  if (ramPctEl) {
    ramPctEl.textContent = `${ram}%`;
    applyThermalBadge(document.getElementById("hw-ram-temp"), metrics.ram_temp);
    applyUsageBar(document.getElementById("hw-ram-bar"), metrics.ram);
    const ramSub = document.getElementById("hw-ram-sub");
    if (ramSub && metrics.ram_total_gb) {
      ramSub.textContent = `${metrics.ram_used_gb} / ${metrics.ram_total_gb} GB`;
    }
  }

  const gpuPctEl = document.getElementById("hw-gpu-pct");
  if (gpuPctEl) {
    gpuPctEl.textContent = gpu != null ? `${gpu}%` : "--%";
    applyThermalBadge(document.getElementById("hw-gpu-temp"), metrics.gpu_temp);
    applyUsageBar(document.getElementById("hw-gpu-bar"), gpu);
    const gpuSub = document.getElementById("hw-gpu-sub");
    if (gpuSub) {
      if (metrics.vram_used_gb != null && metrics.vram_total_gb != null) {
        gpuSub.textContent = `${metrics.gpu_name || "GPU"} • ${metrics.vram_used_gb}/${metrics.vram_total_gb}G`;
      } else {
        gpuSub.textContent = metrics.gpu_name || "Đồ họa";
      }
    }
  }
};

window.eddieOnMessage = function (msg) {
  state.chatMessages.push(msg);
  appendChatBubble(msg);

  if (msg.sender === "user") {
    showAnswerPanelLoading(msg.text);
  } else if (msg.sender === "bot" || msg.sender === "system") {
    showDashboardReply(msg.text, msg.intent || "action", msg.query || "", msg.sources || []);
  }
  if (msg.history_recent) {
    renderRecentPreview(msg.history_recent);
  }
};

window.eddieOnVisibility = function (visible) {
  if (orbRenderer) orbRenderer.setVisible(Boolean(visible));
};

window.eddieOnUpdateBadge = function (hasUpdate) {
  const dot = document.getElementById("update-badge-dot");
  if (dot) dot.classList.toggle("visible", Boolean(hasUpdate));
};

let lastAnswerRawText = "";

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderSafeMarkdown(mdText) {
  const lines = String(mdText || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const formatInline = (raw) => {
    let s = escapeHtml(raw);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    return s;
  };

  const closeLists = () => {
    if (inUl) { out.push("</ul>"); inUl = false; }
    if (inOl) { out.push("</ol>"); inOl = false; }
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      closeLists();
      continue;
    }
    const hMatch = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (hMatch) {
      closeLists();
      out.push(`<h4>${formatInline(hMatch[1])}</h4>`);
      continue;
    }
    const ulMatch = trimmed.match(/^(?:[-*•])\s+(.+)$/);
    if (ulMatch) {
      if (inOl) { out.push("</ol>"); inOl = false; }
      if (!inUl) { out.push("<ul>"); inUl = true; }
      out.push(`<li>${formatInline(ulMatch[1])}</li>`);
      continue;
    }
    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inUl) { out.push("</ul>"); inUl = false; }
      if (!inOl) { out.push("<ol>"); inOl = true; }
      out.push(`<li>${formatInline(olMatch[1])}</li>`);
      continue;
    }
    closeLists();
    out.push(`<p>${formatInline(trimmed)}</p>`);
  }
  closeLists();
  return out.join("");
}

function showAnswerPanelLoading(queryText) {
  const pill = document.getElementById("answer-intent-pill");
  const qTag = document.getElementById("answer-query-tag");
  const body = document.getElementById("answer-panel-body");
  const srcBox = document.getElementById("answer-sources");
  if (!body) return;
  if (pill) {
    pill.textContent = "Đang tìm...";
    pill.className = "intent-pill info";
  }
  if (qTag && queryText) {
    qTag.textContent = queryText;
    qTag.classList.add("visible");
  }
  if (srcBox) {
    srcBox.innerHTML = "";
    srcBox.classList.remove("visible");
  }
  body.innerHTML = '<div class="answer-loading"><span class="answer-spinner"></span><span>EDDIE đang xử lý & tổng hợp câu trả lời...</span></div>';
}

function showDashboardReply(text, intent = "action", queryText = "", sources = []) {
  const body = document.getElementById("answer-panel-body");
  const pill = document.getElementById("answer-intent-pill");
  const qTag = document.getElementById("answer-query-tag");
  const srcBox = document.getElementById("answer-sources");
  if (!body) return;

  const clean = (text || "").trim();
  if (!clean) return;
  lastAnswerRawText = clean;

  if (pill) {
    if (intent === "info_query") {
      pill.textContent = "Tìm kiếm thông tin";
      pill.className = "intent-pill info";
    } else if (intent === "screen_assist") {
      pill.textContent = "Tư vấn màn hình";
      pill.className = "intent-pill assist";
    } else {
      pill.textContent = "Thực thi lệnh";
      pill.className = "intent-pill action";
    }
  }

  if (qTag && queryText) {
    qTag.textContent = queryText;
    qTag.classList.add("visible");
  }

  body.innerHTML = renderSafeMarkdown(clean);
  body.scrollTop = 0;

  if (srcBox) {
    srcBox.innerHTML = "";
    const list = Array.isArray(sources) ? sources : [];
    if (list.length > 0) {
      list.forEach((s) => {
        const btn = document.createElement("button");
        btn.className = "source-link-chip";
        btn.textContent = `↗ ${s.title || "Nguồn tham khảo"}`;
        btn.title = s.url || "";
        btn.addEventListener("click", () => api() && api().open_external_url(s.url));
        srcBox.appendChild(btn);
      });
      srcBox.classList.add("visible");
    } else {
      srcBox.classList.remove("visible");
    }
  }
}

function resetAnswerPanel() {
  lastAnswerRawText = "";
  const pill = document.getElementById("answer-intent-pill");
  const qTag = document.getElementById("answer-query-tag");
  const body = document.getElementById("answer-panel-body");
  const srcBox = document.getElementById("answer-sources");
  if (pill) {
    pill.textContent = "Sẵn sàng";
    pill.className = "intent-pill";
  }
  if (qTag) {
    qTag.textContent = "";
    qTag.classList.remove("visible");
  }
  if (srcBox) {
    srcBox.innerHTML = "";
    srcBox.classList.remove("visible");
  }
  if (body) {
    body.innerHTML = `
      <div class="answer-empty-state">
        <div>Hỏi bất kỳ thông tin nào hoặc ra lệnh điều khiển — EDDIE sẽ tự phân loại và trả lời trực tiếp tại đây.</div>
        <button class="answer-sample-chip" data-sample-cmd="Tìm thông tin về các công trình kiến trúc có đường cong nổi tiếng">✦ Tìm thông tin công trình kiến trúc đường cong</button>
        <button class="answer-sample-chip" data-sample-cmd="Tìm phần mềm có chức năng nén và chỉnh sửa PDF miễn phí">✦ Tìm phần mềm có chức năng chỉnh sửa PDF</button>
        <button class="answer-sample-chip" data-sample-cmd="Tìm kiếm phần mềm AutoCAD bằng Edge">⚡ Tìm kiếm phần mềm AutoCAD bằng Edge</button>
      </div>
    `;
    bindSampleAnswerChips();
  }
}

function bindSampleAnswerChips() {
  document.querySelectorAll("[data-sample-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => runCommand(btn.dataset.sampleCmd));
  });
}

function appendChatBubble(msg) {
  const feed = document.getElementById("chat-feed");
  if (!feed) return;
  const div = document.createElement("div");
  div.className = `chat-bubble ${msg.sender} selectable`;
  const meta = document.createElement("div");
  meta.className = "chat-meta";
  meta.textContent = `[${msg.time || ""}] ${msg.label || msg.sender}`;
  const body = document.createElement("div");
  body.textContent = msg.text || "";
  div.appendChild(meta);
  div.appendChild(body);
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

function renderRecentPreview(items) {
  const ul = document.getElementById("recent-preview-list");
  if (!ul) return;
  ul.innerHTML = "";
  const slice = (items || []).slice(0, 3);
  if (slice.length === 0) {
    ul.innerHTML = '<li><span class="recent-dot"></span><span>Chưa có hoạt động gần đây</span></li>';
    return;
  }
  slice.forEach((it) => {
    const li = document.createElement("li");
    li.title = `${it.command}\n→ ${it.reply}`;
    li.innerHTML = `<span class="recent-dot"></span><span></span>`;
    li.querySelector("span:last-child").textContent = `${it.command} (${it.time_str})`;
    li.addEventListener("click", () => runCommand(it.command));
    ul.appendChild(li);
  });
}

/* ============================================================
 * 5. COMMAND EXECUTION & VOICE TRIGGERS
 * ============================================================ */
async function runCommand(cmdText) {
  const clean = (cmdText || "").trim();
  if (!clean || !api()) return;
  await api().submit_command(clean);
}

async function triggerMicOrStop() {
  if (!api()) return;
  await api().toggle_mic();
}

/* ============================================================
 * 6. PAGE DATA LOADERS (HISTORY, APPS, TASKS, SETTINGS)
 * ============================================================ */
async function refreshHistoryView() {
  if (!api()) return;
  const all = await api().get_history();
  state.history = all || [];
  renderHistoryList();
}

function renderHistoryList() {
  const box = document.getElementById("history-full-list");
  const q = (document.getElementById("history-filter").value || "").trim().toLowerCase();
  box.innerHTML = "";
  const filtered = state.history.filter(
    (it) => !q || it.command.toLowerCase().includes(q) || it.reply.toLowerCase().includes(q)
  );
  if (filtered.length === 0) {
    box.innerHTML = '<div style="color:#7c90b2; font-size:12.5px; padding:12px;">Không có mục lịch sử nào.</div>';
    return;
  }
  filtered.forEach((it) => {
    const row = document.createElement("div");
    row.className = "item-row";
    row.innerHTML = `
      <div style="min-width:0; flex:1;">
        <div style="font-size:13px; font-weight:700; color:#f8fafc;"></div>
        <div style="font-size:11.5px; color:#94a3b8; margin-top:3px; white-space:pre-wrap;"></div>
        <div style="font-size:10.5px; color:#64748b; margin-top:4px;">${it.time_str} • ${it.date_str}</div>
      </div>
      <button class="btn">Chạy lại</button>
    `;
    row.querySelector("div > div:nth-child(1)").textContent = it.command;
    row.querySelector("div > div:nth-child(2)").textContent = it.reply;
    row.querySelector("button").addEventListener("click", () => runCommand(it.command));
    box.appendChild(row);
  });
}

async function refreshAppsView() {
  if (!api()) return;
  const data = await api().get_apps_overview();
  state.openWindows = data.open_windows || [];
  state.installedApps = data.installed_apps || [];
  renderOpenWindows();
  renderInstalledApps();
}

function renderOpenWindows() {
  const grid = document.getElementById("open-windows-grid");
  grid.innerHTML = "";
  if (state.openWindows.length === 0) {
    grid.innerHTML = '<div style="color:#7c90b2; font-size:12px;">Không có cửa sổ nào khác đang mở.</div>';
    return;
  }
  state.openWindows.forEach((w) => {
    const tile = document.createElement("div");
    tile.className = "app-tile";
    tile.innerHTML = `
      <div style="min-width:0;">
        <div class="app-tile-name"></div>
        <div class="app-tile-sub"></div>
      </div>
      <span style="color:#22d3ee; font-size:11px; font-weight:700;">Chuyển</span>
    `;
    tile.querySelector(".app-tile-name").textContent = w.title;
    tile.querySelector(".app-tile-sub").textContent = w.process || "Window";
    tile.addEventListener("click", () => api().focus_window_by_hwnd(w.hwnd));
    grid.appendChild(tile);
  });
}

function renderInstalledApps() {
  const grid = document.getElementById("installed-apps-grid");
  const q = (document.getElementById("apps-filter").value || "").trim().toLowerCase();
  grid.innerHTML = "";
  const list = state.installedApps.filter((a) => !q || a.name.toLowerCase().includes(q)).slice(0, 60);
  if (list.length === 0) {
    grid.innerHTML = '<div style="color:#7c90b2; font-size:12px;">Không tìm thấy ứng dụng khớp.</div>';
    return;
  }
  list.forEach((a) => {
    const tile = document.createElement("div");
    tile.className = "app-tile";
    tile.innerHTML = `
      <div style="min-width:0;">
        <div class="app-tile-name"></div>
        <div class="app-tile-sub">${a.kind === "uwp" ? "Windows App" : "Shortcut"}</div>
      </div>
      <span style="color:#c084fc; font-size:11px; font-weight:700;">Mở</span>
    `;
    tile.querySelector(".app-tile-name").textContent = a.name;
    tile.addEventListener("click", () => runCommand(`mở ${a.name}`));
    grid.appendChild(tile);
  });
}

async function refreshTasksView(selectedHwnd = null) {
  if (!api()) return;
  const data = await api().get_tasks_overview(selectedHwnd);
  const ctx = data.running_context || {};
  const sel = document.getElementById("task-running-app-select");
  const badge = document.getElementById("task-context-badge");
  const sugBox = document.getElementById("task-context-suggestions");

  if (sel) {
    const prevVal = selectedHwnd || (ctx.window ? ctx.window.hwnd : "");
    sel.innerHTML = '<option value="">Tự động theo cửa sổ đang dùng gần nhất</option>';
    (ctx.open_windows || []).forEach((w) => {
      const opt = document.createElement("option");
      opt.value = String(w.hwnd);
      opt.textContent = `${w.title}${w.process ? " (" + w.process + ")" : ""}`;
      sel.appendChild(opt);
    });
    if (prevVal) sel.value = String(prevVal);
  }
  if (badge) {
    badge.textContent = ctx.app_display ? `Đang đối chiếu: ${ctx.app_display}` : "Chưa có cửa sổ nào";
  }
  if (sugBox) {
    sugBox.innerHTML = "";
    (ctx.suggested_tasks || []).forEach((t) => {
      const btn = document.createElement("button");
      btn.className = "btn btn-primary";
      btn.textContent = t.label;
      btn.addEventListener("click", () => {
        const hwndVal = sel && sel.value ? parseInt(sel.value, 10) : null;
        api().run_contextual_task(t.cmd, hwndVal);
      });
      sugBox.appendChild(btn);
    });
  }
  const pBox = document.getElementById("plugins-list");
  const plugins = data.plugins || [];
  if (plugins.length === 0) {
    pBox.textContent = "Chưa có plugin nào trong thư mục plugins/.";
  } else {
    pBox.innerHTML = "";
    plugins.forEach((p) => {
      const row = document.createElement("div");
      row.className = "item-row";
      row.innerHTML = `<div><strong style="color:#f8fafc;"></strong><div style="font-size:11px;color:#94a3b8;"></div></div>`;
      row.querySelector("strong").textContent = p.name;
      row.querySelector("div > div").textContent = `Từ khóa: ${(p.keywords || []).join(", ")}`;
      pBox.appendChild(row);
    });
  }

  const mBox = document.getElementById("macros-list");
  const macros = data.macros || {};
  mBox.innerHTML = "";
  Object.entries(macros).forEach(([name, steps]) => {
    const row = document.createElement("div");
    row.className = "item-row";
    row.innerHTML = `
      <div style="min-width:0; flex:1;">
        <div style="font-size:13px; font-weight:700; color:#f8fafc;"></div>
        <div style="font-size:11.5px; color:#94a3b8; margin-top:2px;"></div>
      </div>
      <div style="display:flex; gap:6px;">
        <button class="btn btn-primary btn-run-macro">Chạy</button>
        <button class="btn btn-danger btn-del-macro">Xóa</button>
      </div>
    `;
    row.querySelector("div > div:nth-child(1)").textContent = name;
    row.querySelector("div > div:nth-child(2)").textContent = (steps || []).join(" → ");
    row.querySelector(".btn-run-macro").addEventListener("click", () => runCommand(`chạy macro ${name}`));
    row.querySelector(".btn-del-macro").addEventListener("click", async () => {
      await api().delete_macro(name);
      refreshTasksView();
    });
    mBox.appendChild(row);
  });
}


const DEFAULT_DASH_PANELS = { answer: true, system: true, quick_actions: true, recent: true };
const DEFAULT_DASH_LAYOUT = {
  right_column_width: 360,
  answer_width: 360,
  answer_height: 235,
  system_width: 360,
  system_height: 148,
  quick_actions_width: 360,
  quick_actions_height: 124,
  recent_width: 360,
  recent_height: 124,
};

function getEffectivePanels(cfg) {
  return { ...DEFAULT_DASH_PANELS, ...((cfg && cfg.dashboard_panels) || {}) };
}

function getEffectiveLayout(cfg) {
  const raw = (cfg && cfg.dashboard_layout) || {};
  const fallbackW = Number(raw.right_column_width || DEFAULT_DASH_LAYOUT.right_column_width);
  return {
    ...DEFAULT_DASH_LAYOUT,
    answer_width: fallbackW,
    system_width: fallbackW,
    quick_actions_width: fallbackW,
    recent_width: fallbackW,
    ...raw,
  };
}

function renderQuickActionsCard(cfg) {
  const grid = document.getElementById("quick-actions-grid");
  if (!grid) return;
  grid.innerHTML = "";
  const items = (cfg && cfg.quick_actions) || [
    { label: "Mở YouTube", cmd: "mở youtube" },
    { label: "Mở Notion", cmd: "mở notion" },
    { label: "Mở AutoCAD", cmd: "mở autocad" },
    { label: "Tư vấn màn hình", cmd: "tư vấn phần mềm đang chạy" },
    { label: "Meta TFT", cmd: "meta TFT hiện tại" },
    { label: "Top YouTube", cmd: "những video tôi hay xem trên youtube" },
  ];
  items.forEach((it) => {
    const btn = document.createElement("button");
    btn.className = "quick-chip-btn";
    btn.title = it.cmd;
    btn.innerHTML = '<span class="quick-chip-dot"></span><span></span>';
    btn.querySelector("span:last-child").textContent = it.label;
    btn.addEventListener("click", () => runCommand(it.cmd));
    grid.appendChild(btn);
  });
}

function applyDashboardPanelsAndLayout(cfg) {
  const panels = getEffectivePanels(cfg);
  const layout = getEffectiveLayout(cfg);

  const mapEls = {
    answer: document.getElementById("answer-panel-card"),
    system: document.getElementById("system-overview-card"),
    quick_actions: document.getElementById("quick-actions-card"),
    recent: document.getElementById("recent-activity-card"),
  };
  const dimKeys = {
    answer: { w: "answer_width", h: "answer_height" },
    system: { w: "system_width", h: "system_height" },
    quick_actions: { w: "quick_actions_width", h: "quick_actions_height" },
    recent: { w: "recent_width", h: "recent_height" },
  };

  let visibleCount = 0;
  Object.entries(mapEls).forEach(([k, el]) => {
    if (!el) return;
    const isShown = Boolean(panels[k]);
    el.classList.toggle("hidden-panel", !isShown);
    if (isShown) {
      visibleCount += 1;
      const w = Number(layout[dimKeys[k].w] || DEFAULT_DASH_LAYOUT[dimKeys[k].w]);
      const h = Number(layout[dimKeys[k].h] || DEFAULT_DASH_LAYOUT[dimKeys[k].h]);
      el.style.width = `${w}px`;
      el.style.height = `${h}px`;
    }
  });

  const rightCol = document.getElementById("dash-right-column");
  if (rightCol) {
    rightCol.classList.toggle("hidden-panel", visibleCount === 0);
  }

  renderQuickActionsCard(cfg);
  if (orbRenderer) {
    setTimeout(() => orbRenderer.resize(), 30);
  }
}

function syncLayoutSlidersUI(layout) {
  const pairs = [
    ["set-w-answer", "val-w-answer", layout.answer_width],
    ["set-h-answer", "val-h-answer", layout.answer_height],
    ["set-w-system", "val-w-system", layout.system_width],
    ["set-h-system", "val-h-system", layout.system_height],
    ["set-w-quick", "val-w-quick", layout.quick_actions_width],
    ["set-h-quick", "val-h-quick", layout.quick_actions_height],
    ["set-w-recent", "val-w-recent", layout.recent_width],
    ["set-h-recent", "val-h-recent", layout.recent_height],
  ];
  pairs.forEach(([inputId, badgeId, val]) => {
    const inp = document.getElementById(inputId);
    const badge = document.getElementById(badgeId);
    if (inp) inp.value = String(val);
    if (badge) badge.textContent = `${val} px`;
  });
}

function initDashboardDragResizers() {
  const widthSpec = {
    answer: { field: "answer_width", min: 240, max: 660 },
    system: { field: "system_width", min: 240, max: 660 },
    quick_actions: { field: "quick_actions_width", min: 220, max: 660 },
    recent: { field: "recent_width", min: 220, max: 660 },
  };

  document.querySelectorAll(".panel-resize-left").forEach((handle) => {
    handle.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const pKey = handle.dataset.resizeWidthPanel;
      const spec = widthSpec[pKey];
      const panelEl = handle.closest(".dash-panel");
      if (!spec || !panelEl) return;

      const startX = e.clientX;
      const startW = panelEl.getBoundingClientRect().width;
      handle.classList.add("dragging");
      document.body.style.cursor = "ew-resize";

      const onMove = (ev) => {
        const dx = startX - ev.clientX;
        const newW = Math.max(spec.min, Math.min(spec.max, Math.round(startW + dx)));
        panelEl.style.width = `${newW}px`;
        if (!state.config.dashboard_layout) state.config.dashboard_layout = { ...DEFAULT_DASH_LAYOUT };
        state.config.dashboard_layout[spec.field] = newW;
        if (orbRenderer) orbRenderer.resize();
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        handle.classList.remove("dragging");
        document.body.style.cursor = "";
        if (api() && state.config.dashboard_layout) {
          api().save_dashboard_layout(state.config.dashboard_layout);
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });

  const heightSpec = {
    answer: { field: "answer_height", min: 130, max: 540 },
    system: { field: "system_height", min: 115, max: 320 },
    quick_actions: { field: "quick_actions_height", min: 90, max: 260 },
    recent: { field: "recent_height", min: 90, max: 260 },
  };

  document.querySelectorAll(".panel-resize-handle").forEach((handle) => {
    handle.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const pKey = handle.dataset.resizePanel;
      const spec = heightSpec[pKey];
      const panelEl = handle.closest(".dash-panel");
      if (!spec || !panelEl) return;

      const startY = e.clientY;
      const startH = panelEl.getBoundingClientRect().height;
      handle.classList.add("dragging");
      document.body.style.cursor = "ns-resize";

      const onMove = (ev) => {
        const dy = ev.clientY - startY;
        const newH = Math.max(spec.min, Math.min(spec.max, Math.round(startH + dy)));
        panelEl.style.height = `${newH}px`;
        if (!state.config.dashboard_layout) state.config.dashboard_layout = { ...DEFAULT_DASH_LAYOUT };
        state.config.dashboard_layout[spec.field] = newH;
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        handle.classList.remove("dragging");
        document.body.style.cursor = "";
        if (api() && state.config.dashboard_layout) {
          api().save_dashboard_layout(state.config.dashboard_layout);
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });
}

function populateSettingsForm() {
  const c = state.config || {};
  const panels = getEffectivePanels(c);
  const layout = getEffectiveLayout(c);
  document.getElementById("set-panel-answer").checked = Boolean(panels.answer);
  document.getElementById("set-panel-system").checked = Boolean(panels.system);
  document.getElementById("set-panel-quick").checked = Boolean(panels.quick_actions);
  document.getElementById("set-panel-recent").checked = Boolean(panels.recent);
  syncLayoutSlidersUI(layout);
  document.getElementById("set-user-name").value = c.user_name || "Huy Hà";
  document.getElementById("set-user-plan").value = c.user_plan || "Premium";
  document.getElementById("set-language").value = c.language || "vi";
  document.getElementById("set-stt-lang").value = c.stt_language || "bilingual";
  document.getElementById("set-tts-lang").value = c.tts_language || "vi-VN";
  document.getElementById("set-tts-rate").value = c.tts_rate || "+15%";
  document.getElementById("set-tts-enabled").checked = Boolean(c.tts_enabled);
  document.getElementById("set-instant-ack").checked = Boolean(c.tts_instant_ack);
  document.getElementById("set-prefer-installed").checked = Boolean(c.prefer_installed_apps !== undefined ? c.prefer_installed_apps : c.youtube_prefer_installed_app);
  document.getElementById("set-mic-sens").value = c.mic_sensitivity || "high";
  document.getElementById("set-mic-agc").checked = Boolean(c.mic_auto_gain !== undefined ? c.mic_auto_gain : true);
  document.getElementById("set-reuse-open").checked = Boolean(c.reuse_open_app_windows);
  const niEl = document.getElementById("set-non-intrusive");
  if (niEl) niEl.checked = Boolean(c.non_intrusive_background_actions !== undefined ? c.non_intrusive_background_actions : true);
  document.getElementById("set-yt-history").checked = Boolean(c.allow_browser_history_scan);
  document.getElementById("set-yt-app-win").checked = Boolean(c.youtube_open_in_app_window);
  document.getElementById("set-screen-assist").checked = Boolean(c.allow_screen_analysis);
  document.getElementById("set-wake-enabled").checked = Boolean(c.wake_word_enabled);
  document.getElementById("set-silent-bg").checked = Boolean(c.wake_silent_background);
  document.getElementById("set-startup").checked = Boolean(c.run_at_startup);
  document.getElementById("set-ai-provider").value = c.ai_provider || "auto_smart";
  document.getElementById("set-gemini-key").value = c.gemini_api_key || "";
  document.getElementById("set-gemini-model").value = c.gemini_model || "gemini-3.5-flash-lite";
  document.getElementById("set-ollama-url").value = c.ollama_url || "http://localhost:11434";
  document.getElementById("set-ollama-model").value = c.ollama_model || "qwen2.5:7b";
  document.getElementById("set-openai-key").value = c.openai_api_key || "";
  document.getElementById("set-openai-model").value = c.openai_model || "gpt-4o-mini";
  document.getElementById("set-wake-words").value = (c.wake_words || []).join(", ");
  document.getElementById("set-voice-hk").value = c.voice_hotkey || "ctrl+alt+space";
  document.getElementById("set-toggle-hk").value = c.toggle_hotkey || "ctrl+alt+e";
  document.getElementById("set-pause-sec").value = String(c.speech_pause_threshold || 1.3);
  document.getElementById("set-github-repo").value = c.github_repo || "";
  document.getElementById("set-auto-update").checked = Boolean(c.auto_check_update);

  const voiceSel = document.getElementById("set-tts-voice");
  voiceSel.innerHTML = "";
  (state.voices || []).forEach(([vid, label]) => {
    const opt = document.createElement("option");
    opt.value = vid;
    opt.textContent = label;
    voiceSel.appendChild(opt);
  });
  voiceSel.value = c.tts_voice || "vi-VN-HoaiMyNeural";
}

function applyConfigToShell(cfg) {
  state.config = cfg;
  applyDashboardPanelsAndLayout(cfg);
  state.lang = cfg.language || "vi";
  state.wakeEnabled = Boolean(cfg.wake_word_enabled);
  state.dryRun = Boolean(cfg.dry_run_default);

  const uname = cfg.user_name || "Huy Hà";
  document.getElementById("profile-name").textContent = uname;
  document.getElementById("profile-plan").textContent = cfg.user_plan || "Premium";
  const initials = uname.split(/\s+/).filter(Boolean).slice(-2).map((w) => w[0].toUpperCase()).join("") || "ED";
  document.getElementById("profile-avatar").textContent = initials;

  document.getElementById("quick-brain-select").value = cfg.ai_provider || "auto_smart";
  document.getElementById("quick-stt-select").value = cfg.stt_language || "bilingual";
  document.getElementById("btn-quick-wake").textContent = state.wakeEnabled ? "Gọi rảnh tay: BẬT" : "Gọi rảnh tay: TẮT";
  document.getElementById("btn-quick-dryrun").textContent = state.dryRun ? "Chạy thử: BẬT" : "Chạy thử: TẮT";

  if (state.lang === "en") {
    document.getElementById("greeting-line1").textContent = "Hello, I am";
    document.getElementById("greeting-line2").textContent = "How can I assist you today?";
    document.getElementById("lbl-brand-sub").textContent = "Smart Virtual Assistant";
    document.getElementById("dash-cmd-input").placeholder = "Speak or type your command...";
    document.getElementById("top-search-input").placeholder = "Search...";
  } else {
    document.getElementById("greeting-line1").textContent = "Xin chào, tôi là";
    document.getElementById("greeting-line2").textContent = "Tôi có thể giúp gì cho bạn hôm nay?";
    document.getElementById("lbl-brand-sub").textContent = "Trợ lý ảo thông minh";
    document.getElementById("dash-cmd-input").placeholder = "Nói hoặc nhập lệnh của bạn...";
    document.getElementById("top-search-input").placeholder = "Tìm kiếm...";
  }

  const titles = PAGE_TITLES[state.lang] || PAGE_TITLES.vi;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    const p = btn.dataset.page;
    const lbl = titles[p] || p;
    btn.dataset.tooltip = lbl;
    btn.querySelector(".nav-label").textContent = lbl;
  });
  document.getElementById("breadcrumb-current").textContent = titles[state.activePage] || state.activePage;
}

/* ============================================================
 * 7. EVENT BINDINGS & STARTUP HYDRATION
 * ============================================================ */
let orbRenderer = null;

function bindEvents() {
  document.getElementById("btn-collapse").addEventListener("click", () => {
    setSidebarCollapsed(!state.sidebarCollapsed, true);
  });

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.page));
  });

  document.getElementById("sidebar-profile").addEventListener("click", () => navigateTo("settings"));
  document.getElementById("btn-top-settings").addEventListener("click", () => navigateTo("settings"));
  document.getElementById("btn-see-all-history").addEventListener("click", () => navigateTo("history"));
  bindSampleAnswerChips();
  document.getElementById("btn-clear-answer").addEventListener("click", resetAnswerPanel);
  const quickTaskLink = document.getElementById("btn-open-tasks-from-quick");
  if (quickTaskLink) quickTaskLink.addEventListener("click", () => navigateTo("tasks"));

  initDashboardDragResizers();

  // Live preview sliders in Settings -> Giao diện
  const sliderBindings = [
    ["set-w-answer", "val-w-answer", "answer_width"],
    ["set-h-answer", "val-h-answer", "answer_height"],
    ["set-w-system", "val-w-system", "system_width"],
    ["set-h-system", "val-h-system", "system_height"],
    ["set-w-quick", "val-w-quick", "quick_actions_width"],
    ["set-h-quick", "val-h-quick", "quick_actions_height"],
    ["set-w-recent", "val-w-recent", "recent_width"],
    ["set-h-recent", "val-h-recent", "recent_height"],
  ];
  sliderBindings.forEach(([inpId, badgeId, field]) => {
    const inp = document.getElementById(inpId);
    const badge = document.getElementById(badgeId);
    if (!inp) return;
    inp.addEventListener("input", () => {
      const v = parseInt(inp.value, 10);
      if (badge) badge.textContent = `${v} px`;
      if (!state.config.dashboard_layout) state.config.dashboard_layout = { ...DEFAULT_DASH_LAYOUT };
      state.config.dashboard_layout[field] = v;
      applyDashboardPanelsAndLayout(state.config);
    });
  });

  // Live toggle preview for Dashboard panels in Settings -> Giao diện
  [
    ["set-panel-answer", "answer"],
    ["set-panel-system", "system"],
    ["set-panel-quick", "quick_actions"],
    ["set-panel-recent", "recent"],
  ].forEach(([chkId, pKey]) => {
    const chk = document.getElementById(chkId);
    if (!chk) return;
    chk.addEventListener("change", () => {
      if (!state.config.dashboard_panels) state.config.dashboard_panels = { ...DEFAULT_DASH_PANELS };
      state.config.dashboard_panels[pKey] = chk.checked;
      applyDashboardPanelsAndLayout(state.config);
    });
  });

  // Size presets in Settings -> Giao diện
  const applyPreset = (preset) => {
    state.config.dashboard_layout = { ...preset };
    syncLayoutSlidersUI(preset);
    applyDashboardPanelsAndLayout(state.config);
  };
  document.getElementById("btn-layout-compact").addEventListener("click", () =>
    applyPreset({
      answer_width: 300, answer_height: 185,
      system_width: 300, system_height: 132,
      quick_actions_width: 300, quick_actions_height: 105,
      recent_width: 300, recent_height: 105,
    })
  );
  document.getElementById("btn-layout-standard").addEventListener("click", () =>
    applyPreset({ ...DEFAULT_DASH_LAYOUT })
  );
  document.getElementById("btn-layout-wide").addEventListener("click", () =>
    applyPreset({
      answer_width: 460, answer_height: 300,
      system_width: 440, system_height: 168,
      quick_actions_width: 420, quick_actions_height: 145,
      recent_width: 420, recent_height: 155,
    })
  );
  document.getElementById("btn-layout-reset").addEventListener("click", () => {
    state.config.dashboard_panels = { ...DEFAULT_DASH_PANELS };
    document.getElementById("set-panel-answer").checked = true;
    document.getElementById("set-panel-system").checked = true;
    document.getElementById("set-panel-quick").checked = true;
    document.getElementById("set-panel-recent").checked = true;
    applyPreset({ ...DEFAULT_DASH_LAYOUT });
  });
  document.getElementById("btn-copy-answer").addEventListener("click", () => {
    if (!lastAnswerRawText) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(lastAnswerRawText);
    }
    const pill = document.getElementById("answer-intent-pill");
    if (pill) {
      const oldTxt = pill.textContent;
      pill.textContent = "Đã sao chép!";
      setTimeout(() => (pill.textContent = oldTxt), 1400);
    }
  });

  // Window controls
  document.getElementById("btn-win-min").addEventListener("click", () => api() && api().window_minimize());
  document.getElementById("btn-win-max").addEventListener("click", () => api() && api().window_toggle_maximize());
  document.getElementById("btn-win-close").addEventListener("click", () => api() && api().window_hide_to_tray());

  // Topbar search -> search apps or run command
  document.getElementById("top-search-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const q = e.target.value.trim();
      if (!q) return;
      document.getElementById("apps-filter").value = q;
      navigateTo("apps");
    }
  });

  document.getElementById("btn-top-update").addEventListener("click", async () => {
    if (!api()) return;
    const res = await api().check_updates(false);
    if (res && res.message) showDashboardReply(res.message);
  });

  // Dashboard mic & command form
  document.getElementById("btn-orb-mic").addEventListener("click", triggerMicOrStop);
  document.getElementById("btn-bar-mic").addEventListener("click", triggerMicOrStop);
  document.getElementById("btn-chat-mic").addEventListener("click", triggerMicOrStop);
  document.getElementById("btn-orb-cancel").addEventListener("click", () => api() && api().cancel_mic());
  document.getElementById("btn-bar-stop-tts").addEventListener("click", () => api() && api().stop_speaking());
  document.getElementById("btn-quick-stop-tts").addEventListener("click", () => api() && api().stop_speaking());

  document.getElementById("dash-cmd-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("dash-cmd-input");
    const val = inp.value.trim();
    if (!val) return;
    inp.value = "";
    runCommand(val);
  });

  document.getElementById("chat-cmd-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("chat-cmd-input");
    const val = inp.value.trim();
    if (!val) return;
    inp.value = "";
    runCommand(val);
  });

  // Assistant page quick controls
  document.getElementById("quick-brain-select").addEventListener("change", async (e) => {
    if (!api()) return;
    const cfg = await api().quick_update_setting("ai_provider", e.target.value);
    applyConfigToShell(cfg);
  });

  document.getElementById("quick-stt-select").addEventListener("change", async (e) => {
    if (!api()) return;
    const cfg = await api().quick_update_setting("stt_language", e.target.value);
    applyConfigToShell(cfg);
  });

  document.getElementById("btn-quick-wake").addEventListener("click", async () => {
    if (!api()) return;
    const cfg = await api().quick_update_setting("wake_word_enabled", !state.wakeEnabled);
    applyConfigToShell(cfg);
  });

  document.getElementById("btn-quick-dryrun").addEventListener("click", async () => {
    if (!api()) return;
    const cfg = await api().quick_update_setting("dry_run_default", !state.dryRun);
    applyConfigToShell(cfg);
  });

  document.getElementById("btn-quick-calibrate").addEventListener("click", () => api() && api().calibrate_mic());
  document.getElementById("btn-clear-chat").addEventListener("click", () => {
    document.getElementById("chat-feed").innerHTML = "";
    state.chatMessages = [];
  });

  // Task Center buttons
  document.querySelectorAll("[data-run-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      navigateTo("assistant");
      runCommand(btn.dataset.runCmd);
    });
  });

  document.getElementById("btn-refresh-context").addEventListener("click", () => {
    const sel = document.getElementById("task-running-app-select");
    refreshTasksView(sel && sel.value ? parseInt(sel.value, 10) : null);
  });

  document.getElementById("task-running-app-select").addEventListener("change", (e) => {
    const v = e.target.value ? parseInt(e.target.value, 10) : null;
    refreshTasksView(v);
  });

  document.getElementById("task-context-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("task-context-input");
    const cmd = inp.value.trim();
    if (!cmd || !api()) return;
    inp.value = "";
    const sel = document.getElementById("task-running-app-select");
    const hwndVal = sel && sel.value ? parseInt(sel.value, 10) : null;
    api().run_contextual_task(cmd, hwndVal);
    navigateTo("assistant");
  });

  document.getElementById("btn-reload-plugins").addEventListener("click", async () => {
    if (!api()) return;
    await runCommand("nạp lại plugin");
    refreshTasksView();
  });

  document.getElementById("btn-add-macro").addEventListener("click", async () => {
    if (!api()) return;
    const name = document.getElementById("new-macro-name").value.trim();
    const stepsRaw = document.getElementById("new-macro-steps").value.trim();
    if (!name || !stepsRaw) return;
    const steps = stepsRaw.split(";").map((s) => s.trim()).filter(Boolean);
    await api().save_macro(name, steps);
    document.getElementById("new-macro-name").value = "";
    document.getElementById("new-macro-steps").value = "";
    refreshTasksView();
  });

  // History & Apps filters
  document.getElementById("history-filter").addEventListener("input", renderHistoryList);
  document.getElementById("btn-clear-history").addEventListener("click", async () => {
    if (!api()) return;
    await api().clear_history();
    state.history = [];
    renderHistoryList();
    renderRecentPreview([]);
  });

  document.getElementById("apps-filter").addEventListener("input", renderInstalledApps);
  document.getElementById("btn-refresh-apps").addEventListener("click", async () => {
    if (!api()) return;
    await api().refresh_app_index();
    refreshAppsView();
  });

  // Settings actions
  document.getElementById("btn-test-voice").addEventListener("click", () => {
    if (!api()) return;
    api().test_voice(
      document.getElementById("set-tts-voice").value,
      document.getElementById("set-tts-rate").value
    );
  });

  document.getElementById("btn-save-settings").addEventListener("click", async () => {
    if (!api()) return;
    const payload = {
      user_name: document.getElementById("set-user-name").value.trim() || "Huy Hà",
      user_plan: document.getElementById("set-user-plan").value.trim() || "Premium",
      language: document.getElementById("set-language").value,
      stt_language: document.getElementById("set-stt-lang").value,
      tts_language: document.getElementById("set-tts-lang").value,
      tts_voice: document.getElementById("set-tts-voice").value,
      tts_rate: document.getElementById("set-tts-rate").value,
      tts_enabled: document.getElementById("set-tts-enabled").checked,
      tts_instant_ack: document.getElementById("set-instant-ack").checked,
      prefer_installed_apps: document.getElementById("set-prefer-installed").checked,
      youtube_prefer_installed_app: document.getElementById("set-prefer-installed").checked,
      mic_sensitivity: document.getElementById("set-mic-sens").value,
      mic_auto_gain: document.getElementById("set-mic-agc").checked,
      reuse_open_app_windows: document.getElementById("set-reuse-open").checked,
      allow_browser_history_scan: document.getElementById("set-yt-history").checked,
      youtube_open_in_app_window: document.getElementById("set-yt-app-win").checked,
      allow_screen_analysis: document.getElementById("set-screen-assist").checked,
      wake_word_enabled: document.getElementById("set-wake-enabled").checked,
      wake_silent_background: document.getElementById("set-silent-bg").checked,
      run_at_startup: document.getElementById("set-startup").checked,
      ai_provider: document.getElementById("set-ai-provider").value,
      gemini_api_key: document.getElementById("set-gemini-key").value.trim(),
      gemini_model: document.getElementById("set-gemini-model").value,
      ollama_url: document.getElementById("set-ollama-url").value.trim(),
      ollama_model: document.getElementById("set-ollama-model").value.trim(),
      openai_api_key: document.getElementById("set-openai-key").value.trim(),
      openai_model: document.getElementById("set-openai-model").value.trim(),
      wake_words: document.getElementById("set-wake-words").value.split(",").map((w) => w.trim()).filter(Boolean),
      voice_hotkey: document.getElementById("set-voice-hk").value.trim() || "ctrl+alt+space",
      toggle_hotkey: document.getElementById("set-toggle-hk").value.trim() || "ctrl+alt+e",
      speech_pause_threshold: parseFloat(document.getElementById("set-pause-sec").value) || 1.3,
      github_repo: document.getElementById("set-github-repo").value.trim(),
      auto_check_update: document.getElementById("set-auto-update").checked,
      dashboard_panels: {
        answer: document.getElementById("set-panel-answer").checked,
        system: document.getElementById("set-panel-system").checked,
        quick_actions: document.getElementById("set-panel-quick").checked,
        recent: document.getElementById("set-panel-recent").checked,
      },
      non_intrusive_background_actions: document.getElementById("set-non-intrusive") ? document.getElementById("set-non-intrusive").checked : true,
      dashboard_layout: {
        answer_width: parseInt(document.getElementById("set-w-answer").value, 10) || 360,
        answer_height: parseInt(document.getElementById("set-h-answer").value, 10) || 235,
        system_width: parseInt(document.getElementById("set-w-system").value, 10) || 360,
        system_height: parseInt(document.getElementById("set-h-system").value, 10) || 148,
        quick_actions_width: parseInt(document.getElementById("set-w-quick").value, 10) || 360,
        quick_actions_height: parseInt(document.getElementById("set-h-quick").value, 10) || 124,
        recent_width: parseInt(document.getElementById("set-w-recent").value, 10) || 360,
        recent_height: parseInt(document.getElementById("set-h-recent").value, 10) || 124,
      },
    };
    const res = await api().save_settings(payload);
    if (res && res.config) applyConfigToShell(res.config);
    const fb = document.getElementById("settings-feedback");
    fb.textContent = (res && res.message) || "Đã lưu cài đặt thành công.";
    setTimeout(() => (fb.textContent = ""), 4000);
  });

  document.getElementById("btn-check-update-settings").addEventListener("click", async () => {
    if (!api()) return;
    const fb = document.getElementById("settings-feedback");
    fb.textContent = "Đang kiểm tra bản cập nhật mới từ GitHub...";
    const res = await api().check_updates(true);
    fb.textContent = (res && res.message) || "Hoàn tất kiểm tra.";
  });

  // Escape key cancels live mic recording
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && state.mode === "listening" && api()) {
      api().cancel_mic();
    }
  });
}

async function hydrateFromPython() {
  if (!api()) return;
  try {
    const boot = await api().get_initial_state();
    state.version = boot.version || "26.12.17.23.01";
    state.voices = boot.voices || [];
    document.getElementById("titlebar-text").textContent = `EDDIE — v${state.version}`;
    applyConfigToShell(boot.config || {});
    setSidebarCollapsed(Boolean((boot.config || {}).sidebar_collapsed), false);
    renderRecentPreview(boot.recent_history || []);
    (boot.welcome_messages || []).forEach((m) => appendChatBubble(m));
    if (boot.metrics) window.eddieOnMetrics(boot.metrics);
  } catch (err) {
    console.error("Hydration failed:", err);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  buildWaveformBars();
  bindEvents();
  orbRenderer = new HolographicOrbRenderer(document.getElementById("orb-bg-canvas"));
  if (window.pywebview && window.pywebview.api) {
    hydrateFromPython();
  } else {
    window.addEventListener("pywebviewready", hydrateFromPython);
  }
});
