/* EDDIE AI — Desktop Dashboard Controller v7.0.0
 * Manages: Reactive UI State, Smooth Collapsible Sidebar, Animated 3D Holographic Orb Canvas,
 * Live Waveform Equalizer, Python PyWebView Bridge, and All 6 Application Pages.
 */

const state = {
  version: "26.12.18.17.01",
  lang: "vi",
  activePage: "dashboard",
  sidebarCollapsed: false,
  mode: "idle", // idle | listening | processing | speaking
  micCalibrated: true,
  dryRun: false,
  wakeEnabled: true,
  config: {},
  voices: [],
  audioDevices: { inputs: [], outputs: [] },
  settingsOpen: false,
  activeSettingsTab: "profile",
  micTesting: false,
  liveAudioLevel: 0,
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
    this.ctx = canvas.getContext("2d", { alpha: true, desynchronized: true });
    this.t = 0;
    this.isVisible = true;
    this._lastFrameTs = 0;
    this._rafId = null;

    // Pre-allocated geometry pools (0 per-frame allocations)
    this.particles = [];
    this.globeDots = [];
    this.trailSparks = [];
    this.pedestalSparks = [];

    // Offscreen pre-baked sprites (all heavy glow/shadowBlur baked ONCE on resize -> silky 60 FPS at tiny GPU cost!)
    this._cachedR = 0;
    this._cachedW = 0;
    this._spriteHexE = null;
    this._spriteOrbHalo = null;
    this._spriteOrbShell = null;
    this._spritePedestalBase = null;
    this._ribbonGrads = null;
    this._pedAnimGradCyanViolet = null;
    this._pedAnimGradIceMagenta = null;

    this._initGeometry();
    this.resize();
    window.addEventListener("resize", () => this.resize());

    const stageEl = document.getElementById("dash-main-stage");
    if (stageEl && typeof ResizeObserver !== "undefined") {
      this._ro = new ResizeObserver(() => this.resize());
      this._ro.observe(stageEl);
    }
    document.addEventListener("visibilitychange", () => this.setVisible(!document.hidden));
    this._ensureLoop();
  }

  static _isLandPoint(latDeg, lonDeg) {
    const blobs = [
      [48, -105, 24, 30], [34, -95, 16, 20], [62, -135, 12, 22], [22, -100, 9, 10],
      [-10, -58, 22, 16], [-34, -64, 18, 9],
      [51, 15, 13, 22], [62, 20, 9, 15],
      [12, 16, 20, 22], [-14, 24, 18, 13],
      [56, 86, 18, 46], [35, 98, 18, 32], [22, 78, 12, 13], [16, 105, 10, 12], [38, 138, 8, 8],
      [-25, 134, 12, 18],
      [73, -42, 8, 16],
    ];
    for (const [clat, clon, rlat, rlon] of blobs) {
      const dlat = (latDeg - clat) / rlat;
      const dlon = (lonDeg - clon) / rlon;
      if (dlat * dlat + dlon * dlon <= 1.0) return true;
    }
    return false;
  }

  _initGeometry() {
    const N = 460;
    const phi = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = phi * i;
      const x = Math.cos(theta) * r;
      const z = Math.sin(theta) * r;
      const latDeg = Math.asin(y) * (180 / Math.PI);
      const lonDeg = ((Math.atan2(z, x) * (180 / Math.PI) + 540) % 360) - 180;
      const isLand = HolographicOrbRenderer._isLandPoint(latDeg, lonDeg);
      if (!isLand && i % 4 !== 0) continue;
      this.globeDots.push({
        x,
        y: -y,
        z,
        land: isLand,
        hue: isLand ? (i % 5 === 0 ? "#ffffff" : "#a5f3fc") : (i % 2 === 0 ? "#38bdf8" : "#c084fc"),
      });
    }

    for (let i = 0; i < 38; i++) {
      this.particles.push({
        x: Math.random(),
        y: Math.random(),
        size: 1.0 + Math.random() * 1.8,
        speed: 0.00018 + Math.random() * 0.00035,
        phase: Math.random() * Math.PI * 2,
        color: i % 3 === 0 ? "#e879f9" : i % 2 === 0 ? "#67e8f9" : "#60a5fa",
      });
    }

    for (let i = 0; i < 16; i++) {
      this.trailSparks.push({
        u: Math.random(),
        speed: 0.0014 + Math.random() * 0.0016,
        ribbonIdx: i % 4,
        size: 1.6 + Math.random() * 1.7,
      });
    }

    // Floating holographic dust specks hovering above the pedestal rings (matching reference image)
    for (let i = 0; i < 18; i++) {
      const ang = (Math.PI * 2 * i) / 18 + Math.random() * 0.35;
      const dist = 0.85 + Math.random() * 1.35;
      this.pedestalSparks.push({
        ang,
        dist,
        lift: Math.random(),
        speed: 0.16 + Math.random() * 0.22,
        size: 1.1 + Math.random() * 1.6,
        rightSide: Math.cos(ang) > 0.15,
      });
    }
  }

  _shouldAnimate() {
    // Luôn chạy mượt 60 FPS khi cửa sổ hiển thị ở Trang chủ; dừng hẳn 0% GPU khi ẩn khay / thu nhỏ / mở Cài đặt / tab khác
    if (!this.isVisible || document.hidden) return false;
    if (state.activePage !== "dashboard" || state.settingsOpen) return false;
    return true;
  }

  _stopLoop() {
    if (this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  _ensureLoop() {
    if (this._shouldAnimate()) {
      if (!this._rafId) {
        this._lastFrameTs = 0;
        this._rafId = requestAnimationFrame((ts) => this._loop(ts));
      }
    } else {
      this._stopLoop();
    }
  }

  setVisible(visible) {
    this.isVisible = Boolean(visible);
    if (this.isVisible) {
      this._renderSingleFrame();
      this._ensureLoop();
    } else {
      this._stopLoop();
    }
  }

  resize() {
    const parent = this.canvas.parentElement;
    if (!parent) return;
    this.w = Math.max(320, parent.clientWidth);
    this.h = Math.max(320, parent.clientHeight);
    this.canvas.width = Math.floor(this.w);
    this.canvas.height = Math.floor(this.h);
    this._cachedW = 0; // Force ribbon gradient refresh for new width
    this._renderSingleFrame();
  }

  _rebuildCachedGradients(cx, cy, orbR) {
    if (this._cachedW === this.w && this._ribbonGrads && this._pedAnimGradCyanViolet) return;
    this._cachedW = this.w;
    const ctx = this.ctx;
    const w = this.w;

    const specs = [
      ["rgba(34,211,238,0.12)", "rgba(56,189,248,0.32)", "rgba(168,85,247,0.36)"],
      ["rgba(0,229,255,0.48)", "rgba(224,242,254,0.92)", "rgba(192,132,252,0.88)"],
      ["rgba(56,189,248,0.22)", "rgba(37,99,235,0.46)", "rgba(217,70,239,0.50)"],
      ["rgba(103,232,249,0.42)", "rgba(147,197,253,0.78)", "rgba(232,121,249,0.72)"],
      ["rgba(139,92,246,0.20)", "rgba(56,189,248,0.38)", "rgba(232,121,249,0.44)"],
      ["rgba(34,211,238,0.28)", "rgba(165,243,252,0.64)", "rgba(168,85,247,0.60)"],
    ];
    this._ribbonGrads = specs.map(([c1, c2, c3]) => {
      const g = ctx.createLinearGradient(0, cy + 80, w, cy - 120);
      g.addColorStop(0, c1);
      g.addColorStop(0.45, c2);
      g.addColorStop(1, c3);
      return g;
    });

    const span = orbR * 2.15;
    const g1 = ctx.createLinearGradient(cx - span, 0, cx + span, 0);
    g1.addColorStop(0, "#67e8f9");
    g1.addColorStop(0.28, "#00e5ff");
    g1.addColorStop(0.55, "#3b82f6");
    g1.addColorStop(0.82, "#a855f7");
    g1.addColorStop(1, "#f0abfc");
    this._pedAnimGradCyanViolet = g1;

    const g2 = ctx.createLinearGradient(cx - span, 0, cx + span, 0);
    g2.addColorStop(0, "#e0f2fe");
    g2.addColorStop(0.35, "#38bdf8");
    g2.addColorStop(0.72, "#c084fc");
    g2.addColorStop(1, "#f5d0fe");
    this._pedAnimGradIceMagenta = g2;
  }

  _rebuildSprites(orbR) {
    const qR = Math.max(48, Math.round(orbR));
    if (Math.abs(qR - this._cachedR) < 3 && this._spriteHexE && this._spritePedestalBase) return;
    this._cachedR = qR;
    this._cachedW = 0; // Refresh gradients matching new orbR

    // 1. Pre-render 3D Crystalline Hexagonal 'E' sprite ONCE
    const ePad = Math.ceil(qR * 0.95);
    const eSize = ePad * 2;
    const cE = document.createElement("canvas");
    cE.width = eSize;
    cE.height = eSize;
    this._paintCrystallineHexEToCtx(cE.getContext("2d"), ePad, ePad, qR * 0.50);
    this._spriteHexE = cE;

    // 2. Pre-render Orb Outer Halo + Glass Body sprite ONCE
    const hPad = Math.ceil(qR * 2.05);
    const hSize = hPad * 2;
    const cHalo = document.createElement("canvas");
    cHalo.width = hSize;
    cHalo.height = hSize;
    const ctxH = cHalo.getContext("2d");
    const halo = ctxH.createRadialGradient(hPad, hPad, qR * 0.25, hPad, hPad, qR * 2.0);
    halo.addColorStop(0, "rgba(0, 229, 255, 0.52)");
    halo.addColorStop(0.36, "rgba(37, 99, 235, 0.34)");
    halo.addColorStop(0.66, "rgba(192, 132, 252, 0.24)");
    halo.addColorStop(1, "rgba(2, 6, 20, 0)");
    ctxH.fillStyle = halo;
    ctxH.beginPath();
    ctxH.arc(hPad, hPad, qR * 2.0, 0, Math.PI * 2);
    ctxH.fill();

    const bodyGrad = ctxH.createRadialGradient(hPad - qR * 0.28, hPad - qR * 0.32, qR * 0.06, hPad, hPad, qR);
    bodyGrad.addColorStop(0, "rgba(224, 242, 254, 0.58)");
    bodyGrad.addColorStop(0.32, "rgba(14, 165, 233, 0.34)");
    bodyGrad.addColorStop(0.68, "rgba(99, 102, 241, 0.34)");
    bodyGrad.addColorStop(0.90, "rgba(192, 132, 252, 0.44)");
    bodyGrad.addColorStop(1, "rgba(0, 229, 255, 0.78)");
    ctxH.fillStyle = bodyGrad;
    ctxH.beginPath();
    ctxH.arc(hPad, hPad, qR, 0, Math.PI * 2);
    ctxH.fill();
    this._spriteOrbHalo = cHalo;

    // 3. Pre-render Orb Shell + Pink Lower-Left Rim + Double Neon Rim ONCE
    const sPad = Math.ceil(qR * 1.32);
    const sSize = sPad * 2;
    const cShell = document.createElement("canvas");
    cShell.width = sSize;
    cShell.height = sSize;
    const ctxS = cShell.getContext("2d");
    const pinkRim = ctxS.createRadialGradient(sPad - qR * 0.62, sPad + qR * 0.58, 2, sPad - qR * 0.52, sPad + qR * 0.52, qR * 0.85);
    pinkRim.addColorStop(0, "rgba(232, 121, 249, 0.48)");
    pinkRim.addColorStop(1, "rgba(232, 121, 249, 0)");
    ctxS.save();
    ctxS.beginPath();
    ctxS.arc(sPad, sPad, qR * 0.99, 0, Math.PI * 2);
    ctxS.clip();
    ctxS.fillStyle = pinkRim;
    ctxS.fillRect(0, 0, sSize, sSize);
    ctxS.restore();

    const rimGrad = ctxS.createLinearGradient(sPad - qR, sPad - qR, sPad + qR, sPad + qR);
    rimGrad.addColorStop(0, "#cffafe");
    rimGrad.addColorStop(0.32, "#00e5ff");
    rimGrad.addColorStop(0.68, "#60a5fa");
    rimGrad.addColorStop(1, "#e879f9");
    ctxS.strokeStyle = rimGrad;
    ctxS.lineWidth = 2.8;
    ctxS.shadowBlur = 24;
    ctxS.shadowColor = "#00e5ff";
    ctxS.beginPath();
    ctxS.arc(sPad, sPad, qR, 0, Math.PI * 2);
    ctxS.stroke();
    this._spriteOrbShell = cShell;

    // 4. Pre-render HIGH-FIDELITY 7-Ring Holographic Pedestal Sprite ONCE (exact match to reference image!)
    this._spritePedestalBase = this._buildPedestalSprite(qR);
  }

  _buildPedestalSprite(R) {
    // Wide canvas to hold full 7-ring pedestal + outer flares + vertical holographic light pillars
    const pw = Math.ceil(R * 5.6);
    const ph = Math.ceil(R * 2.6);
    const canvas = document.createElement("canvas");
    canvas.width = pw;
    canvas.height = ph;
    const ctx = canvas.getContext("2d");
    const cx = pw * 0.5;
    const py = ph * 0.66; // Pedestal center leaves upper room for subtle vertical projection curtains
    const ratio = 0.215;

    ctx.save();

    // A. Subtle vertical translucent cyan/blue holographic projection pillars rising behind the orb
    for (const side of (-1, 1)) {
      const px = cx + side * R * 1.44;
      const beam = ctx.createLinearGradient(px, py, px, py - R * 1.55);
      beam.addColorStop(0, side < 0 ? "rgba(0, 229, 255, 0.24)" : "rgba(168, 85, 247, 0.22)");
      beam.addColorStop(0.5, "rgba(59, 130, 246, 0.08)");
      beam.addColorStop(1, "rgba(2, 6, 20, 0)");
      ctx.strokeStyle = beam;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(px, py - R * 1.55);
      ctx.stroke();

      // Soft vertical light sheet inside the pillar
      const sheet = ctx.createLinearGradient(px, py, px, py - R * 1.35);
      sheet.addColorStop(0, side < 0 ? "rgba(34, 211, 238, 0.09)" : "rgba(168, 85, 247, 0.08)");
      sheet.addColorStop(1, "rgba(2, 6, 20, 0)");
      ctx.fillStyle = sheet;
      ctx.fillRect(side < 0 ? px : px - R * 0.26, py - R * 1.35, R * 0.26, R * 1.35);
    }

    // B. Rich Multi-Layered Ambient Floor Glow Pool directly beneath the Orb
    ctx.save();
    ctx.translate(cx, py);
    ctx.scale(1, ratio * 1.18);
    const pool = ctx.createRadialGradient(0, -R * 0.12, R * 0.05, 0, 0, R * 2.45);
    pool.addColorStop(0, "rgba(255, 255, 255, 0.92)");
    pool.addColorStop(0.11, "rgba(165, 243, 252, 0.72)");
    pool.addColorStop(0.26, "rgba(0, 229, 255, 0.42)");
    pool.addColorStop(0.50, "rgba(29, 78, 216, 0.28)");
    pool.addColorStop(0.76, "rgba(147, 51, 234, 0.18)");
    pool.addColorStop(1, "rgba(2, 6, 20, 0)");
    ctx.fillStyle = pool;
    ctx.beginPath();
    ctx.arc(0, 0, R * 2.45, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // C. Subtle Horizontal Radial Perspective Spokes & Outer HUD Ticks (exact futuristic tech grid)
    const spokeAngles = [0, 0.42, 1.12, 2.02, 2.72, Math.PI, Math.PI + 0.42, Math.PI + 1.12, Math.PI + 2.02, Math.PI + 2.72];
    for (const a of spokeAngles) {
      const x1 = cx + Math.cos(a) * R * 0.88;
      const y1 = py + Math.sin(a) * R * 0.88 * ratio;
      const x2 = cx + Math.cos(a) * R * 2.34;
      const y2 = py + Math.sin(a) * R * 2.34 * ratio;
      const sg = ctx.createLinearGradient(x1, y1, x2, y2);
      sg.addColorStop(0, Math.cos(a) >= 0 ? "rgba(192, 132, 252, 0.34)" : "rgba(56, 189, 248, 0.36)");
      sg.addColorStop(0.7, Math.cos(a) >= 0 ? "rgba(168, 85, 247, 0.18)" : "rgba(34, 211, 238, 0.20)");
      sg.addColorStop(1, "rgba(2, 6, 20, 0)");
      ctx.strokeStyle = sg;
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }

    // 60 precision HUD tick marks along the outer perimeter between Ring 5 and Ring 6
    ctx.strokeStyle = "rgba(103, 232, 249, 0.25)";
    ctx.lineWidth = 0.9;
    ctx.beginPath();
    for (let k = 0; k < 60; k++) {
      const a = (Math.PI * 2 * k) / 60;
      const rIn = k % 5 === 0 ? 1.94 : 2.01;
      const rOut = 2.08;
      ctx.moveTo(cx + Math.cos(a) * R * rIn, py + Math.sin(a) * R * rIn * ratio);
      ctx.lineTo(cx + Math.cos(a) * R * rOut, py + Math.sin(a) * R * rOut * ratio);
    }
    ctx.stroke();

    // Helper: draw full or partial glowing elliptical ring with left-cyan -> center-blue -> right-magenta gradient
    const drawStyledRing = (rx, lw, stops, dash = [], blur = 14, glowColor = "#00e5ff", startA = 0, endA = Math.PI * 2, alpha = 1.0) => {
      const ry = rx * ratio;
      const g = ctx.createLinearGradient(cx - rx, py, cx + rx, py);
      for (const [pos, col] of stops) g.addColorStop(pos, col);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.setLineDash(dash);
      ctx.strokeStyle = g;
      ctx.lineWidth = lw;
      ctx.lineCap = "round";
      ctx.shadowBlur = blur;
      ctx.shadowColor = glowColor;
      ctx.beginPath();
      ctx.ellipse(cx, py, rx, ry, 0, startA, endA);
      ctx.stroke();
      ctx.restore();
    };

    // D. EXACT 7 CONCENTRIC RINGS (inner -> outer matching reference image)
    // Ring 7 (outermost subtle atmospheric radar ring)
    drawStyledRing(
      R * 2.38, 1.0,
      [[0, "rgba(34,211,238,0.18)"], [0.35, "rgba(59,130,246,0.22)"], [0.75, "rgba(168,85,247,0.24)"], [1, "rgba(232,121,249,0.16)"]],
      [16, 14], 6, "#38bdf8", 0, Math.PI * 2, 0.72
    );

    // Ring 6 (outer segmented circuit ring with glowing nodes)
    drawStyledRing(
      R * 2.08, 1.35,
      [[0, "#22d3ee"], [0.35, "#3b82f6"], [0.72, "#a855f7"], [1, "#e879f9"]],
      [26, 10, 8, 10], 10, "#38bdf8", 0, Math.PI * 2, 0.78
    );

    // Ring 5 (HERO PROMINENT OUTER RING: bright cyan-blue left -> vivid purple-magenta right!)
    drawStyledRing(
      R * 1.76, 5.2,
      [[0, "rgba(0,229,255,0.34)"], [0.42, "rgba(37,99,235,0.30)"], [0.76, "rgba(168,85,247,0.38)"], [1, "rgba(240,171,252,0.42)"]],
      [], 18, "#38bdf8", 0, Math.PI * 2, 0.85
    );
    drawStyledRing(
      R * 1.76, 2.5,
      [[0, "#a5f3fc"], [0.22, "#00e5ff"], [0.48, "#3b82f6"], [0.76, "#a855f7"], [0.92, "#e879f9"], [1, "#fae8ff"]],
      [], 14, "#00e5ff", 0, Math.PI * 2, 0.98
    );

    // Ring 4 (Dual precision track: crisp thin hairline + vivid neon violet-magenta right-front arc & ice-cyan left-front arc)
    drawStyledRing(
      R * 1.46, 1.25,
      [[0, "#38bdf8"], [0.5, "#60a5fa"], [1, "#c084fc"]],
      [], 8, "#38bdf8", 0, Math.PI * 2, 0.68
    );
    // Vivid magenta-violet highlight arc on right curve of Ring 4 (signature detail of reference image)
    drawStyledRing(
      R * 1.46, 3.0,
      [[0, "#8b5cf6"], [0.5, "#e879f9"], [1, "#ffffff"]],
      [], 16, "#e879f9", -0.35, 0.58, 0.96
    );
    // Bright ice-cyan highlight arc on left curve of Ring 4
    drawStyledRing(
      R * 1.46, 2.8,
      [[0, "#ffffff"], [0.5, "#67e8f9"], [1, "#0ea5e9"]],
      [], 16, "#00e5ff", Math.PI - 0.55, Math.PI + 0.35, 0.95
    );

    // Ring 3 (Strong mid-inner energy ring: bright cyan left -> cobalt front -> electric violet right)
    drawStyledRing(
      R * 1.18, 2.3,
      [[0, "#cffafe"], [0.28, "#22d3ee"], [0.52, "#3b82f6"], [0.80, "#a855f7"], [1, "#f0abfc"]],
      [], 14, "#22d3ee", 0, Math.PI * 2, 0.96
    );
    // Extra front-half brightness accent on Ring 3
    drawStyledRing(
      R * 1.18, 1.5,
      [[0, "#ffffff"], [0.45, "#a5f3fc"], [0.85, "#e9d5ff"], [1, "#ffffff"]],
      [38, 12], 10, "#67e8f9", 0.15, Math.PI - 0.15, 0.85
    );

    // Ring 2 (Inner bright electric cyan-blue ring)
    drawStyledRing(
      R * 0.90, 2.1,
      [[0, "#e0f2fe"], [0.35, "#00e5ff"], [0.68, "#60a5fa"], [1, "#d8b4fe"]],
      [], 14, "#00e5ff", 0, Math.PI * 2, 0.96
    );

    // Ring 1 (Innermost super-luminous white-cyan core ring directly under orb)
    drawStyledRing(
      R * 0.62, 2.2,
      [[0, "#ffffff"], [0.5, "#cffafe"], [1, "#ffffff"]],
      [], 16, "#67e8f9", 0, Math.PI * 2, 1.0
    );

    // E. Pinpoint Glowing Tech Nodes sitting on Outer Ring 6 & Ring 5 intersections (matching reference image)
    const nodeSpots = [
      { r: 2.08, a: 0.08, c: "#f0abfc", sz: 2.6 },
      { r: 2.08, a: 0.42, c: "#c084fc", sz: 2.2 },
      { r: 2.08, a: 2.72, c: "#67e8f9", sz: 2.3 },
      { r: 2.08, a: Math.PI - 0.06, c: "#a5f3fc", sz: 2.7 },
      { r: 2.08, a: Math.PI + 0.42, c: "#38bdf8", sz: 2.0 },
      { r: 2.08, a: Math.PI * 2 - 0.42, c: "#d946ef", sz: 2.1 },
      { r: 1.76, a: 0.14, c: "#ffffff", sz: 2.8 },
      { r: 1.76, a: Math.PI - 0.12, c: "#ffffff", sz: 2.8 },
      { r: 1.46, a: 0.34, c: "#fae8ff", sz: 2.2 },
      { r: 1.46, a: Math.PI - 0.34, c: "#e0f2fe", sz: 2.2 },
    ];
    for (const nd of nodeSpots) {
      const nx = cx + Math.cos(nd.a) * R * nd.r;
      const ny = py + Math.sin(nd.a) * R * nd.r * ratio;
      const ng = ctx.createRadialGradient(nx, ny, 0.4, nx, ny, nd.sz * 3.2);
      ng.addColorStop(0, "#ffffff");
      ng.addColorStop(0.35, nd.c);
      ng.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = ng;
      ctx.beginPath();
      ctx.arc(nx, ny, nd.sz * 3.2, 0, Math.PI * 2);
      ctx.fill();
    }

    // F. Intense Specular Side Light Flares at Far-Left (Cyan) & Far-Right (Pink-Magenta) of Ring 5
    const paintFlare = (fx, fy, coreCol, haloCol, rxFlare, ryFlare) => {
      ctx.save();
      ctx.translate(fx, fy);
      ctx.scale(1, ryFlare / rxFlare);
      const fg = ctx.createRadialGradient(0, 0, 1, 0, 0, rxFlare);
      fg.addColorStop(0, "#ffffff");
      fg.addColorStop(0.22, coreCol);
      fg.addColorStop(0.58, haloCol);
      fg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = fg;
      ctx.beginPath();
      ctx.arc(0, 0, rxFlare, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    };
    paintFlare(cx - R * 1.75, py + R * 0.03, "rgba(103, 232, 249, 0.92)", "rgba(0, 229, 255, 0.25)", R * 0.34, R * 0.11);
    paintFlare(cx + R * 1.75, py + R * 0.03, "rgba(240, 171, 252, 0.95)", "rgba(217, 70, 239, 0.28)", R * 0.36, R * 0.11);
    paintFlare(cx, py - R * 0.04, "rgba(207, 250, 254, 0.95)", "rgba(0, 229, 255, 0.32)", R * 0.56, R * 0.15);

    ctx.restore();
    return canvas;
  }

  _paintCrystallineHexEToCtx(ctx, cx, cy, scaleR) {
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

    const fTopLeft = [P(0.0, -0.90), P(-0.78, -0.45), P(-0.48, -0.27), P(0.0, -0.56)];
    const fTopRight = [P(0.0, -0.90), P(0.78, -0.45), P(0.57, -0.20), P(0.0, -0.56)];
    const fLeftSpine = [P(-0.78, -0.45), P(-0.78, 0.45), P(-0.48, 0.27), P(-0.48, -0.27)];
    const fBotLeft = [P(-0.78, 0.45), P(0.0, 0.90), P(0.0, 0.56), P(-0.48, 0.27)];
    const fBotRight = [P(0.0, 0.90), P(0.78, 0.45), P(0.78, 0.14), P(0.0, 0.56)];
    const fMidTop = [P(-0.48, 0.03), P(0.52, -0.32), P(0.78, -0.14), P(-0.22, 0.21)];
    const fMidBot = [P(-0.48, 0.03), P(-0.22, 0.21), P(0.78, -0.14), P(0.64, 0.06), P(-0.48, 0.27)];
    const innerCavity = [P(0, -0.56), P(0.52, -0.26), P(0.52, 0.26), P(0, 0.56), P(-0.48, 0.27), P(-0.48, -0.27)];

    ctx.save();
    ctx.shadowBlur = 24;
    ctx.shadowColor = "#00e5ff";

    drawPoly(innerCavity, "rgba(7, 22, 60, 0.58)", "rgba(103, 232, 249, 0.35)", 1.0);

    const gSpine = ctx.createLinearGradient(...P(-0.78, -0.45), ...P(-0.48, 0.45));
    gSpine.addColorStop(0, "#38bdf8");
    gSpine.addColorStop(0.5, "#6366f1");
    gSpine.addColorStop(1, "#c084fc");
    drawPoly(fLeftSpine, gSpine, "rgba(207, 250, 254, 0.92)", 1.5);

    const gBotL = ctx.createLinearGradient(...P(-0.78, 0.45), ...P(0, 0.90));
    gBotL.addColorStop(0, "#d8b4fe");
    gBotL.addColorStop(0.55, "#a855f7");
    gBotL.addColorStop(1, "#6366f1");
    ctx.shadowColor = "#c084fc";
    drawPoly(fBotLeft, gBotL, "rgba(243, 232, 255, 0.95)", 1.5);

    const gBotR = ctx.createLinearGradient(...P(0, 0.90), ...P(0.78, 0.14));
    gBotR.addColorStop(0, "#3b82f6");
    gBotR.addColorStop(0.55, "#0ea5e9");
    gBotR.addColorStop(1, "#67e8f9");
    ctx.shadowColor = "#22d3ee";
    drawPoly(fBotRight, gBotR, "rgba(207, 250, 254, 0.95)", 1.5);

    const gTopR = ctx.createLinearGradient(...P(0, -0.90), ...P(0.78, -0.45));
    gTopR.addColorStop(0, "#a5f3fc");
    gTopR.addColorStop(1, "#0284c7");
    drawPoly(fTopRight, gTopR, "rgba(224, 242, 254, 0.95)", 1.5);

    const gTopL = ctx.createLinearGradient(...P(0, -0.90), ...P(-0.78, -0.45));
    gTopL.addColorStop(0, "#ffffff");
    gTopL.addColorStop(0.45, "#67e8f9");
    gTopL.addColorStop(1, "#38bdf8");
    drawPoly(fTopLeft, gTopL, "#ffffff", 1.7);

    drawPoly(fMidBot, "rgba(56, 189, 248, 0.9)", "rgba(186, 230, 253, 0.85)", 1.3);

    const gMidTop = ctx.createLinearGradient(...P(-0.48, 0.03), ...P(0.78, -0.14));
    gMidTop.addColorStop(0, "#cffafe");
    gMidTop.addColorStop(0.5, "#ffffff");
    gMidTop.addColorStop(1, "#67e8f9");
    ctx.shadowColor = "#67e8f9";
    drawPoly(fMidTop, gMidTop, "#ffffff", 1.8);

    ctx.beginPath();
    ctx.moveTo(...P(-0.78, -0.45));
    ctx.lineTo(...P(0.0, -0.90));
    ctx.lineTo(...P(0.78, -0.45));
    ctx.strokeStyle = "rgba(255, 255, 255, 0.95)";
    ctx.lineWidth = 2.0;
    ctx.stroke();
    ctx.restore();
  }

  _ribbonY(nx, cy, t, amp, yOff, phase) {
    const slope = (0.48 - nx) * 195;
    return cy + yOff + slope + Math.sin(nx * 4.8 + t * 0.72 + phase) * amp;
  }

  _drawEnergyRibbons(ctx, cx, cy, w, h, t) {
    const strands = [
      { width: 9.0, amp: 44, yOff: 44, phase: 0.0 },
      { width: 1.6, amp: 44, yOff: 42, phase: 0.04 },
      { width: 5.0, amp: 54, yOff: 30, phase: 0.55 },
      { width: 1.3, amp: 54, yOff: 30, phase: 0.57 },
      { width: 3.0, amp: 38, yOff: 58, phase: 1.75 },
      { width: 1.1, amp: 49, yOff: 50, phase: 2.25 },
    ];
    ctx.save();
    for (let i = 0; i < strands.length; i++) {
      const s = strands[i];
      ctx.beginPath();
      ctx.strokeStyle = this._ribbonGrads ? this._ribbonGrads[i] : "#38bdf8";
      ctx.lineWidth = s.width;
      for (let x = 0; x <= w; x += 22) {
        const nx = x / w;
        const y = this._ribbonY(nx, cy, t, s.amp, s.yOff, s.phase);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }

    for (const sp of this.trailSparks) {
      sp.u = (sp.u + sp.speed) % 1.0;
      const st = strands[sp.ribbonIdx];
      const sx = sp.u * w;
      const sy = this._ribbonY(sp.u, cy, t, st.amp, st.yOff, st.phase);
      ctx.fillStyle = sp.u > 0.6 ? "rgba(217,70,239,0.34)" : "rgba(34,211,238,0.34)";
      ctx.beginPath();
      ctx.arc(sx, sy, sp.size * 2.3, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = sp.u > 0.6 ? "#f0abfc" : "#e0f2fe";
      ctx.beginPath();
      ctx.arc(sx, sy, sp.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  _drawPedestal(ctx, cx, py, baseR, t, activeBoost, isListening) {
    const ratio = 0.215;
    ctx.save();

    // 1. Stamp the pre-baked high-detail 7-ring pedestal sprite (< 0.08ms on GPU!)
    if (this._spritePedestalBase) {
      const sp = this._spritePedestalBase;
      ctx.drawImage(sp, cx - sp.width * 0.5, py - sp.height * 0.66);
    }

    // 2. Smooth 60 FPS counter-rotating luminous HUD arc segments on Rings 3, 4, and 6 (ZERO shadowBlur!)
    const animArcs = [
      { r: baseR * 1.18, speed: 0.42, span: 1.05, lw: 2.2, grad: this._pedAnimGradIceMagenta },
      { r: baseR * 1.46, speed: -0.32, span: 1.35, lw: 2.0, grad: this._pedAnimGradCyanViolet },
      { r: baseR * 2.08, speed: 0.20, span: 0.85, lw: 1.7, grad: this._pedAnimGradCyanViolet },
    ];
    ctx.lineCap = "round";
    for (let i = 0; i < animArcs.length; i++) {
      const a = animArcs[i];
      const start = t * a.speed * (activeBoost ? 1.9 : 1.0) + i * 2.1;
      const ry = a.r * ratio;
      ctx.strokeStyle = a.grad || "#67e8f9";
      ctx.globalAlpha = 0.85;
      ctx.lineWidth = a.lw;
      ctx.beginPath();
      ctx.ellipse(cx, py, a.r, ry, 0, start, start + a.span);
      ctx.stroke();

      // Opposite mirror arc for balanced holographic sweep
      ctx.globalAlpha = 0.62;
      ctx.beginPath();
      ctx.ellipse(cx, py, a.r, ry, 0, start + Math.PI, start + Math.PI + a.span * 0.72);
      ctx.stroke();
    }

    // 3. Expanding 60 FPS sonar wave along the pedestal plane when actively listening
    if (isListening) {
      const p = (t * 0.85) % 1.0;
      const sr = baseR * (0.65 + p * 1.65);
      ctx.globalAlpha = (1 - p) * 0.82;
      ctx.strokeStyle = "#67e8f9";
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.ellipse(cx, py, sr, sr * ratio, 0, 0, Math.PI * 2);
      ctx.stroke();
    }

    // 4. Delicate 60 FPS floating micro-sparks rising gently above the rings
    for (const sp of this.pedestalSparks) {
      sp.lift = (sp.lift + sp.speed * 0.008) % 1.0;
      const ang = sp.ang + t * 0.08;
      const sx = cx + Math.cos(ang) * baseR * sp.dist;
      const sy = py + Math.sin(ang) * baseR * sp.dist * ratio - sp.lift * baseR * 0.36;
      const fade = Math.sin(sp.lift * Math.PI);
      ctx.globalAlpha = fade * 0.85;
      ctx.fillStyle = sp.rightSide ? "#f0abfc" : "#a5f3fc";
      ctx.fillRect(sx - sp.size * 0.5, sy - sp.size * 0.5, sp.size * 1.4, sp.size * 1.4);
    }

    ctx.globalAlpha = 1;
    ctx.restore();
  }

  _drawOrb(ctx, cx, cy, R, t, mode) {
    const isListening = mode === "listening";
    const isBusy = mode === "processing";
    const speed = isBusy ? 2.4 : isListening ? 1.85 : 0.72;
    const liveAmp = isListening ? (state.liveAudioLevel || 0) * 0.08 : 0;
    const pulse = 1 + liveAmp + Math.sin(t * (isListening ? 6.0 : 2.1)) * (isListening ? 0.042 : 0.012);
    const radius = R * pulse;

    ctx.save();

    if (isListening) {
      const wavePhase = (t * 0.9) % 1.0;
      ctx.beginPath();
      ctx.arc(cx, cy, radius * (1.06 + wavePhase * 0.75), 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(0, 229, 255, ${(1 - wavePhase) * 0.75})`;
      ctx.lineWidth = 2.6;
      ctx.stroke();
    }

    if (this._spriteOrbHalo) {
      const hw = this._spriteOrbHalo.width * pulse;
      const hh = this._spriteOrbHalo.height * pulse;
      ctx.drawImage(this._spriteOrbHalo, cx - hw * 0.5, cy - hh * 0.5, hw, hh);
    }

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.985, 0, Math.PI * 2);
    ctx.clip();

    ctx.strokeStyle = "rgba(165, 243, 252, 0.24)";
    ctx.lineWidth = 1.0;
    for (let m = -2; m <= 2; m++) {
      ctx.beginPath();
      ctx.ellipse(cx, cy + m * radius * 0.31, radius * Math.cos(m * 0.33), radius * 0.14, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    for (let l = 0; l < 4; l++) {
      const ang = (Math.PI / 4) * l + t * 0.18;
      ctx.beginPath();
      ctx.ellipse(cx, cy, Math.abs(Math.cos(ang)) * radius, radius, 0, 0, Math.PI * 2);
      ctx.stroke();
    }

    const rotY = t * 0.38 * speed;
    const rotX = 0.24;
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);

    for (const p of this.globeDots) {
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      if (z2 < -0.22) continue;
      const alpha = Math.min(1.0, Math.max(0.14, (z2 + 0.5) * (p.land ? 0.92 : 0.38)));
      const px = cx + x1 * radius * 0.94;
      const py = cy + y2 * radius * 0.94;
      ctx.fillStyle = p.hue;
      ctx.globalAlpha = alpha;
      const sz = p.land ? 3.2 : 1.9;
      ctx.fillRect(px - sz * 0.5, py - sz * 0.5, sz, sz);
    }
    ctx.globalAlpha = 1;
    ctx.restore();

    if (this._spriteOrbShell) {
      const sw = this._spriteOrbShell.width * pulse;
      const sh = this._spriteOrbShell.height * pulse;
      ctx.drawImage(this._spriteOrbShell, cx - sw * 0.5, cy - sh * 0.5, sw, sh);
    }

    const orbits = [
      { tilt: -0.46, rx: radius * 1.35, ry: radius * 0.44, color: "#22d3ee", nodes: [{ ph: 0.4, sz: 4.8 }, { ph: 3.55, sz: 3.4 }] },
      { tilt: 0.44, rx: radius * 1.32, ry: radius * 0.43, color: "#e879f9", nodes: [{ ph: 1.9, sz: 4.4 }, { ph: 5.1, sz: 3.2 }] },
      { tilt: -0.06, rx: radius * 1.18, ry: radius * 0.50, color: "#60a5fa", nodes: [{ ph: 2.7, sz: 3.8 }] },
    ];
    orbits.forEach((o, i) => {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(o.tilt + Math.sin(t * 0.32 + i) * 0.035);
      ctx.beginPath();
      ctx.strokeStyle = o.color;
      ctx.globalAlpha = 0.22;
      ctx.lineWidth = 4.6;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, Math.PI * 2);
      ctx.stroke();

      ctx.beginPath();
      ctx.globalAlpha = 0.88;
      ctx.lineWidth = 1.5;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, Math.PI * 2);
      ctx.stroke();

      for (const nd of o.nodes) {
        const ang = t * (0.95 + i * 0.25) * speed + nd.ph;
        const nx = Math.cos(ang) * o.rx;
        const ny = Math.sin(ang) * o.ry;
        ctx.globalAlpha = 0.35;
        ctx.fillStyle = o.color;
        ctx.beginPath();
        ctx.arc(nx, ny, nd.sz * 2.1, 0, Math.PI * 2);
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(nx, ny, nd.sz * 0.62, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    });

    if (this._spriteHexE) {
      const ew = this._spriteHexE.width * pulse;
      const eh = this._spriteHexE.height * pulse;
      ctx.drawImage(this._spriteHexE, cx - ew * 0.5, cy - eh * 0.5, ew, eh);
    }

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
      ctx.fillRect(x - p.size * 0.5, y - p.size * 0.5, p.size * 1.6, p.size * 1.6);
    }
    ctx.restore();
  }

  _renderSingleFrame() {
    if (state.activePage !== "dashboard" || this.w <= 0 || this.h <= 0) return;
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.w, this.h);

    const stageEl = document.getElementById("dash-main-stage");
    const stageW = stageEl && stageEl.clientWidth > 200 ? stageEl.clientWidth : this.w;
    const stageLeft = stageEl ? stageEl.offsetLeft : 0;
    const cx = stageLeft + stageW * 0.5;
    const orbR = Math.max(60, Math.min(stageW * 0.245, this.h * 0.19));
    const cy = this.h * 0.445;
    const pedestalY = cy + orbR * 1.38;
    const isListening = state.mode === "listening";
    const boost = isListening || state.mode === "processing" ? 1 : 0;

    this._rebuildSprites(orbR);
    this._rebuildCachedGradients(cx, cy, orbR);

    this._drawEnergyRibbons(ctx, cx, cy, this.w, this.h, this.t);
    this._drawParticles(ctx, this.w, this.h, this.t);
    this._drawPedestal(ctx, cx, pedestalY, orbR, this.t, boost, isListening);
    this._drawOrb(ctx, cx, cy, orbR, this.t, state.mode);
  }

  _loop(ts = 0) {
    if (!this._shouldAnimate()) {
      this._rafId = null;
      return;
    }
    this._rafId = requestAnimationFrame((nextTs) => this._loop(nextTs));
    // Khóa nhịp mượt chuẩn 60 FPS (15.0ms để màn 60Hz chạy đủ 60 FPS và màn 120/144Hz không lãng phí GPU)
    if (ts && this._lastFrameTs && (ts - this._lastFrameTs) < 15.0) {
      return;
    }
    const dt = this._lastFrameTs ? Math.min(0.05, (ts - this._lastFrameTs) / 1000) : 0.0166;
    this._lastFrameTs = ts;
    this.t += dt;
    this._renderSingleFrame();
  }
}

/* ============================================================
 * 2. WAVEFORM BARS BUILDER
 * ============================================================ */
const WAVE_BASE_HEIGHTS = [3, 3, 4, 6, 9, 13, 19, 27, 36, 25, 32, 22, 16, 24, 15, 10, 7, 4];

function buildWaveformBars() {
  const left = document.getElementById("wave-left");
  const right = document.getElementById("wave-right");
  if (!left || !right) return;
  left.innerHTML = "";
  right.innerHTML = "";
  WAVE_BASE_HEIGHTS.forEach((h, i) => {
    const b1 = document.createElement("div");
    b1.className = "wave-bar";
    b1.dataset.baseH = String(h);
    b1.style.height = `${h}px`;
    b1.style.opacity = String(0.45 + (i / WAVE_BASE_HEIGHTS.length) * 0.55);
    b1.style.animationDelay = `${(i * 0.05).toFixed(2)}s`;
    left.appendChild(b1);

    const revIdx = WAVE_BASE_HEIGHTS.length - 1 - i;
    const h2 = WAVE_BASE_HEIGHTS[revIdx];
    const b2 = document.createElement("div");
    b2.className = "wave-bar";
    b2.dataset.baseH = String(h2);
    b2.style.height = `${h2}px`;
    b2.style.opacity = String(0.45 + (revIdx / WAVE_BASE_HEIGHTS.length) * 0.55);
    b2.style.animationDelay = `${(i * 0.055).toFixed(2)}s`;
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

function openSettingsModal(tabId = null) {
  state.settingsOpen = true;
  if (tabId) switchSettingsTab(tabId);
  populateSettingsForm();
  if (orbRenderer) orbRenderer._ensureLoop();
  const overlay = document.getElementById("settings-modal-overlay");
  if (overlay) {
    overlay.classList.add("open");
    overlay.setAttribute("aria-hidden", "false");
  }
}

function closeSettingsModal() {
  if (state.micTesting && api()) {
    api().stop_mic_test();
    state.micTesting = false;
    updateMicTestButtonUI(false);
  }
  state.settingsOpen = false;
  const overlay = document.getElementById("settings-modal-overlay");
  if (overlay) {
    overlay.classList.remove("open");
    overlay.setAttribute("aria-hidden", "true");
  }
  if (orbRenderer) orbRenderer._ensureLoop();
}

const SETTINGS_TAB_TITLES = {
  profile: "Hồ sơ & Ngôn ngữ",
  appearance: "Giao diện & Bảng hiển thị",
  voice: "Đàm thoại, Micro & Thiết bị âm thanh",
  hotkeys: "Phím tắt & Gọi rảnh tay",
  apps: "Phần mềm & Tương tác toàn hệ thống",
  ai: "Bộ não AI & Tiết kiệm API",
  update: "Cập nhật trực tiếp từ GitHub",
};

function switchSettingsTab(tabId) {
  state.activeSettingsTab = tabId;
  document.querySelectorAll(".settings-cat-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.settingsTab === tabId);
  });
  document.querySelectorAll(".settings-pane").forEach((pane) => {
    pane.classList.toggle("active", pane.id === `settings-pane-${tabId}`);
  });
  const titleEl = document.getElementById("settings-modal-title");
  if (titleEl) titleEl.textContent = SETTINGS_TAB_TITLES[tabId] || "Cài đặt";
}

function navigateTo(pageId) {
  if (pageId === "settings") {
    openSettingsModal();
    return;
  }
  if (state.settingsOpen) closeSettingsModal();
  state.activePage = pageId;
  document.querySelectorAll(".page").forEach((el) => {
    el.classList.toggle("active", el.id === `page-${pageId}`);
  });
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === pageId);
  });
  const titles = PAGE_TITLES[state.lang] || PAGE_TITLES.vi;
  document.getElementById("breadcrumb-current").textContent = titles[pageId] || pageId;

  if (orbRenderer) {
    if (pageId === "dashboard") setTimeout(() => { orbRenderer.resize(); orbRenderer._ensureLoop(); }, 50);
    else orbRenderer._ensureLoop();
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
let _activeWebAudioEl = null;

window.eddieStopTtsAudio = function () {
  if (_activeWebAudioEl) {
    try {
      _activeWebAudioEl.pause();
      _activeWebAudioEl.src = "";
    } catch (_) {}
    _activeWebAudioEl = null;
  }
};

window.eddiePlayTtsAudio = async function (payload) {
  if (!payload || !payload.b64) return;
  window.eddieStopTtsAudio();
  try {
    const audio = new Audio(`data:audio/mpeg;base64,${payload.b64}`);
    _activeWebAudioEl = audio;
    const targetName = (payload.device_name || "").toLowerCase();
    if (targetName && typeof audio.setSinkId === "function" && navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {
      const devs = await navigator.mediaDevices.enumerateDevices();
      const match = devs.find(
        (d) => d.kind === "audiooutput" && d.label && (d.label.toLowerCase().includes(targetName) || targetName.includes(d.label.toLowerCase()))
      );
      if (match && match.deviceId) {
        await audio.setSinkId(match.deviceId);
      }
    }
    await audio.play();
  } catch (err) {
    console.warn("WebView TTS output fallback:", err);
  }
};

window.eddieOnAudioLevel = function (level) {
  state.liveAudioLevel = Math.max(0, Math.min(1, Number(level) || 0));
  const bars = document.querySelectorAll("#wave-left .wave-bar, #wave-right .wave-bar");
  bars.forEach((bar) => {
    const baseH = parseFloat(bar.dataset.baseH || "10");
    if (state.mode === "listening") {
      const jitter = 0.72 + Math.random() * 0.56;
      const dynH = Math.max(3, Math.min(46, Math.round(baseH * (0.55 + state.liveAudioLevel * 1.95 * jitter))));
      bar.style.height = `${dynH}px`;
    } else {
      bar.style.height = `${baseH}px`;
    }
  });
};

function updateMicTestButtonUI(running) {
  const btn = document.getElementById("btn-mic-test-toggle");
  const statusEl = document.getElementById("mic-test-status-text");
  if (!btn) return;
  if (running) {
    btn.textContent = "Dừng kiểm tra Mic";
    btn.className = "btn btn-danger";
    if (statusEl) statusEl.textContent = "Đang thu âm kiểm tra... Hãy nói thử bình thường (đạt qua vạch trắng là nhận giọng tốt).";
  } else {
    btn.textContent = "Bắt đầu kiểm tra Mic";
    btn.className = "btn btn-primary";
    if (statusEl) statusEl.textContent = 'Bấm "Bắt đầu kiểm tra Mic" và nói thử ở khoảng cách ngồi bình thường.';
    const fill = document.getElementById("mic-meter-fill");
    const rmsTxt = document.getElementById("mic-test-rms-text");
    if (fill) fill.style.width = "0%";
    if (rmsTxt) rmsTxt.textContent = "0%";
  }
}

window.eddieOnMicTestLevel = function (data) {
  if (!data) return;
  if (data.error) {
    const statusEl = document.getElementById("mic-test-status-text");
    if (statusEl) statusEl.textContent = data.error;
    state.micTesting = false;
    updateMicTestButtonUI(false);
    return;
  }
  if (data.stopped) {
    state.micTesting = false;
    updateMicTestButtonUI(false);
    return;
  }
  const fill = document.getElementById("mic-meter-fill");
  const thresh = document.getElementById("mic-meter-threshold");
  const rmsTxt = document.getElementById("mic-test-rms-text");
  const statusEl = document.getElementById("mic-test-status-text");
  const pct = Math.max(0, Math.min(100, Number(data.level || 0)));
  if (fill) fill.style.width = `${pct}%`;
  if (thresh && data.threshold_level !== undefined) {
    thresh.style.left = `${Math.max(4, Math.min(96, Number(data.threshold_level)))}%`;
  }
  if (rmsTxt) rmsTxt.textContent = `${pct}% (RMS: ${data.rms || 0})`;
  if (statusEl) {
    statusEl.textContent = data.triggered
      ? "✓ Micro đã bắt rõ giọng nói của bạn!"
      : "Đang nghe nền yên tĩnh... (nói thử hoặc kéo thanh Gain Boost cao hơn)";
  }
};

window.eddieOnStatus = function (payload) {
  state.mode = payload.mode || "idle";
  const deck = document.getElementById("mic-deck");
  const micBtn = document.getElementById("btn-orb-mic");
  const barMicBtn = document.getElementById("btn-bar-mic");
  const cancelBtn = document.getElementById("btn-orb-cancel");
  const voiceTxt = document.getElementById("voice-status-text");
  const sysDot = document.getElementById("sys-dot");
  const sysState = document.getElementById("sys-state-text");

  const isListening = state.mode === "listening";
  const isBusy = state.mode === "processing";

  if (deck) deck.classList.toggle("listening", isListening || state.mode === "speaking");
  if (micBtn) micBtn.classList.toggle("listening", isListening);
  if (barMicBtn) barMicBtn.classList.toggle("listening", isListening);
  if (cancelBtn) cancelBtn.classList.toggle("visible", isListening);
  if (voiceTxt) voiceTxt.classList.toggle("listening", isListening);
  if (sysDot) sysDot.classList.toggle("busy", isListening || isBusy);

  if (!isListening) {
    window.eddieOnAudioLevel(0);
  }
  if (payload.voice_text && voiceTxt) {
    voiceTxt.textContent = payload.voice_text;
  }
  if (payload.sys_text && sysState) {
    sysState.textContent = payload.sys_text;
  }
  if (orbRenderer) orbRenderer._ensureLoop();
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
  answer_height: 235,
  system_height: 148,
  quick_actions_height: 124,
  recent_height: 124,
};

function getEffectivePanels(cfg) {
  return { ...DEFAULT_DASH_PANELS, ...((cfg && cfg.dashboard_panels) || {}) };
}

function getEffectiveLayout(cfg) {
  const raw = (cfg && cfg.dashboard_layout) || {};
  const syncedW = Number(
    raw.right_column_width ||
      raw.answer_width ||
      raw.system_width ||
      DEFAULT_DASH_LAYOUT.right_column_width
  );
  return {
    ...DEFAULT_DASH_LAYOUT,
    ...raw,
    right_column_width: Math.max(240, Math.min(660, syncedW)),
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
  const heightKeys = {
    answer: "answer_height",
    system: "system_height",
    quick_actions: "quick_actions_height",
    recent: "recent_height",
  };

  let visibleCount = 0;
  Object.entries(mapEls).forEach(([k, el]) => {
    if (!el) return;
    const isShown = Boolean(panels[k]);
    el.classList.toggle("hidden-panel", !isShown);
    if (isShown) {
      visibleCount += 1;
      el.style.width = "100%";
      const h = Number(layout[heightKeys[k]] || DEFAULT_DASH_LAYOUT[heightKeys[k]]);
      el.style.height = `${h}px`;
    }
  });

  const rightCol = document.getElementById("dash-right-column");
  const colResizer = document.getElementById("col-resize-handle");
  const anyVisible = visibleCount > 0;
  if (rightCol) {
    rightCol.classList.toggle("hidden-panel", !anyVisible);
    if (anyVisible) {
      rightCol.style.width = `${layout.right_column_width}px`;
    }
  }
  if (colResizer) {
    colResizer.classList.toggle("hidden-panel", !anyVisible);
  }

  renderQuickActionsCard(cfg);
  if (orbRenderer) {
    setTimeout(() => orbRenderer.resize(), 30);
  }
}

function syncLayoutSlidersUI(layout) {
  const pairs = [
    ["set-col-width", "val-col-width", layout.right_column_width],
    ["set-h-answer", "val-h-answer", layout.answer_height],
    ["set-h-system", "val-h-system", layout.system_height],
    ["set-h-quick", "val-h-quick", layout.quick_actions_height],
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
  const rightCol = document.getElementById("dash-right-column");
  const bindSyncedWidthDrag = (handleEl) => {
    if (!handleEl || !rightCol) return;
    handleEl.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const startX = e.clientX;
      const startW = rightCol.getBoundingClientRect().width;
      handleEl.classList.add("dragging");
      document.body.style.cursor = "ew-resize";

      let resizeRaf = null;
      const onMove = (ev) => {
        const dx = startX - ev.clientX;
        const maxW = Math.min(660, Math.floor(window.innerWidth * 0.52));
        const newW = Math.max(240, Math.min(maxW, Math.round(startW + dx)));
        rightCol.style.width = `${newW}px`;
        if (!state.config.dashboard_layout) state.config.dashboard_layout = { ...DEFAULT_DASH_LAYOUT };
        state.config.dashboard_layout.right_column_width = newW;
        const badge = document.getElementById("val-col-width");
        const slider = document.getElementById("set-col-width");
        if (badge) badge.textContent = `${newW} px`;
        if (slider) slider.value = String(newW);
        if (!resizeRaf && orbRenderer) {
          resizeRaf = requestAnimationFrame(() => {
            resizeRaf = null;
            orbRenderer.resize();
          });
        }
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        handleEl.classList.remove("dragging");
        document.body.style.cursor = "";
        if (orbRenderer) orbRenderer.resize();
        if (api() && state.config.dashboard_layout) {
          api().save_dashboard_layout(state.config.dashboard_layout);
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  };

  bindSyncedWidthDrag(document.getElementById("col-resize-handle"));
  document.querySelectorAll(".panel-resize-left").forEach((handle) => bindSyncedWidthDrag(handle));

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

  // Populate Audio Input & Output Device dropdowns (Discord-style)
  populateAudioDeviceSelects(state.audioDevices, c.audio_input_device || "", c.audio_output_device || "");

  const gainVal = Number(c.mic_gain_percent !== undefined ? c.mic_gain_percent : 180);
  const gainEl = document.getElementById("set-mic-gain");
  const gainBadge = document.getElementById("val-mic-gain");
  if (gainEl) gainEl.value = String(gainVal);
  if (gainBadge) gainBadge.textContent = `${gainVal}%`;

  const autoSens = Boolean(c.mic_auto_sensitivity !== undefined ? c.mic_auto_sensitivity : true);
  const autoSensEl = document.getElementById("set-mic-auto-sens");
  if (autoSensEl) autoSensEl.checked = autoSens;
  const threshVal = Number(c.mic_manual_threshold !== undefined ? c.mic_manual_threshold : 42);
  const threshEl = document.getElementById("set-mic-thresh");
  const threshBadge = document.getElementById("val-mic-thresh");
  if (threshEl) threshEl.value = String(threshVal);
  if (threshBadge) threshBadge.textContent = String(threshVal);
  const manualRow = document.getElementById("manual-thresh-row");
  if (manualRow) manualRow.style.opacity = autoSens ? "0.45" : "1";

  const chimeEl = document.getElementById("set-sound-chime");
  if (chimeEl) chimeEl.checked = Boolean(c.sound_chime_enabled !== undefined ? c.sound_chime_enabled : true);

  const wakeModeEl = document.getElementById("set-wake-mode");
  if (wakeModeEl) wakeModeEl.value = c.wake_activation_mode || "two_step";
}

function populateAudioDeviceSelects(devObj, selectedIn, selectedOut) {
  const inSel = document.getElementById("set-audio-input");
  const outSel = document.getElementById("set-audio-output");
  if (!inSel || !outSel) return;
  const ins = (devObj && devObj.inputs) || [{ name: "Mặc định hệ thống (Default)", value: "" }];
  const outs = (devObj && devObj.outputs) || [{ name: "Mặc định hệ thống (Default)", value: "" }];

  inSel.innerHTML = "";
  ins.forEach((d) => {
    const opt = document.createElement("option");
    opt.value = d.value || "";
    opt.textContent = d.name;
    inSel.appendChild(opt);
  });
  inSel.value = selectedIn || "";

  outSel.innerHTML = "";
  outs.forEach((d) => {
    const opt = document.createElement("option");
    opt.value = d.value || "";
    opt.textContent = d.name;
    outSel.appendChild(opt);
  });
  outSel.value = selectedOut || "";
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
    ["set-col-width", "val-col-width", "right_column_width"],
    ["set-h-answer", "val-h-answer", "answer_height"],
    ["set-h-system", "val-h-system", "system_height"],
    ["set-h-quick", "val-h-quick", "quick_actions_height"],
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
      right_column_width: 300,
      answer_height: 185,
      system_height: 132,
      quick_actions_height: 105,
      recent_height: 105,
    })
  );
  document.getElementById("btn-layout-standard").addEventListener("click", () =>
    applyPreset({ ...DEFAULT_DASH_LAYOUT })
  );
  document.getElementById("btn-layout-wide").addEventListener("click", () =>
    applyPreset({
      right_column_width: 450,
      answer_height: 300,
      system_height: 168,
      quick_actions_height: 145,
      recent_height: 155,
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
      mic_gain_percent: parseInt(document.getElementById("set-mic-gain").value, 10) || 180,
      mic_auto_sensitivity: document.getElementById("set-mic-auto-sens").checked,
      mic_manual_threshold: parseInt(document.getElementById("set-mic-thresh").value, 10) || 42,
      audio_input_device: document.getElementById("set-audio-input").value,
      audio_output_device: document.getElementById("set-audio-output").value,
      sound_chime_enabled: document.getElementById("set-sound-chime").checked,
      wake_activation_mode: document.getElementById("set-wake-mode").value,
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
        right_column_width: parseInt(document.getElementById("set-col-width").value, 10) || 360,
        answer_height: parseInt(document.getElementById("set-h-answer").value, 10) || 235,
        system_height: parseInt(document.getElementById("set-h-system").value, 10) || 148,
        quick_actions_height: parseInt(document.getElementById("set-h-quick").value, 10) || 124,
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

  // Discord-style Settings Modal category switching & close controls
  document.querySelectorAll(".settings-cat-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchSettingsTab(btn.dataset.settingsTab));
  });
  document.getElementById("btn-close-settings").addEventListener("click", closeSettingsModal);
  document.getElementById("btn-cancel-settings").addEventListener("click", closeSettingsModal);
  document.getElementById("settings-modal-overlay").addEventListener("click", (e) => {
    if (e.target && e.target.id === "settings-modal-overlay") closeSettingsModal();
  });

  // Live audio device preview & refresh in Settings -> Đàm thoại & Mic
  const pushLiveAudioPreview = () => {
    if (!api()) return;
    api().live_update_audio_preview({
      audio_input_device: document.getElementById("set-audio-input").value,
      audio_output_device: document.getElementById("set-audio-output").value,
      mic_sensitivity: document.getElementById("set-mic-sens").value,
      mic_auto_gain: document.getElementById("set-mic-agc").checked,
      mic_gain_percent: parseInt(document.getElementById("set-mic-gain").value, 10) || 180,
      mic_auto_sensitivity: document.getElementById("set-mic-auto-sens").checked,
      mic_manual_threshold: parseInt(document.getElementById("set-mic-thresh").value, 10) || 42,
      sound_chime_enabled: document.getElementById("set-sound-chime").checked,
    });
  };

  document.getElementById("btn-refresh-audio-devices").addEventListener("click", async () => {
    if (!api()) return;
    const devs = await api().get_audio_devices();
    state.audioDevices = devs || { inputs: [], outputs: [] };
    populateAudioDeviceSelects(
      state.audioDevices,
      document.getElementById("set-audio-input").value,
      document.getElementById("set-audio-output").value
    );
  });

  document.getElementById("set-audio-input").addEventListener("change", () => {
    pushLiveAudioPreview();
    if (state.micTesting && api()) {
      api().start_mic_test(document.getElementById("chk-mic-loopback").checked);
    }
  });

  document.getElementById("set-audio-output").addEventListener("change", () => {
    pushLiveAudioPreview();
    if (state.micTesting && api()) {
      api().start_mic_test(document.getElementById("chk-mic-loopback").checked);
    }
  });

  document.getElementById("set-mic-gain").addEventListener("input", (e) => {
    const v = parseInt(e.target.value, 10);
    document.getElementById("val-mic-gain").textContent = `${v}%`;
    pushLiveAudioPreview();
  });

  document.getElementById("set-mic-thresh").addEventListener("input", (e) => {
    const v = parseInt(e.target.value, 10);
    document.getElementById("val-mic-thresh").textContent = String(v);
    pushLiveAudioPreview();
  });

  document.getElementById("set-mic-auto-sens").addEventListener("change", (e) => {
    const manualRow = document.getElementById("manual-thresh-row");
    if (manualRow) manualRow.style.opacity = e.target.checked ? "0.45" : "1";
    pushLiveAudioPreview();
  });

  document.getElementById("set-mic-sens").addEventListener("change", pushLiveAudioPreview);
  document.getElementById("set-sound-chime").addEventListener("change", pushLiveAudioPreview);

  document.getElementById("btn-test-chime").addEventListener("click", () => {
    pushLiveAudioPreview();
    if (api()) api().test_chime();
  });

  document.getElementById("btn-mic-test-toggle").addEventListener("click", async () => {
    if (!api()) return;
    if (state.micTesting) {
      await api().stop_mic_test();
      state.micTesting = false;
      updateMicTestButtonUI(false);
    } else {
      pushLiveAudioPreview();
      const loopback = document.getElementById("chk-mic-loopback").checked;
      const ok = await api().start_mic_test(loopback);
      state.micTesting = Boolean(ok);
      updateMicTestButtonUI(state.micTesting);
    }
  });

  // Escape key closes Settings sub-window OR cancels live mic recording
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (state.settingsOpen) {
        closeSettingsModal();
      } else if (state.mode === "listening" && api()) {
        api().cancel_mic();
      }
    }
  });
}

async function hydrateFromPython() {
  if (!api()) return;
  try {
    const boot = await api().get_initial_state();
    state.version = boot.version || "26.12.18.17.01";
    state.voices = boot.voices || [];
    state.audioDevices = boot.audio_devices || { inputs: [], outputs: [] };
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
