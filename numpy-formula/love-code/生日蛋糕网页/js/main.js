/* ============================================================
   生日网页 · 主程序
   ============================================================ */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { buildLetterDeco } from './deco.js';

/* ---------------- 配置 ---------------- */
const DEFAULTS = window.BIRTHDAY_CONFIG || {};
let saved = null;
try { saved = JSON.parse(localStorage.getItem('birthday-config-v1') || 'null'); } catch (e) { }
const CFG = Object.assign({}, DEFAULTS, saved || {});
if (!Array.isArray(CFG.letter) || !CFG.letter.length) CFG.letter = ['生日快乐。'];

/* ---------------- 小工具 ---------------- */
const $ = (s) => document.querySelector(s);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const rand = (a, b) => a + Math.random() * (b - a);
const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ---------------- 画布 / 场景 ---------------- */
const canvasEl = $('#webgl');
const renderer = new THREE.WebGLRenderer({ canvas: canvasEl, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
const COOL_BG = new THREE.Color(0x080a10);
const WARM_BG = new THREE.Color(0x0e0906);
scene.background = COOL_BG.clone();
scene.fog = new THREE.FogExp2(0x080a10, 0.118);

/* 天空穹顶（竖向渐变，让地平线自然消失） */
function gradientTex(stops, h = 512) {
  const c = document.createElement('canvas');
  c.width = 4; c.height = h;
  const g = c.getContext('2d');
  const grd = g.createLinearGradient(0, 0, 0, h);
  stops.forEach(([o, col]) => grd.addColorStop(o, col));
  g.fillStyle = grd;
  g.fillRect(0, 0, 4, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearFilter;
  t.generateMipmaps = false;
  t.wrapS = THREE.ClampToEdgeWrapping;
  t.wrapT = THREE.ClampToEdgeWrapping;
  return t;
}

const SKY_STOPS = [
  [0.00, '#2f3f74'],
  [0.20, '#1c2748'],
  [0.36, '#131b30'],
  [0.46, '#0a0d16'],
  [0.55, '#080a10'],
  [0.75, '#070910'],
  [1.00, '#080a0e']
];
/* 天空幕用圆柱而不是球：球的极点会把贴图挤成一条色带，圆柱的竖向渐变是线性的 */
const sky = new THREE.Mesh(
  new THREE.CylinderGeometry(24, 24, 46, 40, 1, true),
  new THREE.MeshBasicMaterial({
    map: gradientTex(SKY_STOPS),
    side: THREE.BackSide, fog: false, depthWrite: false
  })
);
scene.add(sky);

const camera = new THREE.PerspectiveCamera(35, window.innerWidth / window.innerHeight, 0.02, 60);
camera.position.set(2.4, 1.6, 3.0);

/* 蛋糕转盘：蛋糕本体 + 蜡烛火焰 + 烛光都挂在这里，一起转 */
const cakePivot = new THREE.Group();
scene.add(cakePivot);

/* ---------------- 纹理工具 ---------------- */
function radialTex(stops, size = 256) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  stops.forEach(([o, col]) => grd.addColorStop(o, col));
  g.fillStyle = grd;
  g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/* ---------------- 灯光 ---------------- */
const hemi = new THREE.HemisphereLight(0x93b4ff, 0x0d0a08, 0.30);
scene.add(hemi);

const keyLight = new THREE.DirectionalLight(0xa9c2ff, 0.78);
keyLight.position.set(-1.8, 2.4, 1.8);
scene.add(keyLight);

const rimLight = new THREE.DirectionalLight(0x6f9bff, 0.85);
rimLight.position.set(1.6, 1.4, -2.4);
scene.add(rimLight);

const fillLight = new THREE.DirectionalLight(0xffd9b0, 0.15);
fillLight.position.set(1.8, 0.6, 1.6);
scene.add(fillLight);

// 蜡烛光
const candleLight = new THREE.PointLight(0xffa457, 1.5, 2.6, 2.0);
candleLight.position.set(-0.088, 0.80, -0.019);
cakePivot.add(candleLight);

/* 地面光晕：躺在地板上的圆盘（用 Sprite 会被地板切出一条横线） */
const floorGlow = new THREE.Mesh(
  new THREE.PlaneGeometry(1, 1),
  new THREE.MeshBasicMaterial({
    map: radialTex([[0, 'rgba(255,255,255,0.95)'], [0.42, 'rgba(255,255,255,0.30)'], [1, 'rgba(255,255,255,0)']]),
    color: 0xffaa5a,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.09
  })
);
floorGlow.rotation.x = -Math.PI / 2;
floorGlow.scale.set(2.0, 0.9, 1);
floorGlow.position.set(0, 0.014, 0);
scene.add(floorGlow);

/* ---------------- 环境光照贴图 ---------------- */
{
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envRT = pmrem.fromScene(new RoomEnvironment(), 0.04);
  scene.environment = envRT.texture;
  pmrem.dispose();
}

/* ---------------- 桌面 & 接触阴影 ---------------- */
const table = new THREE.Mesh(
  new THREE.CircleGeometry(22, 64),
  new THREE.MeshStandardMaterial({ color: 0x101623, roughness: 0.9, metalness: 0.0 })
);
table.rotation.x = -Math.PI / 2;
table.position.y = 0;
scene.add(table);

const shadowBlob = new THREE.Mesh(
  new THREE.PlaneGeometry(1.42, 1.42),
  new THREE.MeshBasicMaterial({
    color: 0x000000, transparent: true, opacity: 0.46, depthWrite: false,
    alphaMap: radialTex([[0, 'rgba(255,255,255,1)'], [0.45, 'rgba(255,255,255,0.55)'], [1, 'rgba(255,255,255,0)']])
  })
);
shadowBlob.rotation.x = -Math.PI / 2;
shadowBlob.position.y = 0.002;
scene.add(shadowBlob);

/* ---------------- 蛋糕模型 ---------------- */
const CANDLE = new THREE.Vector3(-0.088, 0.752, -0.019);
let cakeRoot = null;
let cakeHasCandle = true;      // 当前蛋糕是否有蜡烛（没有就跳过吹蜡烛桥段）

const flameGroup = new THREE.Group();
flameGroup.position.set(CANDLE.x, CANDLE.y + 0.045, CANDLE.z);
cakePivot.add(flameGroup);
const _flameWorld = new THREE.Vector3();
function flameWorld(out) { return flameGroup.getWorldPosition(out || _flameWorld); }

const flameTex = radialTex([
  [0, 'rgba(255,255,245,1)'],
  [0.14, 'rgba(255,244,205,0.98)'],
  [0.30, 'rgba(255,205,120,0.85)'],
  [0.55, 'rgba(255,140,45,0.35)'],
  [0.80, 'rgba(255,95,20,0.08)'],
  [1, 'rgba(255,80,10,0)']
], 256);

const flameCore = new THREE.Sprite(new THREE.SpriteMaterial({
  map: flameTex, color: 0xffffff, transparent: true, depthWrite: false,
  blending: THREE.AdditiveBlending, opacity: 1
}));
flameCore.scale.set(0.042, 0.085, 1);
flameGroup.add(flameCore);

const flameHalo = new THREE.Sprite(new THREE.SpriteMaterial({
  map: radialTex([[0, 'rgba(255,190,110,0.55)'], [0.4, 'rgba(255,150,60,0.18)'], [1, 'rgba(255,120,40,0)']]),
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.9
}));
flameHalo.scale.set(0.24, 0.24, 1);
flameGroup.add(flameHalo);

// 烟
const smokeTex = radialTex([[0, 'rgba(200,200,205,0.75)'], [0.4, 'rgba(170,170,180,0.28)'], [1, 'rgba(150,150,160,0)']], 128);
const smokePuffs = [];
for (let i = 0; i < 16; i++) {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({
    map: smokeTex, transparent: true, depthWrite: false, opacity: 0, color: 0xa9a9b2
  }));
  s.visible = false;
  scene.add(s);
  smokePuffs.push({ sp: s, life: 0, delay: rand(0, 0.55), vx: rand(-0.05, 0.05), vy: rand(0.16, 0.30), vz: rand(-0.05, 0.05) });
}

/* ---------------- 后期 ---------------- */
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.30, 0.75, 0.62);
composer.addPass(bloom);
composer.addPass(new OutputPass());

/* ---------------- 粒子文字 ---------------- */
const fxCanvas = $('#fx');
const fxc = fxCanvas.getContext('2d');
let FW = window.innerWidth, FH = window.innerHeight, DPR = Math.min(window.devicePixelRatio || 1, 2);

function resizeFx() {
  DPR = Math.min(window.devicePixelRatio || 1, 2);
  FW = window.innerWidth; FH = window.innerHeight;
  fxCanvas.width = Math.floor(FW * DPR);
  fxCanvas.height = Math.floor(FH * DPR);
  fxc.setTransform(DPR, 0, 0, DPR, 0, 0);
}
resizeFx();

function makeSprite(rgb) {
  const s = 64;
  const c = document.createElement('canvas');
  c.width = c.height = s;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
  grd.addColorStop(0, `rgba(${rgb},1)`);
  grd.addColorStop(0.22, `rgba(${rgb},0.9)`);
  grd.addColorStop(0.5, `rgba(${rgb},0.28)`);
  grd.addColorStop(1, `rgba(${rgb},0)`);
  g.fillStyle = grd;
  g.fillRect(0, 0, s, s);
  return c;
}
const SPRITES = [makeSprite('255,248,232'), makeSprite('255,206,140'), makeSprite('255,171,102'), makeSprite('255,226,208')];

const MAXP = 4600;
const pool = [];

function createParticle() {
  return {
    x: rand(0, FW), y: rand(0, FH), vx: 0, vy: 0,
    tx: FW / 2, ty: FH / 2,
    sp: SPRITES[(Math.random() * SPRITES.length) | 0],
    sc: rand(0.55, 1.15),
    a: 0, aT: 0,
    mode: 'idle',
    ph: rand(0, Math.PI * 2)
  };
}
function ensurePool(n) {
  while (pool.length < Math.min(n, MAXP)) pool.push(createParticle());
}

const sampleCanvas = document.createElement('canvas');
const sctx = sampleCanvas.getContext('2d', { willReadFrequently: true });

function sampleGlyph(text, fontSize, cy, spacing) {
  const k = 0.5;
  const W = Math.max(4, Math.floor(FW * k));
  const H = Math.max(4, Math.floor(FH * k));
  if (sampleCanvas.width !== W || sampleCanvas.height !== H) { sampleCanvas.width = W; sampleCanvas.height = H; }
  sctx.clearRect(0, 0, W, H);
  sctx.fillStyle = '#fff';
  sctx.textAlign = 'center';
  sctx.textBaseline = 'middle';
  const fam = '"PingFang SC","Microsoft YaHei","Hiragino Sans GB",system-ui,sans-serif';
  let fs = fontSize;
  const setFont = () => { sctx.font = `800 ${fs * k}px ${fam}`; try { sctx.letterSpacing = `${(spacing || 0) * k}px`; } catch (e) { } };
  setFont();
  let w = sctx.measureText(text).width;
  const maxW = W * 0.78;
  if (w > maxW) { fs *= maxW / w; setFont(); }
  sctx.fillText(text, W / 2, cy * k);

  const data = sctx.getImageData(0, 0, W, H).data;
  const pts = [];
  /* 字小的时候采样更细，避免手机上一颗一颗太粗糙 */
  const step = fontSize < 110 ? 1 : 2;
  for (let y = 0; y < H; y += step) {
    for (let x = 0; x < W; x += step) {
      if (data[(y * W + x) * 4 + 3] > 140) pts.push([x / k, y / k]);
    }
  }
  for (let i = pts.length - 1; i > 0; i--) {
    const j = (Math.random() * (i + 1)) | 0;
    [pts[i], pts[j]] = [pts[j], pts[i]];
  }
  return pts;
}

const FX = {
  flash: 0,
  veil: 0, veilT: 0, veilPos: { x: FW / 2, y: FH * 0.42 },
  flashPos: { x: FW / 2, y: FH / 2 },
  form(text, opts = {}) {
    const { fontSize = Math.min(FW, FH) * 0.46, cy = FH * 0.42, spacing = 0, kick = 120, glow = 1, veil = 0.34 } = opts;
    let pts = sampleGlyph(text, fontSize, cy, spacing);
    if (pts.length > MAXP) pts = pts.slice(0, MAXP);
    ensurePool(pts.length);
    for (let i = 0; i < pool.length; i++) {
      const p = pool[i];
      if (i < pts.length) {
        p.mode = 'text';
        p.tx = pts[i][0] + rand(-0.6, 0.6);
        p.ty = pts[i][1] + rand(-0.6, 0.6);
        p.aT = 1;
        p.vx += rand(-kick, kick);
        p.vy += rand(-kick, kick);
      } else {
        p.mode = 'idle';
        p.aT = 0;
      }
    }
    this.flash = 0.55 * glow;
    this.flashPos = { x: FW / 2, y: cy };
    this.veilT = veil;
    /* 字越小，粒子也越小，避免糊成一团 */
    this.pScale = clamp(fontSize / 150, 0.4, 1);
    this.veilPos = { x: FW / 2, y: cy };
  },
  burst() {
    const cx = FW / 2, cy = FH * 0.4;
    for (const p of pool) {
      if (p.a < 0.02) continue;
      const dx = p.x - cx, dy = p.y - cy;
      const d = Math.hypot(dx, dy) || 1;
      p.mode = 'idle';
      p.aT = 0;
      p.vx += (dx / d) * rand(60, 220);
      p.vy += (dy / d) * rand(60, 180) - rand(40, 130);
    }
    this.flash = 0.35;
    this.flashPos = { x: cx, y: cy };
    this.veilT = 0;
  },
  drift() {
    const k = (THEMES[curTheme] && THEMES[curTheme].fx) || 1;   /* 亮色蛋糕少放一点、暗一点 */
    const n = Math.min(pool.length, Math.round(340 * Math.min(1, k)));
    for (let i = 0; i < n; i++) {
      const p = pool[i];
      p.mode = 'drift';
      p.x = rand(0, FW);
      p.y = rand(FH * 0.3, FH * 1.1);
      p.vx = rand(-8, 8);
      p.vy = rand(-26, -9);
      p.a = rand(0.08, 0.45) * Math.min(1, k * 1.1);
      p.aT = p.a;
      p.sc = rand(0.35, 0.8);
    }
    for (let i = n; i < pool.length; i++) { pool[i].mode = 'idle'; pool[i].aT = 0; }
  },
  update(dt, t) {
    fxc.clearRect(0, 0, FW, FH);
    this.veil += (this.veilT - this.veil) * Math.min(1, dt * 2.2);
    if (this.veil > 0.004) {
      const rv = Math.max(FW, FH) * 0.42;
      const vg = fxc.createRadialGradient(this.veilPos.x, this.veilPos.y, 0, this.veilPos.x, this.veilPos.y, rv);
      vg.addColorStop(0, `rgba(3,4,8,${this.veil})`);
      vg.addColorStop(0.55, `rgba(3,4,8,${this.veil * 0.55})`);
      vg.addColorStop(1, 'rgba(3,4,8,0)');
      fxc.fillStyle = vg;
      fxc.fillRect(0, 0, FW, FH);
    }
    fxc.globalCompositeOperation = 'lighter';

    if (this.flash > 0.004) {
      const r = Math.max(FW, FH) * 0.34;
      const g = fxc.createRadialGradient(this.flashPos.x, this.flashPos.y, 0, this.flashPos.x, this.flashPos.y, r);
      g.addColorStop(0, `rgba(255,215,160,${0.16 * this.flash})`);
      g.addColorStop(0.5, `rgba(255,160,80,${0.06 * this.flash})`);
      g.addColorStop(1, 'rgba(255,120,40,0)');
      fxc.fillStyle = g;
      fxc.fillRect(0, 0, FW, FH);
      this.flash *= Math.pow(0.02, dt);
    }

    for (const p of pool) {
      if (p.mode === 'text') {
        const k = 72;
        const damp = Math.pow(0.00035, dt);
        p.vx = (p.vx + (p.tx - p.x) * k * dt) * damp;
        p.vy = (p.vy + (p.ty - p.y) * k * dt) * damp;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.x += Math.sin(t * 1.7 + p.ph) * 0.22;
        p.y += Math.cos(t * 1.4 + p.ph * 1.3) * 0.22;
      } else if (p.mode === 'drift') {
        p.vy += Math.sin(t * 1.2 + p.ph) * 3 * dt;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        if (p.y < -30) { p.y = FH + rand(0, 60); p.x = rand(0, FW); }
      } else {
        const damp = Math.pow(0.12, dt);
        p.vx *= damp; p.vy *= damp;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
      }
      p.a += (p.aT - p.a) * Math.min(1, dt * 3.4);

      if (p.a > 0.012) {
        const sizeK = p.mode === 'text' ? (this.pScale || 1) : 1;
        const s = 13 * p.sc * sizeK * (1 + Math.sin(t * 2.6 + p.ph) * 0.06);
        fxc.globalAlpha = Math.min(1, p.a);
        fxc.drawImage(p.sp, p.x - s / 2, p.y - s / 2, s, s);
      }
    }
    fxc.globalAlpha = 1;
    fxc.globalCompositeOperation = 'source-over';
  }
};

/* ---------------- 镜头 ---------------- */
const SHOTS = {
  letterA: { r: 3.45, hy: 2.05, az: -0.70, ty: 0.28 },
  letterB: { r: 2.42, hy: 1.40, az: -0.05, ty: 0.37 },
  reveal: { r: 2.12, hy: 1.20, az: 0.20, ty: 0.40 },
  count: { r: 2.10, hy: 1.20, az: 0.06, ty: 0.40 },
  wish: { r: 1.98, hy: 1.08, az: -0.06, ty: 0.41 },
  warm: { r: 2.14, hy: 1.08, az: -0.30, ty: 0.41 }
};
const cam = { r: 3.15, hy: 1.95, az: -0.62, ty: 0.30 };
const lookAt = new THREE.Vector3(0, 0.3, 0);
let mouseX = 0, mouseY = 0, tMouseX = 0, tMouseY = 0;

function shotFor() {
  if (stage === 'pre') return SHOTS.letterA;
  if (stage === 'letter') {
    const k = easeInOut(clamp(letterProgress, 0, 1));
    const a = SHOTS.letterA, b = SHOTS.letterB;
    return { r: lerp(a.r, b.r, k), hy: lerp(a.hy, b.hy, k), az: lerp(a.az, b.az, k), ty: lerp(a.ty, b.ty, k) };
  }
  if (stage === 'reveal' || stage === 'pre') return SHOTS.reveal;  if (stage === 'countdown') return SHOTS.count;
  if (stage === 'wish' || stage === 'blow') return SHOTS.wish;
  if (stage === 'warm') {
    const s = SHOTS.warm;
    return { r: s.r - Math.min(0.12, stageTime * 0.01), hy: s.hy, az: s.az + stageTime * 0.012, ty: s.ty };
  }
  return SHOTS.letterA;
}

function updateCamera(dt) {
  const t = shotFor();
  const k = 1 - Math.pow(0.0025, dt);
  cam.r += (t.r - cam.r) * k;
  cam.hy += (t.hy - cam.hy) * k;
  cam.az += (t.az - cam.az) * k * 0.85;
  cam.ty += (t.ty - cam.ty) * k;

  mouseX += (tMouseX - mouseX) * Math.min(1, dt * 2.4);
  mouseY += (tMouseY - mouseY) * Math.min(1, dt * 2.4);

  const breath = Math.sin(time * 0.55) * 0.012;
  const az = cam.az + mouseX * 0.14;
  /* 竖屏（手机）时把镜头拉远，避免蛋糕被裁掉 */
  const ar = Math.max(0.4, camera.aspect);
  const fitR = ar < 1 ? Math.pow(1 / ar, 0.92) : 1;
  /* 高一点的蛋糕自动退远一点，别让顶部装饰顶出画面 */
  const frameK = 1 + Math.max(0, cakeH - 0.78) * 0.55;
  const r = cam.r * fitR * frameK * (1 + breath) + mouseY * 0.06;
  camera.position.set(Math.sin(az) * r, (cam.hy - mouseY * 0.08) * (1 + (fitR - 1) * 0.55) + Math.max(0, cakeH - 0.78) * 0.22, Math.cos(az) * r);
  lookAt.set(mouseX * 0.02, cam.ty + Math.max(0, cakeH - 0.78) * 0.18 + Math.sin(time * 0.4) * 0.004, 0);
  camera.lookAt(lookAt);
}

/* ---------------- 状态机 ---------------- */
let stage = 'pre';
let stageT0 = 0;
let stageTime = 0;
let time = 0;
let letterProgress = 0;
let warmK = 0, warmTarget = 0;
let flameOut = false, flameOutT = 0;
let lit = 1;

function setStage(s) {
  stage = s;
  stageT0 = time;
  stageTime = 0;
}

/* ---------------- 信 ---------------- */
const letterEl = $('#letter');
const letterWrap = $('#letterWrap');
const linesEl = $('#letterLines');
const toEl = $('#letterTo');
const sigEl = $('#letterSig');
const sealEl = $('#letterSeal');
const skipBtn = $('#skipBtn');
const hintEl = $('#hint');
let pEls = [], txEls = [];
let lineIdx = 0, charIdx = 0, typing = false, typeTimer = null, closed = false;
const RAW = [];

const TYPE_SPEED = CFG.typeSpeed || 46;     // 每个字的间隔(ms)
const LINE_GAP = CFG.lineGap || 620;        // 打完一行后停顿
const PAUSE_CHAR = '，。！？、；：,.!?;:';

function buildLetter() {
  toEl.textContent = CFG.to || '';
  RAW.length = 0;
  (CFG.letter || []).forEach((t) => {
    const s = String(t);
    if (s.trim()) RAW.push(s);
  });
  if (!RAW.length) RAW.push('生日快乐。');
  linesEl.innerHTML = RAW.map(() => `<p><span class="tx"></span><i class="caret"></i></p>`).join('');
  sigEl.textContent = CFG.sig || '';
  pEls = Array.from(linesEl.querySelectorAll('p'));
  txEls = pEls.map((p) => p.querySelector('.tx'));
  const name = (CFG.to || '').replace(/^致\s*/, '');
  document.title = name ? `${name} · 生日快乐` : '生日快乐';
}

function keepInView(el) {
  const target = el.offsetTop + el.offsetHeight - linesEl.clientHeight + 22;
  if (target > linesEl.scrollTop) {
    linesEl.scrollTop = Math.min(target, linesEl.scrollHeight - linesEl.clientHeight);
  }
}

function typeNext() {
  if (closed) return;
  if (lineIdx >= pEls.length) { finishLetter(); return; }

  const el = pEls[lineIdx];
  const tx = txEls[lineIdx];
  const full = RAW[lineIdx];

  if (charIdx === 0) {
    el.classList.add('show');
    keepInView(el);
  }

  if (charIdx < full.length) {
    typing = true;
    charIdx++;
    const ch = full[charIdx - 1];
    tx.textContent = full.slice(0, charIdx);
    letterProgress = Math.min(1, (lineIdx + charIdx / full.length) / pEls.length);
    if (charIdx % 3 === 0) keepInView(el);

    let d = TYPE_SPEED * (0.72 + Math.random() * 0.62);
    if (ch === '\n') d += 150;
    else if (PAUSE_CHAR.includes(ch)) d += 300;
    typeTimer = setTimeout(typeNext, d);
  } else {
    typing = false;
    el.classList.add('done');
    letterProgress = Math.min(1, (lineIdx + 1) / pEls.length);
    typeTimer = setTimeout(() => { lineIdx++; charIdx = 0; typeNext(); }, LINE_GAP);
  }
}

function finishLetter() {
  clearTimeout(typeTimer);
  typing = false;
  sigEl.classList.add('show');
  letterProgress = 1;
  typeTimer = setTimeout(() => sealEl.classList.add('show'), 420);
  typeTimer = setTimeout(closeLetter, 2150);
}

function openLetter() {
  setStage('letter');
  letterWrap.classList.add('veil');          /* 先把蛋糕遮住，再让信浮上来 */
  setTimeout(() => letterEl.classList.add('open'), 260);
  setTimeout(() => toEl.classList.add('show'), 950);
  setTimeout(typeNext, 1500);
  setTimeout(() => skipBtn.classList.add('show'), 2300);
}

function closeLetter() {
  if (closed) return;
  closed = true;
  clearTimeout(typeTimer);
  skipBtn.classList.remove('show');
  letterWrap.classList.remove('veil');       /* 信飞走的同一时刻把蛋糕放出来 */
  letterEl.classList.remove('open');
  letterEl.classList.add('closing');
  setTimeout(() => {
    letterWrap.classList.add('gone');
    setStage('reveal');
    FX.flash = 0.3;
    FX.flashPos = { x: FW / 2, y: FH / 2 };
    setTimeout(() => $('#spinHint').classList.add('show'), 1500);
    setTimeout(() => $('#spinHint').classList.remove('show'), 11000);
    setTimeout(startCountdown, 620);
  }, 1150);
}

let countdownStarted = false;
function startCountdown() {
  if (countdownStarted) return;
  countdownStarted = true;
  setStage('countdown');
  document.getElementById('dim').classList.add('on');
  cdT0 = time;
  cdStep = -1;
}

/* ---------------- 倒计时 ---------------- */
let cdT0 = 0, cdStep = -1;
const CD_STEP = 1.05;

function updateCountdown() {
  const el = time - cdT0;
  const idx = Math.min(3, Math.floor(el / CD_STEP));
  if (idx === cdStep) return;
  cdStep = idx;
  if (idx < 3) {
    FX.form(String(3 - idx), { fontSize: Math.min(FW, FH) * 0.50, cy: FH * 0.37, kick: 95, glow: 1, veil: 0.30 });
  } else {
    document.getElementById('dim').classList.remove('on');
    FX.form(CFG.title || '生日快乐', {
      fontSize: Math.min(FW * 0.17, FH * 0.30, 160),
      cy: FH * 0.228, spacing: FW * 0.006, kick: 240, glow: 1.4, veil: 0.22
    });
    setTimeout(enterWish, 1500);
  }
}

/* ---------------- 许愿 / 吹蜡烛 ---------------- */
let blowEnabled = false, micReady = false, blown = false;

function enterWish() {
  if (blown) return;
  setStage('wish');
  blowEnabled = true;
  if (cakeHasCandle) {
    hintEl.textContent = micReady
      ? '对着屏幕吹一口气　·　或点击任意处　·　按住可转动蛋糕'
      : '点击任意处吹灭蜡烛　·　按住拖动可转动蛋糕';
  } else {
    hintEl.textContent = '闭上眼睛许个愿　·　点一下任意处';
  }
  hintEl.classList.add('show');
  if (cakeHasCandle) startMic();
}

function doBlow() {
  if (!blowEnabled || blown) return;
  blown = true;
  blowEnabled = false;
  setStage('blow');
  stopMic();
  hintEl.classList.remove('show');
  $('#micMeter').classList.remove('show');
  if (cakeHasCandle) {
    flameOut = true;
    flameOutT = 0;
    startSmoke();
  }
  FX.burst();
  /* 没有蜡烛就不需要等火焰熄灭 */
  setTimeout(() => { if (CFG.warmAfterBlow !== false) goWarm(); }, cakeHasCandle ? 1150 : 620);
}

function goWarm() {
  setStage('warm');
  warmTarget = 1;
  document.body.classList.add('warm');
  setTimeout(() => { FX.drift(); }, 500);
  setTimeout(showFinale, 2300);
  setTimeout(() => {
    skipBtn.textContent = '重播 ↻';
    skipBtn.classList.add('show');
    skipBtn.onclick = () => replayPage();
  }, 3200);
}

function showFinale() {
  $('#finalTitle').textContent = CFG.title || '生日快乐';
  $('#finalSub').textContent = CFG.sub || '';
  $('#finale').classList.add('show');
}

/* ---------------- 麦克风吹气检测 ---------------- */
let micCtx = null, micStream = null, micAnalyser = null, micBuf = null, blowFrames = 0, ambient = 0.012;
async function startMic() {
  if (micReady || blown) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
  try {
    micStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    });
    micCtx = new (window.AudioContext || window.webkitAudioContext)();
    const src = micCtx.createMediaStreamSource(micStream);
    micAnalyser = micCtx.createAnalyser();
    micAnalyser.fftSize = 512;
    micAnalyser.smoothingTimeConstant = 0.3;
    src.connect(micAnalyser);
    micBuf = new Uint8Array(micAnalyser.fftSize);
    micReady = true;
    $('#micMeter').classList.add('show');
    if (stage === 'wish' && !blown) hintEl.textContent = '对着屏幕吹一口气　·　或点击任意处';
  } catch (e) {
    micReady = false;
  }
}
function stopMic() {
  try { if (micStream) micStream.getTracks().forEach((t) => t.stop()); } catch (e) { }
  try { if (micCtx && micCtx.state === 'running') micCtx.close(); } catch (e) { }
  micStream = null; micCtx = null; micAnalyser = null;
}
function updateMic() {
  if (!micReady || !micAnalyser || blown) return;
  micAnalyser.getByteTimeDomainData(micBuf);
  let sum = 0;
  for (let i = 0; i < micBuf.length; i++) {
    const v = (micBuf[i] - 128) / 128;
    sum += v * v;
  }
  const rms = Math.sqrt(sum / micBuf.length);
  ambient = ambient * 0.97 + Math.min(rms, ambient * 3) * 0.03;
  const thr = Math.max(0.085, ambient * 3.2);
  const bar = $('#micMeter i');
  if (bar) bar.style.width = Math.min(100, (rms / thr) * 100) + '%';
  if (rms > thr) {
    blowFrames++;
    if (blowFrames > 3) { doBlow(); }
  } else {
    blowFrames = Math.max(0, blowFrames - 1);
  }
}

/* ---------------- 火焰 / 烟雾 / 灯光 ---------------- */
function startSmoke() {
  smokeT = 0;
  for (const s of smokePuffs) {
    s.life = 0;
    s.delay = rand(0, 0.6);
    s.sp.visible = false;
    s.sp.material.opacity = 0;
    s.sp.position.copy(flameWorld());
  }
}

function updateFlame(dt) {
  if (!cakeHasCandle) return;      // 没插蜡烛的蛋糕：不跑火焰/烟雾逻辑
  if (flameOut) {
    flameOutT = Math.min(1, flameOutT + dt * 3.2);
    const k = easeOutCubic(flameOutT);
    const w = (1 - k) * (1 + Math.sin(flameOutT * 34) * 0.22 * (1 - k));
    flameCore.scale.set(0.042 * w * 1.25, 0.085 * w, 1);
    flameCore.material.opacity = 1 - k;
    flameHalo.scale.setScalar(0.24 * (1 - k * 0.85));
    flameHalo.material.opacity = 0.72 * (1 - k);
    candleLight.intensity = Math.max(0, 1.5 * (1 - k) * (0.8 + Math.random() * 0.4));
    lit = 1 - k;
    if (flameOutT >= 1) { flameCore.visible = false; flameHalo.visible = false; candleLight.intensity = 0; }
    smokeT += dt;
    for (const s of smokePuffs) {
      if (smokeT < s.delay) continue;
      if (!s.sp.visible && s.life === 0) {
        s.sp.visible = true;
        s.sp.position.copy(flameWorld());
        s.sp.position.y -= 0.005;
        s.sp.scale.setScalar(0.05);
      }
      s.life += dt;
      const L = s.life;
      s.sp.position.x += s.vx * dt + Math.sin(L * 3 + s.delay * 9) * 0.0004;
      s.sp.position.y += s.vy * dt * (1 - Math.min(1, L / 2.2) * 0.62);
      s.sp.position.z += s.vz * dt;
      s.sp.scale.setScalar(0.05 + L * 0.17);
      s.sp.material.opacity = Math.max(0, 0.3 * (1 - L / 2.4)) * Math.min(1, L * 5);
      if (L > 2.5) s.sp.visible = false;
    }
    return;
  }
  const n = Math.sin(time * 12.7) * 0.5 + Math.sin(time * 7.1 + 1.7) * 0.32 + Math.sin(time * 23.3 + 0.4) * 0.18;
  const s = 1 + n * 0.12;
  flameCore.scale.set(0.042 * s, 0.085 * (1.06 + n * 0.16), 1);
  flameHalo.scale.setScalar(0.24 * (1 + n * 0.06));
  flameHalo.material.opacity = 0.62 + n * 0.08;
  flameGroup.position.x = CANDLE.x + Math.sin(time * 5.3) * 0.0016;
  flameGroup.position.y = CANDLE.y + 0.045 + Math.sin(time * 8.1) * 0.0012;
  candleLight.intensity = (1.45 + n * 0.40);
  candleLight.position.set(
    CANDLE.x + Math.sin(time * 6.1) * 0.004,
    CANDLE.y + 0.075,
    CANDLE.z + Math.cos(time * 4.7) * 0.004
  );
}
let smokeT = 0;

/* ---------------- 配色主题：每款蛋糕一套（冷场 / 吹完的暖场） ---------------- */
function pal(o) {
  return {
    bg: new THREE.Color(o.bg),
    skyTint: new THREE.Color(o.skyTint || 0xffffff),
    skyWarm: new THREE.Color(o.skyWarm || 0xffe0c4),
    hemiSky: new THREE.Color(o.hemiSky), hemiGround: new THREE.Color(o.hemiGround), hemiI: o.hemiI,
    key: new THREE.Color(o.key), keyI: o.keyI,
    rim: new THREE.Color(o.rim), rimI: o.rimI,
    fill: new THREE.Color(o.fill), fillI: o.fillI,
    bloom: o.bloom, exposure: o.exposure,
    floor: new THREE.Color(o.floor), floorI: o.floorI,
    table: new THREE.Color(o.table),
    shadow: o.shadow
  };
}

const THEMES = {
  classic: {
    sky: SKY_STOPS,
    cool: {
      bg: 0x070a11, hemiSky: 0x7ea2ff, hemiGround: 0x0b0a10, hemiI: 0.34,
      key: 0xa9c2ff, keyI: 0.78, rim: 0x5f8dff, rimI: 1.05, fill: 0xffd9b0, fillI: 0.15,
      bloom: 0.30, exposure: 1.0, floor: 0xffaa5a, floorI: 0.09, table: 0x101623, shadow: 0.58
    },
    warm: {
      bg: 0x090a0c, hemiSky: 0xffe7d2, hemiGround: 0x241608, hemiI: 0.54,
      key: 0xfff3e6, keyI: 0.86, rim: 0xffbb8c, rimI: 0.62, fill: 0xffd8bb, fillI: 0.26,
      bloom: 0.68, exposure: 1.06, floor: 0xff9a4a, floorI: 0.34, table: 0x221812, shadow: 0.42,
      skyWarm: 0xffe0c4
    },
    css: ['255,188,120', '255,140,60', '70,28,6', '40,12,0', '255,150,60']
  },

  /* 库洛米：粉紫夜色 */
  kuromi: {
    sky: [
      [0.00, '#1a0e2b'],
      [0.42, '#1a0e2b'],
      [0.50, '#1b0f2e'],
      [0.56, '#251242'],
      [0.62, '#331a56'],
      [0.70, '#3c2062'],
      [0.82, '#2c1549'],
      [1.00, '#1a0e2b']
    ],
    cool: {
      bg: 0x1a0e2b, hemiSky: 0xd0b2ff, hemiGround: 0x241234, hemiI: 0.82,
      key: 0xe4d4ff, keyI: 1.44, rim: 0xff86da, rimI: 1.32, fill: 0xffd2ea, fillI: 0.38,
      bloom: 0.42, exposure: 1.12, floor: 0xff6ecb, floorI: 0.20, table: 0x1c1028, shadow: 0.58
    },
    warm: {
      bg: 0x1a0c25, hemiSky: 0xffcfe9, hemiGround: 0x2b0d21, hemiI: 0.50,
      key: 0xffeaf7, keyI: 0.80, rim: 0xff86d2, rimI: 0.50, fill: 0xffcfe6, fillI: 0.18,
      bloom: 0.44, exposure: 1.00, floor: 0xff6fc4, floorI: 0.18, table: 0x23102a, shadow: 0.54,
      skyWarm: 0xffcbe4
    },
    css: ['255,170,222', '206,124,255', '58,16,60', '28,6,34', '255,140,215'],
    vig: ['.12', '.34'],
    wa: 0.45, fx: 0.42
  },

  /* 奶龙：奶酪金 */
  nailong: {
    sky: [
      [0.00, '#1d1409'],
      [0.42, '#1d1409'],
      [0.50, '#1e1509'],
      [0.56, '#291a0a'],
      [0.62, '#38230c'],
      [0.70, '#452b0e'],
      [0.82, '#33200b'],
      [1.00, '#1d1409']
    ],
    cool: {
      bg: 0x1d1409, hemiSky: 0xffdfb0, hemiGround: 0x2a1d0c, hemiI: 0.86,
      key: 0xffe8c2, keyI: 1.48, rim: 0xffa75c, rimI: 1.26, fill: 0xb9d0ff, fillI: 0.30,
      bloom: 0.40, exposure: 1.12, floor: 0xffc266, floorI: 0.20, table: 0x1c1409, shadow: 0.56
    },
    warm: {
      bg: 0x1b1207, hemiSky: 0xffddb4, hemiGround: 0x2d1e0c, hemiI: 0.56,
      key: 0xffeed5, keyI: 0.92, rim: 0xffb072, rimI: 0.54, fill: 0xffd4a8, fillI: 0.20,
      bloom: 0.46, exposure: 1.03, floor: 0xffa94e, floorI: 0.24, table: 0x261a0a, shadow: 0.54,
      skyWarm: 0xffd9b0
    },
    css: ['255,205,140', '255,168,88', '66,42,12', '40,22,4', '255,190,110'],
    vig: ['.12', '.34'],
    wa: 0.45, fx: 0.42
  }
};

let C_COOL = pal(THEMES.classic.cool);
let C_WARM = pal(THEMES.classic.warm);

/* 按主题重刷天空、地光、界面光晕（立刻生效，不等过渡） */
let curTheme = 'classic';
function applyTheme(name) {
  const t = THEMES[name] || THEMES.classic;
  curTheme = THEMES[name] ? name : 'classic';
  C_COOL = pal(t.cool);
  C_WARM = pal(t.warm);

  if (sky.material.map) sky.material.map.dispose();
  sky.material.map = gradientTex(t.sky);
  sky.material.needsUpdate = true;

  const rs = document.documentElement.style;
  rs.setProperty('--w1', t.css[0]);
  rs.setProperty('--w2', t.css[1]);
  rs.setProperty('--v1', t.css[2]);
  rs.setProperty('--v2', t.css[3]);
  rs.setProperty('--g1', t.css[4]);
  rs.setProperty('--va1', t.vig ? t.vig[0] : '.20');
  rs.setProperty('--va2', t.vig ? t.vig[1] : '.42');
  /* 暖光层浓度：亮色蛋糕（粉紫/奶酪金）压暗一点，不然一进暖场就发白 */
  const wa = t.wa ?? 1;
  rs.setProperty('--wa1', (0.17 * wa).toFixed(3));
  rs.setProperty('--wa2', (0.06 * wa).toFixed(3));
  rs.setProperty('--wa3', (0.16 * wa).toFixed(3));

  applyWarmState(easeInOut(warmK));
}

function applyWarmState(k) {
  scene.background.copy(C_COOL.bg).lerp(C_WARM.bg, k);
  scene.fog.color.copy(scene.background);
  sky.material.color.copy(C_COOL.skyTint).lerp(C_WARM.skyWarm, k);
  hemi.color.copy(C_COOL.hemiSky).lerp(C_WARM.hemiSky, k);
  hemi.groundColor.copy(C_COOL.hemiGround).lerp(C_WARM.hemiGround, k);
  hemi.intensity = lerp(C_COOL.hemiI, C_WARM.hemiI, k);
  keyLight.color.copy(C_COOL.key).lerp(C_WARM.key, k);
  keyLight.intensity = lerp(C_COOL.keyI, C_WARM.keyI, k);
  rimLight.color.copy(C_COOL.rim).lerp(C_WARM.rim, k);
  rimLight.intensity = lerp(C_COOL.rimI, C_WARM.rimI, k);
  fillLight.color.copy(C_COOL.fill).lerp(C_WARM.fill, k);
  fillLight.intensity = lerp(C_COOL.fillI, C_WARM.fillI, k);
  bloom.strength = lerp(C_COOL.bloom, C_WARM.bloom, k);
  renderer.toneMappingExposure = lerp(C_COOL.exposure, C_WARM.exposure, k);

  floorGlow.material.color.copy(C_COOL.floor).lerp(C_WARM.floor, k);
  floorGlow.material.opacity = lerp(C_COOL.floorI, C_WARM.floorI, k);
  floorGlow.scale.set(lerp(2.0, 3.4, k), lerp(0.9, 1.8, k), 1);
  shadowBlob.material.opacity = lerp(C_COOL.shadow, C_WARM.shadow, k);
  table.material.color.copy(C_COOL.table).lerp(C_WARM.table, k);
}

function updateWarm(dt) {
  if (warmK === warmTarget) return;
  warmK += (warmTarget - warmK) * Math.min(1, dt * 0.55);
  if (Math.abs(warmK - warmTarget) < 0.002) warmK = warmTarget;
  applyWarmState(easeInOut(warmK));
}

/* ---------------- 模型加载 ---------------- */
const ldBar = $('#ldBar');
const ldText = $('#ldText');

/* ---------------- 蛋糕选择 ---------------- */
const CAKES = [
  {
    id: 'classic', name: '奶油小狗', sub: '经典双层',
    src: './assets/cake_draco.glb', thumb: './preview/cake-classic.png',
    theme: 'classic',
    bakedCandle: true, bakedCandleAt: new THREE.Vector3(-0.088, 0.752, -0.019)
  },
  {
    id: 'kuromi', name: '库洛米', sub: '三层粉紫',
    src: './assets/cakes/kuromi.glb', thumb: './preview/cake-kuromi.png',
    theme: 'kuromi', noCandle: true
  },
  {
    id: 'nailong', name: '奶龙', sub: '奶酪托盘',
    src: './assets/cakes/nailong.glb', thumb: './preview/cake-nailong.png',
    theme: 'nailong', noCandle: true
  }
];
const CAKE_KEY = 'birthday-cake-v1';
const FORCE_KEY = 'birthday-cake-force';
function readCakeId() {
  /* 1) 刚点过重播：用重播那一刻的款式，任何旧记录都不许覆盖它 */
  let f = null;
  try {
    f = sessionStorage.getItem(FORCE_KEY);
    if (f) sessionStorage.removeItem(FORCE_KEY);
  } catch (e) { }
  if (CAKES.some((c) => c.id === f)) return f;

  /* 2) 本机记住的（用户最后一次主动选的）
     3) 地址栏 ?cake=（存储被禁用/被清理时兜底，分享链接也靠它） */
  let v = null;
  try { v = localStorage.getItem(CAKE_KEY); } catch (e) { }
  if (CAKES.some((c) => c.id === v)) return v;

  let q = null;
  try { q = new URL(location.href).searchParams.get('cake'); } catch (e) { }
  if (CAKES.some((c) => c.id === q)) return q;

  if (CAKES.some((c) => c.id === CFG.cake)) return CFG.cake;
  return CAKES[0].id;
}
/* 把当前款式写进地址栏（不刷新），刷新/重播都不会丢 */
function cakeUrl() {
  try {
    const u = new URL(location.href);
    u.searchParams.set('cake', cakeId);
    return u.href;
  } catch (e) {
    return location.href;
  }
}
function syncCakeUrl() {
  try { history.replaceState(null, '', cakeUrl()); } catch (e) { }
}
/* 重播：整页重新走一遍，地址里带着当前蛋糕，所以回来的一定是同一个 */
function replayPage() {
  try { sessionStorage.setItem(FORCE_KEY, cakeId); } catch (e) { }
  try { location.replace(cakeUrl()); } catch (e) { location.reload(); }
}
let cakeId = readCakeId();
let cakeW = 0.98, cakeH = 0.8;     // 当前蛋糕的尺寸（贴合后）
let cakeToken = 0;                 // 防止连点时旧请求覆盖新选择

const dracoLoader = new DRACOLoader();
dracoLoader.setDecoderPath('./vendor/examples/jsm/libs/draco/gltf/');
const gltfLoader = new GLTFLoader().setDRACOLoader(dracoLoader);

/* 换蛋糕时的轻提示 */
const toastEl = $('#cakeToast');
let toastTimer = 0;
function cakeToast(txt, ms) {
  clearTimeout(toastTimer);
  if (!txt) { toastEl.classList.remove('show'); return; }
  toastEl.textContent = txt;
  toastEl.classList.add('show');
  if (ms) toastTimer = setTimeout(() => toastEl.classList.remove('show'), ms);
}

/* 释放旧蛋糕显存 */
function disposeCake(root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    o.geometry?.dispose();
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    mats.forEach((m) => {
      if (!m) return;
      ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap'].forEach((k) => m[k]?.dispose());
      m.dispose();
    });
  });
}

/* 把任意尺寸的模型摆正：水平居中、底面贴桌、宽度与高度各设上限 */
const FIT_W = 0.96;   // 水平最大跨
const FIT_H = 0.86;   // 高度上限（太高会顶出画面）
function fitCake(root) {
  root.position.set(0, 0, 0);
  root.scale.setScalar(1);
  root.updateMatrixWorld(true);

  let box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3());
  const foot = Math.max(size.x, size.z);
  const s = Math.min(
    foot > 1e-5 ? FIT_W / foot : 1,
    size.y > 1e-5 ? FIT_H / size.y : 1
  );
  root.scale.setScalar(s);
  root.updateMatrixWorld(true);

  box.setFromObject(root);
  const c = box.getCenter(new THREE.Vector3());
  root.position.x -= c.x;
  root.position.z -= c.z;
  root.position.y -= box.min.y;
  root.updateMatrixWorld(true);

  box.setFromObject(root);
  cakeW = Math.max(box.max.x - box.min.x, box.max.z - box.min.z);
  cakeH = box.max.y - box.min.y;
  return box;
}

/* 自动找插蜡烛的位置：从正上方扫一圈，只保留「四周都平」的点（真正的蛋糕面），
   再按高度分层，取命中最多的一层，最后在这一层里挑靠前的点。 */
const _ray = new THREE.Raycaster();
const _down = new THREE.Vector3(0, -1, 0);
const SPOT_RINGS = 6, SPOT_ANGLES = 24;
function findCandleSpot(root) {
  const R = cakeW * 0.5;
  const from = new THREE.Vector3();
  const grid = [];
  for (let ri = 0; ri < SPOT_RINGS; ri++) {
    const r = R * (0.4 + ri * 0.1);
    const row = [];
    for (let a = 0; a < SPOT_ANGLES; a++) {
      const ang = (a / SPOT_ANGLES) * Math.PI * 2;
      from.set(Math.sin(ang) * r, cakeH + 0.35, Math.cos(ang) * r);
      _ray.set(from, _down);
      const hits = _ray.intersectObject(root, true);
      row.push(hits.length ? { y: hits[0].point.y, p: hits[0].point.clone(), ang, r } : null);
    }
    grid.push(row);
  }

  const all = [];
  const flat = [];
  for (let ri = 0; ri < SPOT_RINGS; ri++) {
    for (let a = 0; a < SPOT_ANGLES; a++) {
      const c = grid[ri][a];
      if (!c) continue;
      all.push(c);
      let level = 0;
      const nb = [
        ri > 0 ? grid[ri - 1][a] : null,
        ri < SPOT_RINGS - 1 ? grid[ri + 1][a] : null,
        grid[ri][(a + 1) % SPOT_ANGLES],
        grid[ri][(a + SPOT_ANGLES - 1) % SPOT_ANGLES]
      ];
      for (const n of nb) if (n && Math.abs(n.y - c.y) <= 0.015) level++;
      if (level >= 2) flat.push(c);      // 周围有两处也差不多高 → 是平面
    }
  }
  const pool = flat.length >= 6 ? flat : all;
  if (!pool.length) return new THREE.Vector3(0, cakeH, 0);

  /* 按高度分层，取点最多的一层 */
  const bins = new Map();
  for (const it of pool) {
    const k = Math.round(it.y / 0.03);
    let b = bins.get(k);
    if (!b) { b = { y: k * 0.03, pts: [] }; bins.set(k, b); }
    b.pts.push(it);
  }
  const main = [...bins.values()].reduce((x, y) => (y.pts.length > x.pts.length ? y : x));

  /* 这一层里：靠前、别太贴边 */
  let best = null, bestScore = -1e9;
  for (const it of main.pts) {
    const score = Math.cos(it.ang) * 0.9 - Math.abs(it.r / R - 0.62) * 1.2;
    if (score > bestScore) { bestScore = score; best = it; }
  }
  return best.p;
}

/* 给没有自带蜡烛的模型，现场插一根 */
const CANDLE_H = 0.17;
const candleMesh = new THREE.Group();
candleMesh.visible = false;
cakePivot.add(candleMesh);
{
  const waxMat = new THREE.MeshStandardMaterial({ color: 0xfff2df, roughness: 0.55, metalness: 0.0 });
  const waxPink = new THREE.MeshStandardMaterial({ color: 0xffd3d8, roughness: 0.5, metalness: 0.0 });
  const wickMat = new THREE.MeshStandardMaterial({ color: 0x2b2118, roughness: 0.9 });

  const stick = new THREE.Mesh(new THREE.CylinderGeometry(0.0115, 0.0135, CANDLE_H, 20, 1), waxMat);
  stick.position.y = CANDLE_H * 0.5;
  candleMesh.add(stick);

  // 两条螺旋状糖霜纹，让蜡烛不那么素
  for (let i = 0; i < 2; i++) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.0122, 0.0018, 6, 24), waxPink);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = CANDLE_H * (0.30 + i * 0.30);
    candleMesh.add(ring);
  }

  // 顶面一点点凹陷的蜡油
  const top = new THREE.Mesh(new THREE.CylinderGeometry(0.0112, 0.0118, 0.003, 20), waxPink);
  top.position.y = CANDLE_H - 0.0015;
  candleMesh.add(top);

  const wick = new THREE.Mesh(new THREE.CylinderGeometry(0.0009, 0.0009, 0.012, 6), wickMat);
  wick.position.y = CANDLE_H + 0.005;
  candleMesh.add(wick);

  candleMesh.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
}

/* 加载指定蛋糕；first=true 时接管首屏加载条 */
function setCake(id, first) {
  const cfg = CAKES.find((c) => c.id === id) || CAKES[0];
  const token = ++cakeToken;
  cakeId = cfg.id;
  try { localStorage.setItem(CAKE_KEY, cfg.id); } catch (e) { }
  syncCakeUrl();

  /* 换蛋糕的同时把夜色也换掉：粉紫 / 奶酪金 / 原冷蓝 */
  cakeHasCandle = !cfg.noCandle;
  applyTheme(cfg.theme);

  if (!first) cakeToast('正在换蛋糕…');

  gltfLoader.load(cfg.src, (gltf) => {
    if (token !== cakeToken) { disposeCake(gltf.scene); return; }

    if (cakeRoot) { cakePivot.remove(cakeRoot); disposeCake(cakeRoot); }
    cakeRoot = gltf.scene;
    cakeRoot.traverse((o) => {
      if (o.isMesh) {
        const m = o.material;
        m.envMapIntensity = 0.42;
        m.roughness = Math.min(1, (m.roughness ?? 0.6) + 0.06);
        if (m.normalScale) m.normalScale.set(0.65, 0.65);
        m.needsUpdate = true;
        o.frustumCulled = false;
      }
    });
    cakePivot.add(cakeRoot);
    fitCake(cakeRoot);

    /* 蜡烛与烛光 */
    if (!cakeHasCandle) {
      /* 这两款蛋糕不插蜡烛，也不点烛光 */
      candleMesh.visible = false;
      flameGroup.visible = false;
      candleLight.visible = false;
      candleLight.intensity = 0;
    } else if (cfg.bakedCandle) {
      candleMesh.visible = false;
      flameGroup.visible = true;
      candleLight.visible = true;
      /* 模型自带蜡烛：位置按根节点的缩放/平移换算，不掺转盘旋转 */
      const p = cfg.bakedCandleAt.clone().multiplyScalar(cakeRoot.scale.x).add(cakeRoot.position);
      CANDLE.set(p.x, p.y, p.z);
      flameGroup.position.set(CANDLE.x, CANDLE.y + 0.045, CANDLE.z);
      candleLight.position.set(CANDLE.x, CANDLE.y + 0.075, CANDLE.z);
    } else {
      const spot = findCandleSpot(cakeRoot);
      CANDLE.set(spot.x, spot.y + CANDLE_H, spot.z);
      candleMesh.position.set(spot.x, spot.y - 0.002, spot.z);
      candleMesh.visible = true;
      flameGroup.visible = true;
      candleLight.visible = true;
      flameGroup.position.set(CANDLE.x, CANDLE.y + 0.045, CANDLE.z);
      candleLight.position.set(CANDLE.x, CANDLE.y + 0.075, CANDLE.z);
    }

    /* 影子跟着蛋糕变宽 */
    const sw = cakeW * 1.46;
    shadowBlob.scale.set(sw, sw, 1);

    if (first) {
      ldBar.style.width = '100%';
      setTimeout(boot, 260);
    } else {
      document.body.classList.add('ready');
      cakeToast('', 0);
    }
  }, (ev) => {
    if (first && ev.total) {
      const p = clamp(ev.loaded / ev.total, 0, 0.96);
      ldBar.style.width = (p * 100).toFixed(0) + '%';
      ldText.textContent = p < 0.5 ? '正在准备蛋糕…' : (cfg.noCandle ? '正在点灯…' : '正在点亮蜡烛…');
    }
  }, (err) => {
    console.error(err);
    if (first) {
      ldText.textContent = '蛋糕加载失败，请用本地服务器打开（见 README）';
    } else {
      cakeToast('这个蛋糕没加载出来，换一个试试', 2600);
    }
  });
}

/* ---------------- 换蛋糕面板 ---------------- */
const pickerEl = $('#cakePicker');
const ckGrid = $('#ckGrid');
function buildPicker() {
  ckGrid.innerHTML = '';
  CAKES.forEach((c) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'ck-item' + (c.id === cakeId ? ' on' : '');
    const img = document.createElement('img');
    img.src = c.thumb; img.alt = c.name; img.draggable = false;
    const name = document.createElement('span'); name.textContent = c.name;
    const sub = document.createElement('em'); sub.textContent = c.sub;
    b.append(img, name, sub);
    b.addEventListener('click', () => {
      if (c.id === cakeId) { pickerEl.classList.remove('show'); return; }
      setCake(c.id, false);
      buildPicker();
    });
    ckGrid.appendChild(b);
  });
}
function openPicker() {
  buildPicker();
  pickerEl.classList.add('show');
}
$('#cakeBtn').addEventListener('click', openPicker);
$('#ckClose').addEventListener('click', () => pickerEl.classList.remove('show'));
pickerEl.addEventListener('click', (e) => { if (e.target === pickerEl) pickerEl.classList.remove('show'); });

/* ---------------- 音乐 ---------------- */
let actx = null, musicOn = false, musicTimers = [];
const MUSIC_VOL = CFG.musicVolume ?? 0.42;

/* 真·生日歌（维基共享资源 · 公有领域录音），失败则回落到下面的合成旋律 */
const audioEl = new Audio();
audioEl.preload = 'auto';
audioEl.loop = true;
audioEl.volume = 0;
audioEl.src = CFG.musicSrc || './assets/audio/hb.mp3';
let audioOk = true;
audioEl.addEventListener('error', () => { audioOk = false; });

let fadeRaf = 0;
function fadeAudio(to, ms) {
  cancelAnimationFrame(fadeRaf);
  const from = audioEl.volume, t0 = performance.now();
  const step = (now) => {
    const k = Math.min(1, (now - t0) / ms);
    audioEl.volume = Math.max(0, Math.min(1, from + (to - from) * k));
    if (k < 1 && musicOn) fadeRaf = requestAnimationFrame(step);
  };
  fadeRaf = requestAnimationFrame(step);
}

const MELODY = [
  [392.0, 0.5], [392.0, 0.5], [440.0, 1], [392.0, 1], [523.25, 1], [493.88, 2],
  [392.0, 0.5], [392.0, 0.5], [440.0, 1], [392.0, 1], [587.33, 1], [523.25, 2],
  [392.0, 0.5], [392.0, 0.5], [783.99, 1], [659.25, 1], [523.25, 1], [493.88, 1], [440.0, 2],
  [698.46, 0.5], [698.46, 0.5], [659.25, 1], [523.25, 1], [587.33, 1], [523.25, 2.5]
];
const BEAT = 0.40;

function playTone(freq, when, dur, gain = 0.09) {
  const o1 = actx.createOscillator();
  const o2 = actx.createOscillator();
  const g = actx.createGain();
  const lp = actx.createBiquadFilter();
  lp.type = 'lowpass';
  lp.frequency.value = 4200;
  o1.type = 'triangle';
  o2.type = 'sine';
  o1.frequency.value = freq;
  o2.frequency.value = freq * 2.001;
  const g2 = actx.createGain();
  g2.gain.value = 0.22;
  o1.connect(g); o2.connect(g2); g2.connect(g); g.connect(lp);
  lp.connect(actx.destination);
  const t = when;
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(gain, t + 0.012);
  g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.28, dur));
  o1.start(t); o2.start(t);
  o1.stop(t + dur + 0.35); o2.stop(t + dur + 0.35);
}

function scheduleMelody(startAt) {
  let t = startAt;
  for (const [f, d] of MELODY) {
    playTone(f, t, d * BEAT * 1.5);
    t += d * BEAT;
  }
  return t - startAt;
}

function loopMusic() {
  if (!musicOn || !actx) return;
  const dur = scheduleMelody(actx.currentTime + 0.1);
  const id = setTimeout(loopMusic, (dur + 2.6) * 1000);
  musicTimers.push(id);
}

function stopSynth() { musicTimers.forEach(clearTimeout); musicTimers = []; }

function startSynth() {
  if (!actx) actx = new (window.AudioContext || window.webkitAudioContext)();
  if (actx.state === 'suspended') actx.resume();
  loopMusic();
}

function startMusic() {
  if (musicOn) return;
  musicOn = true;
  $('#musicBtn').classList.add('on');
  if (audioOk) {
    audioEl.play().then(() => { fadeAudio(MUSIC_VOL, 2800); })
      .catch(() => { startSynth(); });
  } else {
    startSynth();
  }
}

function stopMusic() {
  musicOn = false;
  $('#musicBtn').classList.remove('on');
  cancelAnimationFrame(fadeRaf);
  if (!audioEl.paused) {
    fadeAudio(0, 520);
    setTimeout(() => { if (!musicOn) audioEl.pause(); }, 600);
  }
  stopSynth();
}

function toggleMusic(on) { if (on) startMusic(); else stopMusic(); }

/* ---------------- 交互 ---------------- */
let firstGesture = false;
function onFirstGesture() {
  if (firstGesture) return;
  firstGesture = true;
  if (CFG.music !== false && !musicOn) toggleMusic(true);
}
document.addEventListener('pointerdown', onFirstGesture);
document.addEventListener('keydown', onFirstGesture);

window.addEventListener('resize', () => {
  const w = window.innerWidth, h = window.innerHeight;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
  composer.setSize(w, h);
  bloom.setSize(w, h);
  resizeFx();
});

window.addEventListener('pointermove', (e) => {
  tMouseX = (e.clientX / window.innerWidth) * 2 - 1;
  tMouseY = (e.clientY / window.innerHeight) * 2 - 1;
});

function advanceLetter() {
  if (stage !== 'letter' || closed) return;
  clearTimeout(typeTimer);
  if (typing) {
    // 一次点击：把这一行直接打完
    const el = pEls[lineIdx], tx = txEls[lineIdx];
    tx.textContent = RAW[lineIdx];
    charIdx = RAW[lineIdx].length;
    typing = false;
    el.classList.add('show', 'done');
    keepInView(el);
    letterProgress = Math.min(1, (lineIdx + 1) / pEls.length);
    typeTimer = setTimeout(() => { lineIdx++; charIdx = 0; typeNext(); }, 240);
  } else if (lineIdx < pEls.length) {
    lineIdx++; charIdx = 0; typeNext();
  } else {
    finishLetter();
  }
}

document.addEventListener('wheel', (e) => {
  if (stage === 'letter' && !closed && e.deltaY > 4) advanceLetter();
}, { passive: true });

document.addEventListener('pointerdown', (e) => {
  if ($('#editor').classList.contains('show')) return;
  if (e.target.closest('#ui') || e.target.closest('#skipBtn') || e.target.closest('#editor')) return;

  if (stage === 'letter' && !closed) { advanceLetter(); return; }

  dragRot = true;
  dragX = e.clientX;
  dragDist = 0;
  lastDx = 0;
  canvasEl.classList.add('grabbing');
  $('#spinHint').classList.remove('show');
});

document.addEventListener('keydown', (e) => {
  if (e.code === 'Space') {
    e.preventDefault();
    if (stage === 'letter') advanceLetter();
    else if (stage === 'wish') doBlow();
  }
});

window.addEventListener('pointermove', (e) => {
  if (!dragRot) return;
  const dx = e.clientX - dragX;
  dragX = e.clientX;
  dragDist += Math.abs(dx);
  lastDx = dx;
  spin += dx * 0.0085;
});

window.addEventListener('pointerup', () => {
  if (!dragRot) return;
  dragRot = false;
  canvasEl.classList.remove('grabbing');
  spinVel = clamp(lastDx * 6, -2.6, 2.6);
  spinHold = 1.15;
  if (dragDist < 8 && stage === 'wish') doBlow();
});

window.addEventListener('pointercancel', () => {
  dragRot = false;
  canvasEl.classList.remove('grabbing');
});

/* 拖拽旋转蛋糕 */
let spin = 0, spinVel = 0, spinHold = 0;
let dragRot = false, dragX = 0, dragDist = 0, lastDx = 0;
const SPIN_SPEED = CFG.spinSpeed ?? 0.075;

function updateSpin(dt) {
  if (!dragRot) {
    if (spinHold > 0) spinHold -= dt;
    else if (stage !== 'letter' && stage !== 'pre') spin += SPIN_SPEED * dt;
    spin += spinVel * dt;
    spinVel *= Math.pow(0.05, dt);
    if (Math.abs(spinVel) < 0.002) spinVel = 0;
  }
  cakePivot.rotation.y = spin;
}

skipBtn.addEventListener('click', () => {
  if (stage === 'letter') {
    pEls.forEach((p, i) => {
      txEls[i].textContent = RAW[i];
      p.classList.add('show', 'done');
    });
    lineIdx = pEls.length;
    letterProgress = 1;
    closeLetter();
  }
});

$('#musicBtn').addEventListener('click', () => {
  toggleMusic(!musicOn);
  $('#musicBtn').classList.toggle('on', musicOn);
});

/* ---------------- 自定义面板 ---------------- */
const ed = $('#editor');
function openEditor() {
  $('#edTo').value = CFG.to || '';
  $('#edLines').value = (CFG.letter || []).join('\n');
  $('#edSig').value = CFG.sig || '';
  $('#edTitle').value = CFG.title || '';
  $('#edSub').value = CFG.sub || '';
  ed.classList.add('show');
}
$('#editBtn').addEventListener('click', openEditor);
$('#edCancel').addEventListener('click', () => ed.classList.remove('show'));
$('#edReset').addEventListener('click', () => {
  localStorage.removeItem('birthday-config-v1');
  replayPage();
});
$('#edSave').addEventListener('click', () => {
  const next = {
    to: $('#edTo').value.trim() || DEFAULTS.to,
    letter: $('#edLines').value.split('\n').map((s) => s.trim()).filter(Boolean),
    sig: $('#edSig').value.trim(),
    title: $('#edTitle').value.trim() || '生日快乐',
    sub: $('#edSub').value.trim()
  };
  if (!next.letter.length) next.letter = ['生日快乐。'];
  localStorage.setItem('birthday-config-v1', JSON.stringify(next));
  replayPage();          /* 带上当前蛋糕，重播后不会变回默认款 */
});
ed.addEventListener('click', (e) => { if (e.target === ed) ed.classList.remove('show'); });

/* ---------------- 启动 / 主循环 ---------------- */
function boot() {
  document.body.classList.add('ready');
  const ld = $('#loading');
  ld.classList.add('hide');
  setTimeout(() => { ld.style.display = 'none'; }, 1000);
  buildLetter();
  buildLetterDeco();
  canvasEl.classList.add('grabbable');
  setTimeout(openLetter, 700);
  if (CFG.music !== false) {
    $('#musicBtn').classList.add('on');
    // 浏览器通常不允许自动播放，失败就等第一次点击/按键
    audioEl.play().then(() => { musicOn = true; fadeAudio(MUSIC_VOL, 3200); }).catch(() => { });
  }
}

let last = performance.now();
function tick(now) {
  const dt = Math.min((now - last) / 1000, 0.05);
  last = now;
  time += dt;
  stageTime = time - stageT0;

  if (stage === 'countdown') updateCountdown();
  if (stage === 'wish') updateMic();

  updateCamera(dt);
  updateSpin(dt);
  updateFlame(dt);
  updateWarm(dt);
  FX.update(dt, time);

  composer.render();
  requestAnimationFrame(tick);
}

buildLetter();
setCake(cakeId, true);
requestAnimationFrame(tick);

/* 调试接口（方便本地快速检查各阶段） */
window.__bd = {
  skipLetter: () => closeLetter(),
  wish: () => enterWish(),
  blow: () => doBlow(),
  form: (t, o) => FX.form(t, o || {}),
  clearFx: () => {
    for (const p of pool) { p.a = 0; p.aT = 0; p.mode = 'idle'; }
    FX.veil = 0; FX.veilT = 0; FX.flash = 0;
  },
  state: () => stage,
  audio: audioEl,
  spin: () => spin,
  cake: () => cakeRoot,
  cakeId: () => cakeId,
  candle: () => CANDLE.clone(),
  hasCandle: () => cakeHasCandle,
  theme: (n) => applyTheme(n),
  themeName: () => curTheme,
  replay: () => replayPage(),
  warmSnap: () => { warmK = warmTarget = 1; applyWarmState(1); },
  size: () => ({ w: cakeW, h: cakeH }),
  _dbg: { THREE, camera, scene, flameGroup, candleLight, renderer, composer, bloom, cakePivot }
};

// 页面隐藏时暂停动画节流（保持简单：不做处理，避免状态错乱）
