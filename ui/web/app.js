/* EDDIE AI — Desktop Dashboard Controller v7.0.0
 * Manages: Reactive UI State, Smooth Collapsible Sidebar, Animated 3D Holographic Orb Canvas,
 * Live Waveform Equalizer, Python PyWebView Bridge, and All 6 Application Pages.
 */

const state = {
  version: "26.12.19.11.01",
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
  hydrated: false,
  audioDevicesLoaded: false,
  userTouchedGeminiKey: false,
  userTouchedOpenAIKey: false,
  history: [],
  chatMessages: [],
  openWindows: [],
  installedApps: [],
};

const DEFAULT_WAKE_WORDS = ["eddie", "eddy", "edi", "edie", "addy", "eddi", "ê đi", "ét đi", "e đi", "ế đi", "ít đi", "y đi", "ây đi", "hey eddie", "hey eddy", "hey trợ lý"];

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
  /* Tối ưu WebView2 Phương án 1 (Offscreen Pre-rendering):
   * - Toàn bộ lớp tĩnh có shadowBlur (hào quang, thân kính cầu, logo chữ 'e' liền khối, viền neon,
   *   bệ 7 vòng Holographic, vạch HUD, specular flare, bokeh sprite) được vẽ 1 LẦN duy nhất ra canvas đệm.
   * - Vòng lặp 60 FPS KHÔNG GỌI ctx.shadowBlur -> hạ mạnh CPU/GPU của WebView2 GPU Process!
   * - Phân tách đúng 5 lớp chiều sâu 3D: dải sóng lụa sau -> nửa sau vòng quỹ đạo -> địa cầu lục địa & logo -> nửa trước vòng quỹ đạo & hạt sáng.
   */
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d", { alpha: true });
    this.t = 0;
    this.isVisible = true;
    this._lastFrameTs = 0;
    this._rafId = null;
    this.particles = [];
    this.globeDots = [];
    this.trailSparks = [];
    this.pedestalSparks = [];
    this._smoothAudioLevel = 0;
    this._waveBars = [];

    // Offscreen sprite caches
    this._cacheKey = "";
    this._glowSprites = {};
    this._pedestalCanvas = null;
    this._orbIdleBack = null;
    this._orbListenBack = null;
    this._orbFrontCanvas = null;
    this._ribbonGrads = [];

    this._initGeometry();
    this._initGlowSprites();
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

  static _makeOffscreen(w, h) {
    const c = document.createElement("canvas");
    c.width = Math.max(2, Math.ceil(w));
    c.height = Math.max(2, Math.ceil(h));
    return c;
  }

  _initGlowSprites() {
    // 4 tiny pre-rendered radial glow sprites so sparks/nodes/stars need ZERO shadowBlur at 60 FPS!
    const defs = {
      cyan: ["rgba(255,255,255,1)", "rgba(0,229,255,0.72)", "rgba(0,229,255,0)"],
      violet: ["rgba(255,255,255,1)", "rgba(217,70,239,0.72)", "rgba(168,85,247,0)"],
      blue: ["rgba(255,255,255,0.95)", "rgba(96,165,250,0.68)", "rgba(59,130,246,0)"],
      emerald: ["rgba(255,255,255,1)", "rgba(52,211,153,0.72)", "rgba(16,185,129,0)"],
    };
    Object.keys(defs).forEach((k) => {
      const sz = 32;
      const c = HolographicOrbRenderer._makeOffscreen(sz, sz);
      const ctx = c.getContext("2d");
      const g = ctx.createRadialGradient(sz / 2, sz / 2, 0.5, sz / 2, sz / 2, sz / 2);
      g.addColorStop(0, defs[k][0]);
      g.addColorStop(0.32, defs[k][1]);
      g.addColorStop(1, defs[k][2]);
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, sz, sz);
      this._glowSprites[k] = c;
    });
  }

  static _isLandPoint(latDeg, lonDeg) {
    const blobs = [
      [48, -105, 24, 30], [34, -95, 16, 20], [62, -135, 12, 22], [22, -100, 9, 10],
      [-10, -58, 22, 16], [-34, -64, 18, 9],
      [51, 15, 13, 22], [62, 20, 9, 15],
      [12, 16, 20, 22], [-14, 24, 18, 13],
      [56, 86, 18, 46], [35, 98, 18, 32], [22, 78, 12, 13], [16, 105, 10, 12], [38, 138, 8, 8],
      [-25, 134, 12, 18], [73, -42, 8, 16],
    ];
    for (let i = 0; i < blobs.length; i++) {
      const b = blobs[i];
      const dlat = (latDeg - b[0]) / b[2];
      const dlon = (lonDeg - b[1]) / b[3];
      if (dlat * dlat + dlon * dlon <= 1.0) return true;
    }
    return false;
  }

  _initGeometry() {
    // 540 Fibonacci points highlighting recognizable digital continents
    const N = 540;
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
        x, y: -y, z, land: isLand,
        color: isLand ? (i % 5 === 0 ? "#ffffff" : "#87f8ff") : (i % 2 === 0 ? "#38bdf8" : "#c084fc"),
      });
    }

    for (let i = 0; i < 42; i++) {
      this.particles.push({
        x: Math.random(),
        y: Math.random(),
        size: 3.5 + Math.random() * 5.0,
        speed: 0.00022 + Math.random() * 0.00046,
        phase: Math.random() * Math.PI * 2,
        sprite: i % 3 === 0 ? "violet" : (i % 2 === 0 ? "cyan" : "blue"),
      });
    }

    for (let i = 0; i < 20; i++) {
      this.trailSparks.push({
        u: Math.random(),
        speed: 0.062 + Math.random() * 0.08,
        ribbonIdx: i % 4,
        size: 6.5 + Math.random() * 6.5,
      });
    }

    for (let i = 0; i < 24; i++) {
      this.pedestalSparks.push({
        angle: (Math.PI * 2 * i) / 24 + Math.random() * 0.25,
        ringMul: 0.86 + (i % 5) * 0.35,
        speed: (i % 2 === 0 ? 1 : -1) * (0.14 + Math.random() * 0.2),
        size: 5.0 + (i % 3) * 2.5,
        phase: Math.random() * Math.PI * 2,
      });
    }
  }

  _buildOrbBackSprite(R, isListening) {
    const pad = Math.ceil(R * 1.15);
    const sz = Math.ceil((R + pad) * 2);
    const c = HolographicOrbRenderer._makeOffscreen(sz, sz);
    const ctx = c.getContext("2d");
    const cx = sz / 2;
    const cy = sz / 2;

    // 1. Rich dual-tone atmospheric outer halo (rendered ONCE, zero runtime blur!)
    const halo = ctx.createRadialGradient(cx, cy, R * 0.25, cx, cy, R * 2.02);
    if (isListening) {
      halo.addColorStop(0.0, "rgba(52, 211, 153, 0.48)");
      halo.addColorStop(0.36, "rgba(0, 229, 255, 0.32)");
      halo.addColorStop(0.68, "rgba(139, 92, 246, 0.16)");
      halo.addColorStop(1.0, "rgba(1, 3, 10, 0)");
    } else {
      halo.addColorStop(0.0, "rgba(0, 215, 255, 0.46)");
      halo.addColorStop(0.34, "rgba(29, 102, 232, 0.28)");
      halo.addColorStop(0.66, "rgba(168, 85, 247, 0.19)");
      halo.addColorStop(1.0, "rgba(1, 3, 10, 0)");
    }
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 2.02, 0, Math.PI * 2);
    ctx.fill();

    // 2. Translucent 3D cosmic glass sphere body
    const bodyGrad = ctx.createRadialGradient(cx - R * 0.28, cy - R * 0.32, R * 0.05, cx, cy, R);
    bodyGrad.addColorStop(0.0, "rgba(210, 248, 255, 0.46)");
    bodyGrad.addColorStop(0.30, "rgba(14, 155, 233, 0.32)");
    bodyGrad.addColorStop(0.64, "rgba(67, 56, 202, 0.34)");
    bodyGrad.addColorStop(0.88, "rgba(168, 85, 247, 0.42)");
    bodyGrad.addColorStop(1.0, "rgba(0, 229, 255, 0.72)");
    ctx.fillStyle = bodyGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.fill();

    // 3. Soft internal continent glow washes & crisp curved wireframe clipped inside sphere
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R * 0.985, 0, Math.PI * 2);
    ctx.clip();

    // Soft bright cyan highlight upper-right (gives 3D planetary lighting from image_4bee40.png)
    const topCyan = ctx.createRadialGradient(cx + R * 0.32, cy - R * 0.36, 2, cx + R * 0.26, cy - R * 0.28, R * 0.95);
    topCyan.addColorStop(0, "rgba(135, 248, 255, 0.42)");
    topCyan.addColorStop(0.55, "rgba(14, 165, 233, 0.14)");
    topCyan.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = topCyan;
    ctx.fillRect(cx - R, cy - R, R * 2, R * 2);

    // Subtle neon violet-magenta inner rim glow lower-left
    const botPink = ctx.createRadialGradient(cx - R * 0.62, cy + R * 0.62, 2, cx - R * 0.50, cy + R * 0.52, R * 0.9);
    botPink.addColorStop(0, "rgba(232, 121, 249, 0.48)");
    botPink.addColorStop(0.55, "rgba(139, 92, 246, 0.16)");
    botPink.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = botPink;
    ctx.fillRect(cx - R, cy - R, R * 2, R * 2);

    // Clean internal latitude/longitude grid shells
    ctx.strokeStyle = "rgba(165, 243, 252, 0.24)";
    ctx.lineWidth = 1.0;
    for (let m = -2; m <= 2; m++) {
      ctx.beginPath();
      ctx.ellipse(cx, cy + m * R * 0.31, R * Math.cos(m * 0.33), R * 0.135, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    for (let l = 0; l < 4; l++) {
      const ang = (Math.PI / 4) * l;
      ctx.beginPath();
      ctx.ellipse(cx, cy, Math.max(4, Math.abs(Math.cos(ang)) * R), R, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.restore();

    return { canvas: c, half: sz / 2 };
  }

  _drawSeamlessHexE(ctx, cx, cy, scaleR) {
    /* Biểu tượng lục giác chữ 'e' khối 3D liền mạch giống 100% ảnh mẫu image_4bee40.png
     * (đồng nhất hình học với assets/icons/eddie.png & SVG logo góc trên thanh bên).
     */
    const P = (nx, ny) => [cx + nx * scaleR, cy + ny * scaleR];
    const poly = (pts, fillStyle, strokeStyle, lw = 1.3) => {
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

    const pTopL  = [P(0.0, -0.86),  P(-0.75, -0.43), P(-0.46, -0.26), P(0.0, -0.52)];
    const pTopR  = [P(0.0, -0.86),  P(0.75, -0.43),  P(0.46, -0.26),  P(0.0, -0.52)];
    const pSpine = [P(-0.75, -0.43), P(-0.46, -0.26), P(-0.46, 0.26), P(-0.75, 0.43)];
    const pBarT  = [P(-0.46, 0.04), P(0.46, -0.26),  P(0.75, -0.43),  P(0.75, -0.14), P(-0.22, 0.20)];
    const pBarS  = [P(-0.46, 0.04), P(-0.22, 0.20),  P(0.75, -0.14),  P(0.75, 0.01),  P(-0.46, 0.28)];
    const pBotL  = [P(-0.75, 0.43), P(-0.46, 0.26),  P(0.0, 0.52),    P(0.0, 0.86)];
    const pBotR  = [P(0.0, 0.86),   P(0.0, 0.52),    P(0.46, 0.26),   P(0.75, 0.12),  P(0.75, 0.43)];

    ctx.save();
    ctx.lineJoin = "round";
    ctx.shadowBlur = 24;
    ctx.shadowColor = "#00e5ff";

    // Subtle dark-glass core cavity behind 'e'
    const cavity = [P(0, -0.52), P(0.46, -0.26), P(0.46, 0.26), P(0, 0.52), P(-0.46, 0.26), P(-0.46, -0.26)];
    poly(cavity, "rgba(4, 14, 42, 0.46)", null);

    const gSpine = ctx.createLinearGradient(...P(-0.75, -0.43), ...P(-0.46, 0.43));
    gSpine.addColorStop(0, "#38bdf8");
    gSpine.addColorStop(0.55, "#4f46e5");
    gSpine.addColorStop(1, "#a855f7");
    poly(pSpine, gSpine, "rgba(207, 250, 254, 0.88)", 1.2);

    const gBotL = ctx.createLinearGradient(...P(-0.75, 0.43), ...P(0, 0.86));
    gBotL.addColorStop(0, "#c084fc");
    gBotL.addColorStop(0.6, "#8b5cf6");
    gBotL.addColorStop(1, "#6157cc");
    ctx.shadowColor = "#c084fc";
    poly(pBotL, gBotL, "rgba(243, 232, 255, 0.92)", 1.3);

    const gBotR = ctx.createLinearGradient(...P(0, 0.86), ...P(0.75, 0.12));
    gBotR.addColorStop(0, "#3b82f6");
    gBotR.addColorStop(0.6, "#0ea5e9");
    gBotR.addColorStop(1, "#67e8f9");
    ctx.shadowColor = "#22d3ee";
    poly(pBotR, gBotR, "rgba(207, 250, 254, 0.92)", 1.3);

    const gTopR = ctx.createLinearGradient(...P(0, -0.86), ...P(0.75, -0.43));
    gTopR.addColorStop(0, "#87f8ff");
    gTopR.addColorStop(1, "#0284c7");
    poly(pTopR, gTopR, "rgba(224, 248, 255, 0.92)", 1.3);

    const gBarS = ctx.createLinearGradient(...P(-0.46, 0.28), ...P(0.75, -0.14));
    gBarS.addColorStop(0, "#2563eb");
    gBarS.addColorStop(1, "#38bdf8");
    poly(pBarS, gBarS, "rgba(186, 230, 253, 0.85)", 1.1);

    const gTopL = ctx.createLinearGradient(...P(0, -0.86), ...P(-0.75, -0.43));
    gTopL.addColorStop(0, "#f0feff");
    gTopL.addColorStop(0.45, "#87f8ff");
    gTopL.addColorStop(1, "#22d3ee");
    poly(pTopL, gTopL, "#ffffff", 1.5);

    const gBarT = ctx.createLinearGradient(...P(-0.46, 0.04), ...P(0.75, -0.35));
    gBarT.addColorStop(0, "#e4fcff");
    gBarT.addColorStop(0.5, "#ffffff");
    gBarT.addColorStop(1, "#67e8f9");
    ctx.shadowColor = "#67e8f9";
    poly(pBarT, gBarT, "#ffffff", 1.5);

    // Crisp outer top chevron & crossbar specular bevel line
    ctx.beginPath();
    ctx.moveTo(...P(-0.75, -0.43));
    ctx.lineTo(...P(0.0, -0.86));
    ctx.lineTo(...P(0.75, -0.43));
    ctx.strokeStyle = "rgba(255,255,255,0.95)";
    ctx.lineWidth = 1.9;
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(...P(-0.46, 0.04));
    ctx.lineTo(...P(0.75, -0.43));
    ctx.strokeStyle = "rgba(255,255,255,0.92)";
    ctx.lineWidth = 1.6;
    ctx.stroke();

    ctx.restore();
  }

  _buildOrbFrontSprite(R) {
    const pad = Math.ceil(R * 0.45);
    const sz = Math.ceil((R + pad) * 2);
    const c = HolographicOrbRenderer._makeOffscreen(sz, sz);
    const ctx = c.getContext("2d");
    const cx = sz / 2;
    const cy = sz / 2;

    // 1. Pre-rendered seamless 3D hex 'e' logo (baked with neon shadowBlur ONCE!)
    this._drawSeamlessHexE(ctx, cx, cy, R * 0.50);

    // 2. Curved glass specular highlight arc on upper-left of orb dome
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R * 0.94, Math.PI * 1.12, Math.PI * 1.48);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.32)";
    ctx.lineWidth = Math.max(2, R * 0.032);
    ctx.lineCap = "round";
    ctx.stroke();
    ctx.restore();

    // 3. Radiant double neon rim baked once with crisp cyan-blue-magenta glow
    ctx.save();
    const rimGrad = ctx.createLinearGradient(cx - R, cy - R, cx + R, cy + R);
    rimGrad.addColorStop(0.0, "#cffafe");
    rimGrad.addColorStop(0.32, "#00e5ff");
    rimGrad.addColorStop(0.68, "#60a5fa");
    rimGrad.addColorStop(1.0, "#e879f9");
    ctx.strokeStyle = rimGrad;
    ctx.lineWidth = 2.6;
    ctx.shadowBlur = 24;
    ctx.shadowColor = "#00e5ff";
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.stroke();

    // Thin inner ice-white specular rim line
    ctx.shadowBlur = 0;
    ctx.strokeStyle = "rgba(224, 248, 255, 0.52)";
    ctx.lineWidth = 1.0;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 0.982, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    return { canvas: c, half: sz / 2 };
  }

  _buildPedestalSprite(baseR) {
    // Pre-render the ENTIRE 7-ring reference-accurate Holographic Pedestal with glow ONCE!
    const ratio = 0.215;
    const halfW = Math.ceil(baseR * 2.62);
    const halfH = Math.ceil(baseR * 1.45);
    const c = HolographicOrbRenderer._makeOffscreen(halfW * 2, halfH * 2);
    const ctx = c.getContext("2d");
    const cx = halfW;
    const py = Math.ceil(halfH * 1.25);

    ctx.save();
    // 1. Vertical faint holographic projection pillars at outer flanks
    for (const side of [-1, 1]) {
      const px = cx + side * baseR * 1.68;
      const beamH = baseR * 1.32;
      const beam = ctx.createLinearGradient(px, py, px, py - beamH);
      beam.addColorStop(0, side < 0 ? "rgba(0, 229, 255, 0.24)" : "rgba(192, 132, 252, 0.24)");
      beam.addColorStop(0.5, "rgba(56, 189, 248, 0.08)");
      beam.addColorStop(1, "rgba(1, 3, 10, 0)");
      ctx.strokeStyle = beam;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(px, py - beamH);
      ctx.stroke();
    }

    // 2. Floor reflection pools (left cyan-blue + right magenta-purple matching image_4bee40.png)
    const floorGlow = ctx.createRadialGradient(cx, py, 3, cx, py, baseR * 2.48);
    floorGlow.addColorStop(0.0, "rgba(224, 242, 254, 0.86)");
    floorGlow.addColorStop(0.14, "rgba(0, 229, 255, 0.56)");
    floorGlow.addColorStop(0.38, "rgba(37, 99, 235, 0.28)");
    floorGlow.addColorStop(0.65, "rgba(147, 51, 234, 0.18)");
    floorGlow.addColorStop(1.0, "rgba(1, 3, 10, 0)");
    ctx.fillStyle = floorGlow;
    ctx.beginPath();
    ctx.ellipse(cx, py, baseR * 2.48, baseR * 2.48 * ratio * 1.15, 0, 0, Math.PI * 2);
    ctx.fill();

    const rightPurple = ctx.createRadialGradient(cx + baseR * 1.12, py, 4, cx + baseR * 1.12, py, baseR * 1.38);
    rightPurple.addColorStop(0, "rgba(217, 70, 239, 0.30)");
    rightPurple.addColorStop(0.55, "rgba(139, 92, 246, 0.12)");
    rightPurple.addColorStop(1, "rgba(1, 3, 10, 0)");
    ctx.fillStyle = rightPurple;
    ctx.beginPath();
    ctx.ellipse(cx + baseR * 0.90, py, baseR * 1.55, baseR * 0.38, 0, 0, Math.PI * 2);
    ctx.fill();

    // 3. Radial perspective grid lines & 48 outer compass HUD ticks
    ctx.strokeStyle = "rgba(56, 189, 248, 0.14)";
    ctx.lineWidth = 1;
    for (let k = 0; k < 16; k++) {
      const a = (Math.PI * 2 * k) / 16;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * baseR * 0.48, py + Math.sin(a) * baseR * 0.48 * ratio);
      ctx.lineTo(cx + Math.cos(a) * baseR * 2.34, py + Math.sin(a) * baseR * 2.34 * ratio);
      ctx.stroke();
    }

    for (let k = 0; k < 48; k++) {
      const a = (Math.PI * 2 * k) / 48;
      const isMajor = k % 12 === 0;
      const isMid = k % 6 === 0;
      const rIn = isMajor ? 2.10 : isMid ? 2.18 : 2.22;
      const rOut = isMajor ? 2.42 : isMid ? 2.33 : 2.29;
      ctx.strokeStyle = Math.cos(a) > 0.2 ? "rgba(216, 180, 254, 0.46)" : "rgba(103, 232, 249, 0.46)";
      ctx.lineWidth = isMajor ? 1.5 : 1.0;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * baseR * rIn, py + Math.sin(a) * baseR * rIn * ratio);
      ctx.lineTo(cx + Math.cos(a) * baseR * rOut, py + Math.sin(a) * baseR * rOut * ratio);
      ctx.stroke();
    }

    const makeGrad = (rx, cols) => {
      const g = ctx.createLinearGradient(cx - rx, py, cx + rx, py);
      g.addColorStop(0.0, cols[0]);
      g.addColorStop(0.32, cols[1]);
      g.addColorStop(0.68, cols[2]);
      g.addColorStop(1.0, cols[3]);
      return g;
    };

    // 4. 7 concentric luminous rings baked WITH shadowBlur ONCE!
    const rings = [
      { mul: 2.32, lw: 1.2, dash: [8, 9], blur: 10, cols: ["#38bdf8", "#2563eb", "#9333ea", "#e879f9"], alpha: 0.72 },
      { mul: 2.00, lw: 2.4, dash: [], blur: 16, cols: ["#22d3ee", "#3b82f6", "#a855f7", "#f0abfc"], alpha: 0.94 },
      { mul: 1.70, lw: 1.65, dash: [38, 12, 10, 10], blur: 12, cols: ["#67e8f9", "#38bdf8", "#8b5cf6", "#e879f9"], alpha: 0.88 },
      { mul: 1.38, lw: 2.9, dash: [], blur: 20, cols: ["#cffafe", "#00e5ff", "#6366f1", "#e879f9"], alpha: 0.98 },
      { mul: 1.10, lw: 2.1, dash: [28, 10, 14, 10], blur: 14, cols: ["#a5f3fc", "#22d3ee", "#818cf8", "#d946ef"], alpha: 0.94 },
      { mul: 0.81, lw: 2.3, dash: [], blur: 16, cols: ["#e0f2fe", "#00e5ff", "#60a5fa", "#c084fc"], alpha: 0.98 },
      { mul: 0.52, lw: 2.1, dash: [], blur: 16, cols: ["#ffffff", "#a5f3fc", "#67e8f9", "#e0f2fe"], alpha: 1.0 },
    ];
    for (let i = 0; i < rings.length; i++) {
      const r = rings[i];
      const rx = baseR * r.mul;
      const ry = rx * ratio;
      ctx.beginPath();
      ctx.setLineDash(r.dash);
      ctx.globalAlpha = r.alpha;
      ctx.strokeStyle = makeGrad(rx, r.cols);
      ctx.lineWidth = r.lw;
      ctx.shadowBlur = r.blur;
      ctx.shadowColor = r.mul > 1.45 ? "#a855f7" : "#00e5ff";
      ctx.ellipse(cx, py, rx, ry, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    ctx.shadowBlur = 0;

    // 5. Core luminous white-cyan floor reflection disk directly beneath south pole
    const core = ctx.createRadialGradient(cx, py, 1, cx, py, baseR * 0.48);
    core.addColorStop(0.0, "rgba(255,255,255,0.96)");
    core.addColorStop(0.35, "rgba(165,243,252,0.68)");
    core.addColorStop(0.75, "rgba(0,229,255,0.24)");
    core.addColorStop(1.0, "rgba(0,229,255,0)");
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.ellipse(cx, py, baseR * 0.48, baseR * 0.48 * ratio, 0, 0, Math.PI * 2);
    ctx.fill();

    // 6. Specular shoulder flares on left/right rims
    const flares = [
      { x: cx - baseR * 1.38, y: py, col: "#cffafe", rx: 14, ry: 4.5 },
      { x: cx + baseR * 1.38, y: py, col: "#fae8ff", rx: 14, ry: 4.5 },
      { x: cx - baseR * 2.00, y: py, col: "#a5f3fc", rx: 11, ry: 3.5 },
      { x: cx + baseR * 2.00, y: py, col: "#f0abfc", rx: 11, ry: 3.5 },
    ];
    for (let i = 0; i < flares.length; i++) {
      const fl = flares[i];
      const fg = ctx.createRadialGradient(fl.x, fl.y, 0.5, fl.x, fl.y, fl.rx);
      fg.addColorStop(0, "#ffffff");
      fg.addColorStop(0.4, fl.col);
      fg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = fg;
      ctx.beginPath();
      ctx.ellipse(fl.x, fl.y, fl.rx, fl.ry, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    return { canvas: c, cx, py };
  }

  _ensureSprites(orbR) {
    const key = `${Math.round(orbR)}`;
    if (this._cacheKey === key && this._pedestalCanvas && this._orbIdleBack && this._orbFrontCanvas) {
      return;
    }
    this._cacheKey = key;
    const r = Math.max(48, Math.round(orbR));
    this._orbIdleBack = this._buildOrbBackSprite(r, false);
    this._orbListenBack = this._buildOrbBackSprite(r, true);
    this._orbFrontCanvas = this._buildOrbFrontSprite(r);
    this._pedestalCanvas = this._buildPedestalSprite(r);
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

    // Pre-build reusable ribbon gradients for current canvas dimensions
    const cy = this.h * 0.445;
    const ribbonColors = [
      ["rgba(34,211,238,0.14)", "rgba(56,189,248,0.62)", "rgba(168,85,247,0.72)"],
      ["rgba(0,229,255,0.40)", "rgba(224,242,254,0.88)", "rgba(192,132,252,0.80)"],
      ["rgba(56,189,248,0.30)", "rgba(37,99,235,0.58)", "rgba(217,70,239,0.65)"],
      ["rgba(103,232,249,0.26)", "rgba(96,165,250,0.55)", "rgba(168,85,247,0.58)"],
      ["rgba(139,92,246,0.22)", "rgba(56,189,248,0.42)", "rgba(232,121,249,0.50)"],
      ["rgba(34,211,238,0.18)", "rgba(165,243,252,0.48)", "rgba(124,58,237,0.46)"],
    ];
    this._ribbonGrads = ribbonColors.map((cols) => {
      const g = this.ctx.createLinearGradient(0, cy + 80, this.w, cy - 120);
      g.addColorStop(0, cols[0]);
      g.addColorStop(0.45, cols[1]);
      g.addColorStop(1, cols[2]);
      return g;
    });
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

  _ribbonY(nx, cy, t, amp, yOff, phase) {
    return cy + yOff + (0.48 - nx) * 195 + Math.sin(nx * 4.8 + t * 0.72 + phase) * amp;
  }

  _drawEnergyRibbons(ctx, cy, w, t, dt) {
    // NO ctx.shadowBlur at runtime — dual pass (wide translucent aura + crisp thin core) is 10x faster on GPU!
    const strands = [
      { width: 8.0, alpha: 0.28, amp: 44, yOff: 44, phase: 0.0 },
      { width: 1.5, alpha: 0.92, amp: 44, yOff: 42, phase: 0.04 },
      { width: 2.6, alpha: 0.72, amp: 54, yOff: 30, phase: 0.55 },
      { width: 1.3, alpha: 0.70, amp: 60, yOff: 20, phase: 1.05 },
      { width: 1.8, alpha: 0.55, amp: 38, yOff: 58, phase: 1.75 },
      { width: 1.0, alpha: 0.52, amp: 49, yOff: 50, phase: 2.25 },
    ];
    for (let i = 0; i < strands.length; i++) {
      const s = strands[i];
      ctx.beginPath();
      ctx.globalAlpha = s.alpha;
      ctx.strokeStyle = this._ribbonGrads[i] || "#38bdf8";
      ctx.lineWidth = s.width;
      for (let x = 0; x <= w; x += 22) {
        const y = this._ribbonY(x / w, cy, t, s.amp, s.yOff, s.phase);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;

    for (let i = 0; i < this.trailSparks.length; i++) {
      const sp = this.trailSparks[i];
      sp.u = (sp.u + sp.speed * dt) % 1.0;
      const st = strands[sp.ribbonIdx];
      const sx = sp.u * w;
      const sy = this._ribbonY(sp.u, cy, t, st.amp, st.yOff, st.phase);
      const spr = this._glowSprites[sp.u > 0.58 ? "violet" : "cyan"];
      ctx.drawImage(spr, sx - sp.size / 2, sy - sp.size / 2, sp.size, sp.size);
    }
  }

  _drawParticles(ctx, w, h, t, dt) {
    for (let i = 0; i < this.particles.length; i++) {
      const p = this.particles[i];
      p.y -= p.speed * (dt * 60.0);
      if (p.y < 0) p.y = 1;
      const x = p.x * w + Math.sin(t + p.phase) * 8;
      const y = p.y * h;
      ctx.globalAlpha = 0.32 + 0.58 * (0.5 + 0.5 * Math.sin(t * 2 + p.phase));
      const spr = this._glowSprites[p.sprite];
      ctx.drawImage(spr, x - p.size / 2, y - p.size / 2, p.size, p.size);
    }
    ctx.globalAlpha = 1;
  }

  _drawPedestalDynamic(ctx, cx, py, baseR, t) {
    // 1. Single GPU blit of the entire 7-ring glowing pedestal!
    const ped = this._pedestalCanvas;
    if (ped) {
      ctx.drawImage(ped.canvas, cx - ped.cx, py - ped.py);
    }

    const ratio = 0.215;
    // 2. 4 rotating glowing tech arcs (fast dual-stroke without shadowBlur!)
    const arcs = [
      { mul: 1.38, start: -0.25 + t * 0.28, span: 0.72, lw: 3.2, col: "#f0abfc", glowCol: "rgba(232,121,249,0.32)" },
      { mul: 1.38, start: Math.PI - 0.35 + t * 0.28, span: 0.85, lw: 3.2, col: "#cffafe", glowCol: "rgba(0,229,255,0.32)" },
      { mul: 2.00, start: 0.12 - t * 0.20, span: 0.65, lw: 2.6, col: "#e879f9", glowCol: "rgba(217,70,239,0.28)" },
      { mul: 2.00, start: Math.PI + 0.10 - t * 0.20, span: 0.78, lw: 2.6, col: "#a5f3fc", glowCol: "rgba(34,211,238,0.28)" },
    ];
    ctx.lineCap = "round";
    for (let i = 0; i < arcs.length; i++) {
      const a = arcs[i];
      const rx = baseR * a.mul;
      const ry = rx * ratio;
      ctx.beginPath();
      ctx.strokeStyle = a.glowCol;
      ctx.lineWidth = a.lw + 4.5;
      ctx.ellipse(cx, py, rx, ry, 0, a.start, a.start + a.span);
      ctx.stroke();

      ctx.beginPath();
      ctx.strokeStyle = a.col;
      ctx.lineWidth = a.lw;
      ctx.ellipse(cx, py, rx, ry, 0, a.start, a.start + a.span);
      ctx.stroke();
    }

    // 3. Satellite glowing dot sprites orbiting pedestal rings
    for (let i = 0; i < this.pedestalSparks.length; i++) {
      const sp = this.pedestalSparks[i];
      const ang = sp.angle + t * sp.speed;
      const sx = cx + Math.cos(ang) * baseR * sp.ringMul;
      const sy = py + Math.sin(ang) * baseR * sp.ringMul * ratio;
      ctx.globalAlpha = 0.48 + 0.52 * (0.5 + 0.5 * Math.sin(t * 4.0 + sp.phase));
      const spr = this._glowSprites[Math.cos(ang) > 0.15 ? "violet" : "cyan"];
      ctx.drawImage(spr, sx - sp.size / 2, sy - sp.size / 2, sp.size, sp.size);
    }
    ctx.globalAlpha = 1;
  }

  _drawOrbitalHalf(ctx, cx, cy, R, t, speed, isFront) {
    // Draw rear half (PI..2*PI) behind the sphere and front half (0..PI) in front -> real 3D depth!
    const orbits = [
      { tilt: -0.46, rx: R * 1.36, ry: R * 0.44, col: "#22d3ee", glow: "rgba(0,229,255,0.24)", sprite: "cyan", nodes: [{ ph: 0.4, sz: 18 }, { ph: 3.55, sz: 13 }] },
      { tilt: 0.44, rx: R * 1.32, ry: R * 0.43, col: "#e879f9", glow: "rgba(232,121,249,0.24)", sprite: "violet", nodes: [{ ph: 1.9, sz: 17 }, { ph: 5.1, sz: 12 }] },
      { tilt: -0.06, rx: R * 1.19, ry: R * 0.50, col: "#60a5fa", glow: "rgba(96,165,250,0.22)", sprite: "blue", nodes: [{ ph: 2.7, sz: 15 }] },
    ];
    const startA = isFront ? 0 : Math.PI;
    const endA = isFront ? Math.PI : Math.PI * 2;

    for (let i = 0; i < orbits.length; i++) {
      const o = orbits[i];
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(o.tilt + Math.sin(t * 0.32 + i) * 0.032);
      ctx.beginPath();
      ctx.strokeStyle = o.glow;
      ctx.lineWidth = 4.6;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, startA, endA);
      ctx.stroke();

      ctx.beginPath();
      ctx.strokeStyle = o.col;
      ctx.globalAlpha = isFront ? 0.90 : 0.46;
      ctx.lineWidth = isFront ? 1.7 : 1.25;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, startA, endA);
      ctx.stroke();
      ctx.globalAlpha = 1;

      for (let j = 0; j < o.nodes.length; j++) {
        const nd = o.nodes[j];
        const ang = (t * (0.92 + i * 0.24) * speed + nd.ph) % (Math.PI * 2);
        const nodeIsFront = Math.sin(ang) >= 0;
        if (nodeIsFront !== isFront) continue;
        const nx = Math.cos(ang) * o.rx;
        const ny = Math.sin(ang) * o.ry;
        const spr = this._glowSprites[o.sprite];
        ctx.drawImage(spr, nx - nd.sz / 2, ny - nd.sz / 2, nd.sz, nd.sz);
      }
      ctx.restore();
    }
  }

  _drawOrb(ctx, cx, cy, R, t, mode) {
    const isListening = mode === "listening";
    const isBusy = mode === "processing";
    const speed = isBusy ? 2.4 : isListening ? 1.85 : 0.72;
    const liveAmp = isListening ? (state.liveAudioLevel || 0) * 0.075 : 0;
    const pulse = 1 + liveAmp + Math.sin(t * (isListening ? 5.6 : 2.1)) * (isListening ? 0.038 : 0.012);
    const radius = R * pulse;

    // Layer 1: Rear half of tilted orbital rings (BEHIND sphere)
    this._drawOrbitalHalf(ctx, cx, cy, radius, t, speed, false);

    // Subtle sonar ring when listening (simple stroke, zero blur)
    if (isListening) {
      const p = (t * 0.95) % 1.0;
      ctx.beginPath();
      ctx.arc(cx, cy, radius * (1.05 + p * 0.65), 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(0, 229, 255, ${(1 - p) * 0.58})`;
      ctx.lineWidth = 2.0;
      ctx.stroke();
    }

    // Layer 2: Pre-rendered Orb Halo + Glass Sphere + Internal Grid (1 GPU blit!)
    const back = isListening ? this._orbListenBack : this._orbIdleBack;
    if (back) {
      const d = back.half * 2 * pulse;
      ctx.drawImage(back.canvas, cx - d / 2, cy - d / 2, d, d);
    }

    // Layer 3: Dynamic rotating holographic digital continent dots
    const rotY = t * 0.36 * speed;
    const rotX = 0.24;
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);
    for (let i = 0; i < this.globeDots.length; i++) {
      const p = this.globeDots[i];
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      if (z2 < -0.18) continue;
      ctx.globalAlpha = Math.min(1.0, Math.max(0.14, (z2 + 0.52) * (p.land ? 0.90 : 0.34)));
      ctx.fillStyle = p.color;
      const px = cx + x1 * radius * 0.94;
      const py = cy + y2 * radius * 0.94;
      const s = p.land ? 2.4 : 1.3;
      ctx.fillRect(px - s * 0.5, py - s * 0.5, s, s);
    }
    ctx.globalAlpha = 1;

    // Layer 4: Pre-rendered seamless 3D hex 'e' logo + specular dome + neon rim (1 GPU blit!)
    const front = this._orbFrontCanvas;
    if (front) {
      const d = front.half * 2 * pulse;
      ctx.drawImage(front.canvas, cx - d / 2, cy - d / 2, d, d);
    }

    // Layer 5: Front half of tilted orbital rings + glowing orbiting energy nodes (IN FRONT of sphere!)
    this._drawOrbitalHalf(ctx, cx, cy, radius, t, speed, true);
  }

  _updateWaveform60FPS(t) {
    if (!this._waveBars || this._waveBars.length === 0) {
      this._waveBars = Array.from(document.querySelectorAll("#wave-left .wave-bar, #wave-right .wave-bar"));
    }
    const targetLvl = state.mode === "listening" ? Math.max(0.22, state.liveAudioLevel || 0) : (state.mode === "speaking" ? 0.40 : 0.0);
    this._smoothAudioLevel += (targetLvl - this._smoothAudioLevel) * 0.22;
    const isActive = state.mode === "listening" || state.mode === "speaking";

    for (let i = 0; i < this._waveBars.length; i++) {
      const bar = this._waveBars[i];
      if (isActive) {
        const wave = 0.5 + 0.5 * Math.sin(t * 9.5 + i * 0.55) * Math.cos(t * 5.2 - i * 0.35);
        const scale = 0.55 + this._smoothAudioLevel * (0.95 + wave * 1.15);
        bar.style.transform = `scaleY(${scale.toFixed(3)})`;
      } else {
        const idleBreath = 0.92 + 0.08 * Math.sin(t * 2.2 + i * 0.35);
        bar.style.transform = `scaleY(${idleBreath.toFixed(3)})`;
      }
    }
  }

  _loop(ts = 0) {
    if (!this.isVisible || document.hidden) {
      this._rafId = null;
      return;
    }
    this._rafId = requestAnimationFrame((nextTs) => this._loop(nextTs));

    const dt = this._lastFrameTs ? Math.min(0.05, Math.max(0.001, (ts - this._lastFrameTs) / 1000.0)) : (1 / 60);
    this._lastFrameTs = ts;
    this.t += dt;

    if (state.activePage === "dashboard" && this.w > 0 && this.h > 0) {
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.w, this.h);

      const stageEl = document.getElementById("dash-main-stage");
      const stageW = stageEl && stageEl.clientWidth > 200 ? stageEl.clientWidth : this.w;
      const stageLeft = stageEl ? stageEl.offsetLeft : 0;
      const cx = stageLeft + stageW * 0.5;
      const orbR = Math.max(60, Math.min(stageW * 0.245, this.h * 0.19));
      const cy = this.h * 0.445;
      const pedestalY = cy + orbR * 1.32;

      this._ensureSprites(orbR);

      try { this._drawEnergyRibbons(ctx, cy, this.w, this.t, dt); } catch (e) {}
      try { this._drawParticles(ctx, this.w, this.h, this.t, dt); } catch (e) {}
      try { this._drawPedestalDynamic(ctx, cx, pedestalY, orbR, this.t); } catch (e) {}
      try { this._drawOrb(ctx, cx, cy, orbR, this.t, state.mode); } catch (e) {}
      try { this._updateWaveform60FPS(this.t); } catch (e) {}
    }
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

async function openSettingsModal(tabId = null) {
  state.settingsOpen = true;
  state.userTouchedGeminiKey = false;
  state.userTouchedOpenAIKey = false;
  if (tabId) switchSettingsTab(tabId);

  if (api() && typeof api().get_config === "function") {
    try {
      const freshCfg = await api().get_config();
      if (freshCfg && typeof freshCfg === "object") {
        state.config = freshCfg;
        state.hydrated = true;
      }
    } catch (err) {
      console.warn("Could not refresh config before opening settings:", err);
    }
  }

  populateSettingsForm();
  const overlay = document.getElementById("settings-modal-overlay");
  if (overlay) {
    overlay.classList.add("open");
    overlay.setAttribute("aria-hidden", "false");
  }

  // Nạp danh sách thiết bị âm thanh ở nền để mở Cài đặt tức thì không bị khựng
  if (!state.audioDevicesLoaded && api() && typeof api().get_audio_devices === "function") {
    api().get_audio_devices().then((devs) => {
      if (devs) {
        state.audioDevices = devs;
        state.audioDevicesLoaded = true;
        populateAudioDeviceSelects(
          state.audioDevices,
          (state.config && state.config.audio_input_device) || "",
          (state.config && state.config.audio_output_device) || ""
        );
      }
    }).catch(() => {});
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
}

const SETTINGS_TAB_TITLES = {
  profile: "Hồ sơ & Ngôn ngữ",
  appearance: "Giao diện & Bảng hiển thị",
  voice: "Đàm thoại, Micro & Thiết bị âm thanh",
  hotkeys: "Phím tắt & Gọi rảnh tay",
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
    const aecTag = data.speaker_active
      ? ` | Đang lọc tiếng loa (${data.speaker_rms || 0} RMS)`
      : (data.aec_running ? " | AEC lọc loa: Sẵn sàng" : "");
    statusEl.textContent = data.triggered
      ? `✓ Micro đã bắt rõ giọng nói của bạn!${aecTag}`
      : `Đang nghe nền... (nói thử ở khoảng cách bình thường)${aecTag}`;
  }
};

window.eddieOnStatus = function (payload) {
  state.mode = payload.mode || "idle";
  const deck = document.getElementById("mic-deck");
  const micBtn = document.getElementById("btn-orb-mic");
  const barMicBtn = document.getElementById("btn-bar-mic");
  const voiceTxt = document.getElementById("voice-status-text");
  const sysDot = document.getElementById("sys-dot");
  const sysState = document.getElementById("sys-state-text");

  const isListening = state.mode === "listening";
  const isBusy = state.mode === "processing";

  if (deck) deck.classList.toggle("listening", isListening || state.mode === "speaking");
  if (micBtn) micBtn.classList.toggle("listening", isListening);
  if (barMicBtn) barMicBtn.classList.toggle("listening", isListening);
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
  const unifiedW = Number(
    raw.right_column_width ||
      raw.answer_width ||
      raw.system_width ||
      DEFAULT_DASH_LAYOUT.right_column_width
  );
  return {
    ...DEFAULT_DASH_LAYOUT,
    ...raw,
    right_column_width: Math.max(240, Math.min(660, unifiedW)),
  };
}

function setSyncedRightColumnWidth(newWidthPx) {
  const clamped = Math.max(240, Math.min(660, Math.round(Number(newWidthPx) || 360)));
  if (!state.config.dashboard_layout) {
    state.config.dashboard_layout = { ...DEFAULT_DASH_LAYOUT };
  }
  state.config.dashboard_layout.right_column_width = clamped;
  state.config.dashboard_layout.answer_width = clamped;
  state.config.dashboard_layout.system_width = clamped;
  state.config.dashboard_layout.quick_actions_width = clamped;
  state.config.dashboard_layout.recent_width = clamped;

  const rightCol = document.getElementById("dash-right-column");
  if (rightCol) {
    rightCol.style.width = `${clamped}px`;
  }
  document.querySelectorAll("#dash-right-column .dash-panel").forEach((el) => {
    el.style.width = "100%";
  });

  const colInp = document.getElementById("set-col-width");
  const colBadge = document.getElementById("val-col-width");
  if (colInp) colInp.value = String(clamped);
  if (colBadge) colBadge.textContent = `${clamped} px`;

  if (orbRenderer) orbRenderer.resize();
  return clamped;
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
      const h = Number(layout[heightKeys[k]] || DEFAULT_DASH_LAYOUT[heightKeys[k]]);
      el.style.width = "100%";
      el.style.height = `${h}px`;
    }
  });

  const rightCol = document.getElementById("dash-right-column");
  const colResizer = document.getElementById("right-col-resizer");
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
    setTimeout(() => orbRenderer.resize(), 20);
  }
}

function syncLayoutSlidersUI(layout) {
  const unifiedW = Number(layout.right_column_width || DEFAULT_DASH_LAYOUT.right_column_width);
  const pairs = [
    ["set-col-width", "val-col-width", unifiedW],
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
  // 1. Synchronized HORIZONTAL drag resizer: kéo thanh phân cách HOẶC mép trái bất kỳ bảng nào
  //    đều kéo đồng bộ chiều ngang toàn bộ cột bảng bên phải!
  const attachSyncedHorizontalDrag = (handleEl) => {
    if (!handleEl) return;
    handleEl.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const rightCol = document.getElementById("dash-right-column");
      if (!rightCol) return;

      const startX = e.clientX;
      const startW = rightCol.getBoundingClientRect().width;
      handleEl.classList.add("dragging");
      const mainResizer = document.getElementById("right-col-resizer");
      if (mainResizer) mainResizer.classList.add("dragging");
      document.body.style.cursor = "ew-resize";

      const onMove = (ev) => {
        const dx = startX - ev.clientX;
        const maxAllowed = Math.min(660, Math.floor(window.innerWidth * 0.56));
        const newW = Math.max(240, Math.min(maxAllowed, Math.round(startW + dx)));
        setSyncedRightColumnWidth(newW);
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        handleEl.classList.remove("dragging");
        if (mainResizer) mainResizer.classList.remove("dragging");
        document.body.style.cursor = "";
        if (api() && state.config.dashboard_layout) {
          api().save_dashboard_layout(state.config.dashboard_layout);
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  };

  attachSyncedHorizontalDrag(document.getElementById("right-col-resizer"));

  // 2. Independent VERTICAL height resize handles on the bottom edge of EACH panel (giữ nguyên)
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
  document.getElementById("set-mic-sens").value = c.mic_sensitivity || "high";
  document.getElementById("set-mic-agc").checked = Boolean(c.mic_auto_gain !== undefined ? c.mic_auto_gain : true);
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
  const wakeList = Array.isArray(c.wake_words) && c.wake_words.length > 0 ? c.wake_words : DEFAULT_WAKE_WORDS;
  document.getElementById("set-wake-words").value = wakeList.join(", ");
  document.getElementById("set-voice-hk").value = c.voice_hotkey || "ctrl+alt+space";
  document.getElementById("set-toggle-hk").value = c.toggle_hotkey || "ctrl+alt+e";
  document.getElementById("set-pause-sec").value = String(c.speech_pause_threshold || 0.85);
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

  const aecOn = Boolean(c.speaker_aec_enabled !== undefined ? c.speaker_aec_enabled : true);
  const aecEl = document.getElementById("set-speaker-aec");
  if (aecEl) aecEl.checked = aecOn;
  const aecStrVal = Number(c.speaker_aec_strength !== undefined ? c.speaker_aec_strength : 85);
  const aecStrEl = document.getElementById("set-aec-strength");
  const aecStrBadge = document.getElementById("val-aec-strength");
  if (aecStrEl) aecStrEl.value = String(aecStrVal);
  if (aecStrBadge) aecStrBadge.textContent = `${aecStrVal}%`;
  const aecRow = document.getElementById("speaker-aec-strength-row");
  if (aecRow) aecRow.style.opacity = aecOn ? "1" : "0.45";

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
      if (field === "right_column_width") {
        setSyncedRightColumnWidth(v);
      } else {
        state.config.dashboard_layout[field] = v;
        applyDashboardPanelsAndLayout(state.config);
      }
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
      right_column_width: 460,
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
    if (!state.hydrated) {
      const fb = document.getElementById("settings-feedback");
      if (fb) fb.textContent = "Đang nạp cấu hình, vui lòng thử lại sau 1 giây...";
      return;
    }
    const rawWakes = document.getElementById("set-wake-words").value.split(",").map((w) => w.trim()).filter(Boolean);
    const geminiVal = document.getElementById("set-gemini-key").value.trim();
    const openaiVal = document.getElementById("set-openai-key").value.trim();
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
      mic_sensitivity: document.getElementById("set-mic-sens").value,
      mic_auto_gain: document.getElementById("set-mic-agc").checked,
      mic_gain_percent: parseInt(document.getElementById("set-mic-gain").value, 10) || 180,
      mic_auto_sensitivity: document.getElementById("set-mic-auto-sens").checked,
      mic_manual_threshold: parseInt(document.getElementById("set-mic-thresh").value, 10) || 42,
      audio_input_device: document.getElementById("set-audio-input").value,
      audio_output_device: document.getElementById("set-audio-output").value,
      sound_chime_enabled: document.getElementById("set-sound-chime").checked,
      speaker_aec_enabled: document.getElementById("set-speaker-aec").checked,
      speaker_aec_strength: parseInt(document.getElementById("set-aec-strength").value, 10) || 85,
      wake_activation_mode: document.getElementById("set-wake-mode").value,
      wake_word_enabled: document.getElementById("set-wake-enabled").checked,
      wake_silent_background: document.getElementById("set-silent-bg").checked,
      run_at_startup: document.getElementById("set-startup").checked,
      ai_provider: document.getElementById("set-ai-provider").value,
      gemini_api_key: geminiVal,
      _explicit_clear_gemini_key: Boolean(state.userTouchedGeminiKey && !geminiVal),
      gemini_model: document.getElementById("set-gemini-model").value,
      ollama_url: document.getElementById("set-ollama-url").value.trim(),
      ollama_model: document.getElementById("set-ollama-model").value.trim(),
      openai_api_key: openaiVal,
      _explicit_clear_openai_key: Boolean(state.userTouchedOpenAIKey && !openaiVal),
      openai_model: document.getElementById("set-openai-model").value.trim(),
      wake_words: rawWakes.length > 0 ? rawWakes : DEFAULT_WAKE_WORDS,
      voice_hotkey: document.getElementById("set-voice-hk").value.trim() || "ctrl+alt+space",
      toggle_hotkey: document.getElementById("set-toggle-hk").value.trim() || "ctrl+alt+e",
      speech_pause_threshold: parseFloat(document.getElementById("set-pause-sec").value) || 0.85,
      github_repo: document.getElementById("set-github-repo").value.trim(),
      auto_check_update: document.getElementById("set-auto-update").checked,
      dashboard_panels: {
        answer: document.getElementById("set-panel-answer").checked,
        system: document.getElementById("set-panel-system").checked,
        quick_actions: document.getElementById("set-panel-quick").checked,
        recent: document.getElementById("set-panel-recent").checked,
      },
      dashboard_layout: (() => {
        const colW = parseInt(document.getElementById("set-col-width").value, 10) || 360;
        return {
          right_column_width: colW,
          answer_width: colW,
          system_width: colW,
          quick_actions_width: colW,
          recent_width: colW,
          answer_height: parseInt(document.getElementById("set-h-answer").value, 10) || 235,
          system_height: parseInt(document.getElementById("set-h-system").value, 10) || 148,
          quick_actions_height: parseInt(document.getElementById("set-h-quick").value, 10) || 124,
          recent_height: parseInt(document.getElementById("set-h-recent").value, 10) || 124,
        };
      })(),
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

  // Track intentional edits on API key inputs + Show/Hide key toggle
  const gemInp = document.getElementById("set-gemini-key");
  if (gemInp) gemInp.addEventListener("input", () => { state.userTouchedGeminiKey = true; });
  const oaiInp = document.getElementById("set-openai-key");
  if (oaiInp) oaiInp.addEventListener("input", () => { state.userTouchedOpenAIKey = true; });
  document.querySelectorAll("[data-toggle-secret]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.toggleSecret);
      if (!target) return;
      const show = target.type === "password";
      target.type = show ? "text" : "password";
      btn.textContent = show ? "Ẩn" : "Hiện";
    });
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
      speaker_aec_enabled: document.getElementById("set-speaker-aec").checked,
      speaker_aec_strength: parseInt(document.getElementById("set-aec-strength").value, 10) || 85,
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
  document.getElementById("set-speaker-aec").addEventListener("change", (e) => {
    const aecRow = document.getElementById("speaker-aec-strength-row");
    if (aecRow) aecRow.style.opacity = e.target.checked ? "1" : "0.45";
    pushLiveAudioPreview();
  });
  document.getElementById("set-aec-strength").addEventListener("input", (e) => {
    const v = parseInt(e.target.value, 10);
    document.getElementById("val-aec-strength").textContent = `${v}%`;
    pushLiveAudioPreview();
  });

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
    state.version = boot.version || "26.12.19.11.01";
    state.voices = boot.voices || [];
    state.audioDevices = boot.audio_devices || { inputs: [], outputs: [] };
    document.getElementById("titlebar-text").textContent = `EDDIE — v${state.version}`;
    state.hydrated = true;
    applyConfigToShell(boot.config || {});
    setSidebarCollapsed(Boolean((boot.config || {}).sidebar_collapsed), false);
    renderRecentPreview(boot.recent_history || []);
    if (Array.isArray(boot.cached_messages) && boot.cached_messages.length > 0) {
      boot.cached_messages.forEach((m) => window.eddieOnMessage(m));
    } else {
      (boot.welcome_messages || []).forEach((m) => appendChatBubble(m));
    }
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
