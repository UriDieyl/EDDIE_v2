/* EDDIE AI — Desktop Dashboard Controller v7.0.0
 * Manages: Reactive UI State, Smooth Collapsible Sidebar, Animated 3D Holographic Orb Canvas,
 * Live Waveform Equalizer, Python PyWebView Bridge, and All 6 Application Pages.
 */

const state = {
  version: "26.12.18.19.01",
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
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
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

  static _isLandPoint(latDeg, lonDeg) {
    // Simplified world continent blobs (lat -90..90, lon -180..180) so the holographic globe displays recognizable continents!
    const blobs = [
      // North America
      [48, -105, 24, 30], [34, -95, 16, 20], [62, -135, 12, 22], [22, -100, 9, 10],
      // South America
      [-10, -58, 22, 16], [-34, -64, 18, 9],
      // Europe
      [51, 15, 13, 22], [62, 20, 9, 15],
      // Africa
      [12, 16, 20, 22], [-14, 24, 18, 13],
      // Asia & SE Asia
      [56, 86, 18, 46], [35, 98, 18, 32], [22, 78, 12, 13], [16, 105, 10, 12], [38, 138, 8, 8],
      // Australia
      [-25, 134, 12, 18],
      // Greenland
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
    // 520 fine micro-dots distributed over a Fibonacci sphere, highlighting real continent shapes
    const N = 520;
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
      if (!isLand && i % 3 !== 0) continue; // Keep ocean sparse, continents crisp & bright!
      this.globeDots.push({
        x,
        y: -y, // North pole at top
        z,
        land: isLand,
        hue: isLand ? (i % 5 === 0 ? "#ffffff" : "#a5f3fc") : (i % 2 === 0 ? "#38bdf8" : "#c084fc"),
      });
    }

    // Floating background neon stardust particles
    for (let i = 0; i < 56; i++) {
      this.particles.push({
        x: Math.random(),
        y: Math.random(),
        size: 0.9 + Math.random() * 2.1,
        speed: 0.00022 + Math.random() * 0.00048,
        phase: Math.random() * Math.PI * 2,
        color: i % 3 === 0 ? "#e879f9" : i % 2 === 0 ? "#67e8f9" : "#60a5fa",
      });
    }

    // Glowing micro-sparks traveling along the energy silk ribbons (speed per second for 60 FPS dt)
    for (let i = 0; i < 24; i++) {
      this.trailSparks.push({
        u: Math.random(),
        speed: 0.065 + Math.random() * 0.085,
        ribbonIdx: i % 4,
        size: 1.4 + Math.random() * 1.9,
      });
    }

    // Fine luminous floor sparks & satellite dots orbiting the pedestal rings (matching reference image)
    for (let i = 0; i < 28; i++) {
      this.pedestalSparks.push({
        angle: (Math.PI * 2 * i) / 28 + Math.random() * 0.25,
        ringMul: 0.88 + (i % 5) * 0.34,
        speed: (i % 2 === 0 ? 1 : -1) * (0.14 + Math.random() * 0.22),
        size: 1.1 + (i % 3) * 0.75,
        phase: Math.random() * Math.PI * 2,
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

  _ribbonY(nx, cy, t, amp, yOff, phase) {
    const slope = (0.48 - nx) * 195;
    return cy + yOff + slope + Math.sin(nx * 4.8 + t * 0.72 + phase) * amp;
  }

  _drawEnergyRibbons(ctx, cx, cy, w, h, t, dt) {
    // Multi-strand silk fiber-optic waves sweeping lower-left -> behind orb -> upper-right (matching image_dd9e45.jpg)
    const strands = [
      { c1: "rgba(34,211,238,0.18)", c2: "rgba(56,189,248,0.68)", c3: "rgba(168,85,247,0.78)", width: 4.5, amp: 44, yOff: 44, phase: 0.0, blur: 18 },
      { c1: "rgba(0,229,255,0.45)", c2: "rgba(224,242,254,0.88)", c3: "rgba(192,132,252,0.85)", width: 1.5, amp: 44, yOff: 42, phase: 0.04, blur: 12 },
      { c1: "rgba(56,189,248,0.35)", c2: "rgba(37,99,235,0.65)", c3: "rgba(217,70,239,0.72)", width: 2.4, amp: 54, yOff: 30, phase: 0.55, blur: 16 },
      { c1: "rgba(103,232,249,0.32)", c2: "rgba(96,165,250,0.62)", c3: "rgba(168,85,247,0.62)", width: 1.2, amp: 60, yOff: 20, phase: 1.05, blur: 10 },
      { c1: "rgba(139,92,246,0.28)", c2: "rgba(56,189,248,0.48)", c3: "rgba(232,121,249,0.58)", width: 1.8, amp: 38, yOff: 58, phase: 1.75, blur: 14 },
      { c1: "rgba(34,211,238,0.20)", c2: "rgba(165,243,252,0.55)", c3: "rgba(124,58,237,0.52)", width: 1.0, amp: 49, yOff: 50, phase: 2.25, blur: 8 },
    ];
    ctx.save();
    for (const s of strands) {
      const grad = ctx.createLinearGradient(0, cy + 80, w, cy - 120);
      grad.addColorStop(0, s.c1);
      grad.addColorStop(0.45, s.c2);
      grad.addColorStop(1, s.c3);
      ctx.beginPath();
      ctx.strokeStyle = grad;
      ctx.lineWidth = s.width;
      ctx.shadowBlur = s.blur;
      ctx.shadowColor = "#38bdf8";
      for (let x = 0; x <= w; x += 16) {
        const nx = x / w;
        const y = this._ribbonY(nx, cy, t, s.amp, s.yOff, s.phase);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }

    // Sparkling energy particles gliding along the ribbons
    for (const sp of this.trailSparks) {
      sp.u = (sp.u + sp.speed * dt) % 1.0;
      const st = strands[sp.ribbonIdx];
      const sx = sp.u * w;
      const sy = this._ribbonY(sp.u, cy, t, st.amp, st.yOff, st.phase);
      ctx.fillStyle = sp.u > 0.6 ? "#f0abfc" : "#e0f2fe";
      ctx.shadowBlur = 12;
      ctx.shadowColor = sp.u > 0.6 ? "#d946ef" : "#22d3ee";
      ctx.beginPath();
      ctx.arc(sx, sy, sp.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  _drawPedestal(ctx, cx, py, baseR, t, activeBoost) {
    /* Vòng tròn hiệu ứng Holographic dưới chân AI Orb bám sát ảnh mẫu:
     * - 7 lớp vòng sáng đồng tâm phối cảnh phẳng (tỉ lệ ry/rx ≈ 0.215)
     * - Chuyển sắc trái Cyan/Xanh điện (#cffafe -> #00e5ff -> #2563eb) sang phải Tím/Hồng neon (#8b5cf6 -> #c084fc -> #f0abfc)
     * - Lõi phản chiếu sáng trắng-cyan ngay dưới cực nam quả cầu
     * - Vòng cung HUD phân đoạn quay ngược chiều + điểm lóe sáng specular hai bên vai vòng
     * - Lưới tia phối cảnh mờ + vạch chia thước HUD vòng ngoài + hạt sáng li ti quanh đĩa
     */
    const ratio = 0.215;
    ctx.save();

    // 1. Vách ánh sáng holographic mờ dựng đứng nhẹ ở 2 mép ngoài bệ (chi tiết mảnh như ảnh mẫu)
    for (const side of [-1, 1]) {
      const px = cx + side * baseR * 1.62;
      const beamH = baseR * 1.25;
      const beam = ctx.createLinearGradient(px, py, px, py - beamH);
      beam.addColorStop(0, side < 0 ? "rgba(0, 229, 255, 0.22)" : "rgba(192, 132, 252, 0.22)");
      beam.addColorStop(0.45, "rgba(56, 189, 248, 0.08)");
      beam.addColorStop(1, "rgba(2, 6, 20, 0)");
      ctx.strokeStyle = beam;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(px, py);
      ctx.lineTo(px, py - beamH);
      ctx.stroke();
    }

    // 2. Nền hào quang lan tỏa trên mặt sàn (trái cyan-xanh dương, phải tím-hồng)
    const floorGlow = ctx.createRadialGradient(cx, py, 3, cx, py, baseR * 2.45);
    floorGlow.addColorStop(0.0, `rgba(224, 242, 254, ${0.84 + activeBoost * 0.12})`);
    floorGlow.addColorStop(0.14, `rgba(0, 229, 255, ${0.56 + activeBoost * 0.14})`);
    floorGlow.addColorStop(0.36, `rgba(37, 99, 235, ${0.30 + activeBoost * 0.10})`);
    floorGlow.addColorStop(0.62, `rgba(147, 51, 234, ${0.20 + activeBoost * 0.08})`);
    floorGlow.addColorStop(1.0, "rgba(2, 6, 20, 0)");
    ctx.fillStyle = floorGlow;
    ctx.beginPath();
    ctx.ellipse(cx, py, baseR * 2.45, baseR * 2.45 * ratio * 1.15, 0, 0, Math.PI * 2);
    ctx.fill();

    // Phản quang tím neon lệch phải nhẹ tạo chiều sâu hai tông màu chuẩn ảnh mẫu
    const rightPurplePool = ctx.createRadialGradient(
      cx + baseR * 1.05, py, 4,
      cx + baseR * 1.05, py, baseR * 1.35
    );
    rightPurplePool.addColorStop(0, "rgba(217, 70, 239, 0.28)");
    rightPurplePool.addColorStop(0.55, "rgba(139, 92, 246, 0.12)");
    rightPurplePool.addColorStop(1, "rgba(2, 6, 20, 0)");
    ctx.fillStyle = rightPurplePool;
    ctx.beginPath();
    ctx.ellipse(cx + baseR * 0.85, py, baseR * 1.5, baseR * 0.36, 0, 0, Math.PI * 2);
    ctx.fill();

    // 3. Lưới tia phối cảnh xuyên tâm mờ & vạch chia la bàn HUD vòng ngoài
    ctx.strokeStyle = "rgba(56, 189, 248, 0.14)";
    ctx.lineWidth = 1;
    for (let k = 0; k < 16; k++) {
      const a = (Math.PI * 2 * k) / 16 + t * 0.03;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * baseR * 0.45, py + Math.sin(a) * baseR * 0.45 * ratio);
      ctx.lineTo(cx + Math.cos(a) * baseR * 2.24, py + Math.sin(a) * baseR * 2.24 * ratio);
      ctx.stroke();
    }

    // 48 vạch thước nhỏ quanh chu vi ngoài (4 hướng chính dài hơn)
    for (let k = 0; k < 48; k++) {
      const a = (Math.PI * 2 * k) / 48;
      const isMajor = k % 12 === 0;
      const isMid = k % 6 === 0;
      const rIn = isMajor ? 2.08 : isMid ? 2.16 : 2.20;
      const rOut = isMajor ? 2.38 : isMid ? 2.30 : 2.27;
      ctx.strokeStyle = Math.cos(a) > 0.2 ? "rgba(216, 180, 254, 0.42)" : "rgba(103, 232, 249, 0.42)";
      ctx.lineWidth = isMajor ? 1.5 : 1.0;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * baseR * rIn, py + Math.sin(a) * baseR * rIn * ratio);
      ctx.lineTo(cx + Math.cos(a) * baseR * rOut, py + Math.sin(a) * baseR * rOut * ratio);
      ctx.stroke();
    }

    // Hàm tạo gradient ngang chuẩn ảnh mẫu cho từng vòng
    const makeRingGrad = (rx, leftCol, midCol, rightCol, farRightCol) => {
      const g = ctx.createLinearGradient(cx - rx, py, cx + rx, py);
      g.addColorStop(0.0, leftCol);
      g.addColorStop(0.32, midCol);
      g.addColorStop(0.68, rightCol);
      g.addColorStop(1.0, farRightCol);
      return g;
    };

    // 4. 7 lớp vòng sáng đồng tâm sắc nét (mô phỏng đúng số lượng & độ dày mỏng đan xen của ảnh mẫu)
    const concentricRings = [
      // Ring 7 (ngoài cùng): viền đứt mảnh kỹ thuật
      { mul: 2.26, lw: 1.15, dash: [8, 9], dir: 1, spd: 12, blur: 10, cols: ["#38bdf8", "#2563eb", "#9333ea", "#e879f9"], alpha: 0.72 },
      // Ring 6: vòng sáng lớn liên tục ngoài (rất rõ nét, trái cyan -> phải tím hồng)
      { mul: 1.94, lw: 2.4, dash: [], dir: -1, spd: 0, blur: 16, cols: ["#22d3ee", "#3b82f6", "#a855f7", "#f0abfc"], alpha: 0.94 },
      // Ring 5: vòng dữ liệu phân đoạn nét trung bình
      { mul: 1.66, lw: 1.65, dash: [38, 12, 10, 10], dir: 1, spd: 18, blur: 14, cols: ["#67e8f9", "#38bdf8", "#8b5cf6", "#e879f9"], alpha: 0.88 },
      // Ring 4: vòng sáng chính dày nhất (nổi bật nhất ở giữa đĩa)
      { mul: 1.36, lw: 2.9, dash: [], dir: 1, spd: 0, blur: 20, cols: ["#cffafe", "#00e5ff", "#6366f1", "#e879f9"], alpha: 0.98 },
      // Ring 3: vòng HUD cung ngắn xoay ngược chiều
      { mul: 1.08, lw: 2.1, dash: [28, 10, 14, 10], dir: -1, spd: 22, blur: 16, cols: ["#a5f3fc", "#22d3ee", "#818cf8", "#d946ef"], alpha: 0.94 },
      // Ring 2: vòng lõi trong liền mạch sáng rực
      { mul: 0.80, lw: 2.3, dash: [], dir: 1, spd: 0, blur: 18, cols: ["#e0f2fe", "#00e5ff", "#60a5fa", "#c084fc"], alpha: 0.98 },
      // Ring 1 (trong cùng): vòng tâm trắng-cyan phát sáng mạnh
      { mul: 0.52, lw: 2.0, dash: [], dir: 1, spd: 0, blur: 18, cols: ["#ffffff", "#a5f3fc", "#67e8f9", "#e0f2fe"], alpha: 1.0 },
    ];

    for (const r of concentricRings) {
      const rx = baseR * r.mul;
      const ry = rx * ratio;
      ctx.beginPath();
      ctx.setLineDash(r.dash);
      if (r.dash.length) ctx.lineDashOffset = r.dir * t * r.spd;
      ctx.globalAlpha = r.alpha;
      ctx.strokeStyle = makeRingGrad(rx, r.cols[0], r.cols[1], r.cols[2], r.cols[3]);
      ctx.lineWidth = r.lw;
      ctx.shadowBlur = r.blur;
      ctx.shadowColor = r.mul > 1.45 ? "#a855f7" : "#00e5ff";
      ctx.ellipse(cx, py, rx, ry, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    // 5. Cung sáng dày nổi bật (Glowing Tech Arcs) quay chậm trên vòng 3 & vòng 5 + điểm lóe sáng ở 2 vai vòng
    const arcSpecs = [
      { mul: 1.36, start: -0.25 + t * 0.28, span: 0.72, lw: 3.8, color: "#f0abfc", glow: "#e879f9" },
      { mul: 1.36, start: Math.PI - 0.35 + t * 0.28, span: 0.85, lw: 3.8, color: "#cffafe", glow: "#00e5ff" },
      { mul: 1.94, start: 0.12 - t * 0.20, span: 0.65, lw: 3.2, color: "#e879f9", glow: "#d946ef" },
      { mul: 1.94, start: Math.PI + 0.10 - t * 0.20, span: 0.78, lw: 3.2, color: "#a5f3fc", glow: "#22d3ee" },
    ];
    for (const a of arcSpecs) {
      const rx = baseR * a.mul;
      const ry = rx * ratio;
      ctx.beginPath();
      ctx.strokeStyle = a.color;
      ctx.lineWidth = a.lw;
      ctx.lineCap = "round";
      ctx.shadowBlur = 20;
      ctx.shadowColor = a.glow;
      ctx.ellipse(cx, py, rx, ry, 0, a.start, a.start + a.span);
      ctx.stroke();
    }

    // 6. Đĩa lõi sáng trắng-cyan phản chiếu trực tiếp ngay dưới cực nam quả cầu
    const coreDisk = ctx.createRadialGradient(cx, py, 1, cx, py, baseR * 0.48);
    coreDisk.addColorStop(0.0, "rgba(255, 255, 255, 0.95)");
    coreDisk.addColorStop(0.35, "rgba(165, 243, 252, 0.65)");
    coreDisk.addColorStop(0.75, "rgba(0, 229, 255, 0.24)");
    coreDisk.addColorStop(1.0, "rgba(0, 229, 255, 0)");
    ctx.fillStyle = coreDisk;
    ctx.beginPath();
    ctx.ellipse(cx, py, baseR * 0.48, baseR * 0.48 * ratio, 0, 0, Math.PI * 2);
    ctx.fill();

    // Điểm lóe sáng specular hai bên trái/phải của vành đĩa (tạo cảm giác kính phát sáng cao cấp)
    const flares = [
      { x: cx - baseR * 1.36, y: py, col: "#cffafe", glow: "#00e5ff", rx: 14, ry: 4.5 },
      { x: cx + baseR * 1.36, y: py, col: "#fae8ff", glow: "#e879f9", rx: 14, ry: 4.5 },
      { x: cx - baseR * 1.94, y: py, col: "#a5f3fc", glow: "#22d3ee", rx: 11, ry: 3.5 },
      { x: cx + baseR * 1.94, y: py, col: "#f0abfc", glow: "#c084fc", rx: 11, ry: 3.5 },
    ];
    for (const fl of flares) {
      const fg = ctx.createRadialGradient(fl.x, fl.y, 0.5, fl.x, fl.y, fl.rx);
      fg.addColorStop(0, "#ffffff");
      fg.addColorStop(0.4, fl.col);
      fg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = fg;
      ctx.beginPath();
      ctx.ellipse(fl.x, fl.y, fl.rx, fl.ry, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // 7. Các hạt sáng vệ tinh & tia sáng nhỏ chạy quanh các vòng bệ
    for (const sp of this.pedestalSparks) {
      const ang = sp.angle + t * sp.speed;
      const sx = cx + Math.cos(ang) * baseR * sp.ringMul;
      const sy = py + Math.sin(ang) * baseR * sp.ringMul * ratio;
      const twinkle = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 4.0 + sp.phase));
      const isRight = Math.cos(ang) > 0.15;
      ctx.globalAlpha = twinkle;
      ctx.fillStyle = isRight ? "#f5d0fe" : "#e0f2fe";
      ctx.shadowBlur = 10;
      ctx.shadowColor = isRight ? "#e879f9" : "#00e5ff";
      ctx.beginPath();
      ctx.arc(sx, sy, sp.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    ctx.restore();
  }

  _drawCrystallineHexE(ctx, cx, cy, scaleR) {
    // Ultra-crisp 3D Extruded Beveled Crystalline Hexagonal 'E' matching image_dd9e45.jpg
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

    // Outer hexagonal C-frame + bright diagonal crystalline crossbar
    const fTopLeft = [P(0.0, -0.90), P(-0.78, -0.45), P(-0.48, -0.27), P(0.0, -0.56)];
    const fTopRight = [P(0.0, -0.90), P(0.78, -0.45), P(0.57, -0.20), P(0.0, -0.56)];
    const fLeftSpine = [P(-0.78, -0.45), P(-0.78, 0.45), P(-0.48, 0.27), P(-0.48, -0.27)];
    const fBotLeft = [P(-0.78, 0.45), P(0.0, 0.90), P(0.0, 0.56), P(-0.48, 0.27)];
    const fBotRight = [P(0.0, 0.90), P(0.78, 0.45), P(0.78, 0.14), P(0.0, 0.56)];
    const fMidTop = [P(-0.48, 0.03), P(0.52, -0.32), P(0.78, -0.14), P(-0.22, 0.21)];
    const fMidBot = [P(-0.48, 0.03), P(-0.22, 0.21), P(0.78, -0.14), P(0.64, 0.06), P(-0.48, 0.27)];
    // Inner dark glass hexagon cavity for crystal depth
    const innerCavity = [P(0, -0.56), P(0.52, -0.26), P(0.52, 0.26), P(0, 0.56), P(-0.48, 0.27), P(-0.48, -0.27)];

    ctx.save();
    ctx.shadowBlur = 28;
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

    // Extra crisp crystal bevel highlight line along inner top-left ridge
    ctx.beginPath();
    ctx.moveTo(...P(-0.78, -0.45));
    ctx.lineTo(...P(0.0, -0.90));
    ctx.lineTo(...P(0.78, -0.45));
    ctx.strokeStyle = "rgba(255, 255, 255, 0.95)";
    ctx.lineWidth = 2.0;
    ctx.stroke();

    ctx.restore();
  }

  _drawOrb(ctx, cx, cy, R, t, mode) {
    const isListening = mode === "listening";
    const isBusy = mode === "processing";
    const speed = isBusy ? 2.5 : isListening ? 1.85 : 0.72;
    const liveAmp = isListening ? (state.liveAudioLevel || 0) * 0.08 : 0;
    const pulse = 1 + liveAmp + Math.sin(t * (isListening ? 6.0 : 2.1)) * (isListening ? 0.045 : 0.014);
    const radius = R * pulse;

    ctx.save();

    // Expanding sonar energy ring when voice listening is active!
    if (isListening) {
      const wavePhase = (t * 0.9) % 1.0;
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, radius * (1.06 + wavePhase * 0.75), 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(0, 229, 255, ${(1 - wavePhase) * 0.72})`;
      ctx.lineWidth = 2.4;
      ctx.shadowBlur = 18;
      ctx.shadowColor = "#00e5ff";
      ctx.stroke();
      ctx.restore();
    }

    // Dual-tone outer atmosphere halo (ice-cyan top/right + neon magenta-purple bottom-left)
    const halo = ctx.createRadialGradient(cx, cy, radius * 0.25, cx, cy, radius * 2.0);
    if (isListening) {
      halo.addColorStop(0, "rgba(52, 211, 153, 0.52)");
      halo.addColorStop(0.38, "rgba(0, 229, 255, 0.36)");
      halo.addColorStop(0.68, "rgba(168, 85, 247, 0.24)");
      halo.addColorStop(1, "rgba(2, 6, 20, 0)");
    } else {
      halo.addColorStop(0, "rgba(0, 229, 255, 0.52)");
      halo.addColorStop(0.36, "rgba(37, 99, 235, 0.34)");
      halo.addColorStop(0.66, "rgba(192, 132, 252, 0.24)");
      halo.addColorStop(1, "rgba(2, 6, 20, 0)");
    }
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 2.0, 0, Math.PI * 2);
    ctx.fill();

    // Luminous translucent 3D glass sphere body
    const bodyGrad = ctx.createRadialGradient(cx - radius * 0.28, cy - radius * 0.32, radius * 0.06, cx, cy, radius);
    bodyGrad.addColorStop(0, "rgba(224, 242, 254, 0.58)");
    bodyGrad.addColorStop(0.32, "rgba(14, 165, 233, 0.34)");
    bodyGrad.addColorStop(0.68, "rgba(99, 102, 241, 0.34)");
    bodyGrad.addColorStop(0.90, "rgba(192, 132, 252, 0.44)");
    bodyGrad.addColorStop(1, "rgba(0, 229, 255, 0.78)");
    ctx.fillStyle = bodyGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    // Clipped internal holographic globe (curved energy arcs + dense continent dot-matrix)
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.985, 0, Math.PI * 2);
    ctx.clip();

    // Fine glowing curved energy shells inside the sphere
    ctx.strokeStyle = "rgba(165, 243, 252, 0.26)";
    ctx.lineWidth = 1.1;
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

    // Rotating 3D digital world continent micro-dots
    const rotY = t * 0.38 * speed;
    const rotX = 0.24;
    const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
    const cosX = Math.cos(rotX), sinX = Math.sin(rotX);

    for (const p of this.globeDots) {
      const x1 = p.x * cosY - p.z * sinY;
      const z1 = p.x * sinY + p.z * cosY;
      const y2 = p.y * cosX - z1 * sinX;
      const z2 = p.y * sinX + z1 * cosX;
      if (z2 < -0.25) continue;
      const alpha = Math.min(1.0, Math.max(0.14, (z2 + 0.5) * (p.land ? 0.92 : 0.38)));
      const px = cx + x1 * radius * 0.94;
      const py = cy + y2 * radius * 0.94;
      ctx.fillStyle = p.hue;
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(px, py, p.land ? 1.85 : 1.05, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    // Soft magenta-pink inner rim glow at lower-left of sphere (exact detail from image_dd9e45.jpg!)
    const pinkRim = ctx.createRadialGradient(cx - radius * 0.65, cy + radius * 0.62, 2, cx - radius * 0.55, cy + radius * 0.55, radius * 0.85);
    pinkRim.addColorStop(0, "rgba(232, 121, 249, 0.45)");
    pinkRim.addColorStop(1, "rgba(232, 121, 249, 0)");
    ctx.fillStyle = pinkRim;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();

    // 3 Crisp Tilted Orbital Rings + 5 Luminous Orbiting Energy Spheres (matching image_dd9e45.jpg)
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
      ctx.globalAlpha = 0.84;
      ctx.lineWidth = 1.65;
      ctx.shadowBlur = 14;
      ctx.shadowColor = o.color;
      ctx.ellipse(0, 0, o.rx, o.ry, 0, 0, Math.PI * 2);
      ctx.stroke();

      for (const nd of o.nodes) {
        const ang = t * (0.95 + i * 0.25) * speed + nd.ph;
        const nx = Math.cos(ang) * o.rx;
        const ny = Math.sin(ang) * o.ry;
        const ng = ctx.createRadialGradient(nx, ny, 0.5, nx, ny, nd.sz * 2.2);
        ng.addColorStop(0, "#ffffff");
        ng.addColorStop(0.4, o.color);
        ng.addColorStop(1, "rgba(0,0,0,0)");
        ctx.globalAlpha = 1;
        ctx.fillStyle = ng;
        ctx.beginPath();
        ctx.arc(nx, ny, nd.sz * 2.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(nx, ny, nd.sz * 0.58, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    });

    // Radiant Multi-Stop Neon Rim around Sphere
    const rimGrad = ctx.createLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius);
    rimGrad.addColorStop(0, "#cffafe");
    rimGrad.addColorStop(0.32, "#00e5ff");
    rimGrad.addColorStop(0.68, "#60a5fa");
    rimGrad.addColorStop(1, "#e879f9");
    ctx.strokeStyle = rimGrad;
    ctx.lineWidth = 2.8;
    ctx.shadowBlur = 26;
    ctx.shadowColor = isListening ? "#34d399" : "#00e5ff";
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.stroke();

    // Central 3D Crystalline Hexagonal 'E' Emblem
    this._drawCrystallineHexE(ctx, cx, cy, radius * 0.50);

    ctx.restore();
  }

  _drawParticles(ctx, w, h, t, dt) {
    ctx.save();
    for (const p of this.particles) {
      p.y -= p.speed * (dt * 60.0);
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

  _updateWaveform60FPS(t) {
    if (!this._waveBars || this._waveBars.length === 0) {
      this._waveBars = Array.from(document.querySelectorAll("#wave-left .wave-bar, #wave-right .wave-bar"));
    }
    const targetLvl = state.mode === "listening" ? Math.max(0.22, state.liveAudioLevel || 0) : (state.mode === "speaking" ? 0.42 : 0.0);
    // Nội suy mượt ở 60 FPS giúp thanh sóng âm chuyển động cực êm, không giật cục
    this._smoothAudioLevel += (targetLvl - this._smoothAudioLevel) * 0.22;
    const isActive = state.mode === "listening" || state.mode === "speaking";

    for (let i = 0; i < this._waveBars.length; i++) {
      const bar = this._waveBars[i];
      if (isActive) {
        const wave = 0.5 + 0.5 * Math.sin(t * 9.5 + i * 0.55) * Math.cos(t * 5.2 - i * 0.35);
        const scale = 0.55 + this._smoothAudioLevel * (0.95 + wave * 1.15);
        bar.style.transform = `scaleY(${scale.toFixed(3)})`;
      } else {
        // Nhịp thở rất nhẹ 60 FPS ở trạng thái chờ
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

    // Chạy mượt đúng 60 FPS gốc của màn hình (dùng delta-time chuẩn hóa theo giây, bỏ hoàn toàn giới hạn 30 FPS)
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
      const boost = state.mode === "listening" || state.mode === "processing" ? 1 : 0;

      try { this._drawEnergyRibbons(ctx, cx, cy, this.w, this.h, this.t, dt); } catch (e) {}
      try { this._drawParticles(ctx, this.w, this.h, this.t, dt); } catch (e) {}
      try { this._drawPedestal(ctx, cx, pedestalY, orbR, this.t, boost); } catch (e) {}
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
    state.version = boot.version || "26.12.18.19.01";
    state.voices = boot.voices || [];
    state.audioDevices = boot.audio_devices || { inputs: [], outputs: [] };
    document.getElementById("titlebar-text").textContent = `EDDIE — v${state.version}`;
    state.hydrated = true;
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
