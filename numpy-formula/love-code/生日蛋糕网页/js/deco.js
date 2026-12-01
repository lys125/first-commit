/* ============================================================
   信件装饰 · 水彩绣球花
   全部用 SVG 程序化生成，不依赖任何图片资源
   ============================================================ */

const NS = 'http://www.w3.org/2000/svg';
const mk = (n, a = {}) => {
  const e = document.createElementNS(NS, n);
  for (const k in a) e.setAttribute(k, a[k]);
  return e;
};

/* 固定种子随机，保证每次打开花型一致 */
function rng(seed) {
  let s = (seed >>> 0) || 1;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

const PETAL = 'M0 0 C -5.3 -2.4 -5.7 -8.4 0 -11 C 5.7 -8.4 5.3 -2.4 0 0 Z';

/* 蓝紫绣球：深 → 中 → 淡 */
const PALETTE = [
  ['#2b3f86', '#4a5fae', '#a9bbdf'],
  ['#3d55a2', '#6b82c6', '#c2d0ee'],
  ['#5d76bd', '#8ea4d8', '#dde5f8'],
  ['#453b96', '#6f68bd', '#c3c0e8']
];

function defsFor(prefix) {
  const d = mk('defs');

  /* 用 userSpaceOnUse 把渐变锁在花心：花瓣根部深、尖端淡 */
  PALETTE.forEach((c, i) => {
    const g = mk('radialGradient', {
      id: `${prefix}-p${i}`,
      gradientUnits: 'userSpaceOnUse',
      cx: 0, cy: 0, r: 10.8
    });
    g.appendChild(mk('stop', { offset: '0%', 'stop-color': c[0], 'stop-opacity': '.96' }));
    g.appendChild(mk('stop', { offset: '46%', 'stop-color': c[1], 'stop-opacity': '.9' }));
    g.appendChild(mk('stop', { offset: '100%', 'stop-color': c[2], 'stop-opacity': '.6' }));
    d.appendChild(g);
  });

  const f = mk('filter', { id: `${prefix}-soft`, x: '-30%', y: '-30%', width: '160%', height: '160%' });
  f.appendChild(mk('feGaussianBlur', { stdDeviation: '1.1' }));
  d.appendChild(f);

  /* 让花团带一点颜料晕开的柔度 */
  const f3 = mk('filter', { id: `${prefix}-paint`, x: '-8%', y: '-8%', width: '116%', height: '116%' });
  f3.appendChild(mk('feGaussianBlur', { stdDeviation: '0.22' }));
  d.appendChild(f3);

  /* 花团底下的颜料积水 */
  const f4 = mk('filter', { id: `${prefix}-pool`, x: '-30%', y: '-30%', width: '160%', height: '160%' });
  f4.appendChild(mk('feGaussianBlur', { stdDeviation: '7' }));
  d.appendChild(f4);

  return d;
}

/* 一朵四瓣小花 */
function floret(prefix, x, y, r, rot, tone, opacity) {
  const g = mk('g', {
    transform: `translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${rot.toFixed(1)}) scale(${(r / 10.6).toFixed(3)})`,
    opacity: opacity.toFixed(2)
  });
  for (let k = 0; k < 4; k++) {
    g.appendChild(mk('path', {
      d: PETAL,
      transform: `rotate(${k * 90 + (rot % 12) * 0.5})`,
      fill: `url(#${prefix}-p${tone})`
    }));
  }
  g.appendChild(mk('circle', { cx: 0, cy: 0, r: 1.5, fill: PALETTE[tone][0], opacity: '.5' }));
  return g;
}

/* 花团 */
function cluster(prefix, opt) {
  const {
    cx = 120, cy = 80, rx = 90, ry = 62, count = 60, seed = 11,
    rMin = 7, rMax = 12.5
  } = opt;
  const rnd = rng(seed);
  const g = mk('g', {});

  for (let i = 0; i < count; i++) {
    const a = rnd() * Math.PI * 2;
    const rr = Math.pow(rnd(), 0.62) * 1.02;
    const x = cx + Math.cos(a) * rr * rx;
    const y = cy + Math.sin(a) * rr * ry;
    const r = (rMax - (rMax - rMin) * rr * 0.5) * (0.84 + rnd() * 0.34);
    /* 中心偏深，外围偏淡，少量紫色点缀 */
    let tone;
    if (rr < 0.45) tone = rnd() < 0.3 ? 3 : 0;
    else if (rr < 0.8) tone = rnd() < 0.45 ? 3 : 1;
    else tone = rnd() < 0.55 ? 2 : 1;
    g.appendChild(floret(prefix, x, y, r, rnd() * 90, tone, 0.62 + rnd() * 0.36));
  }
  return g;
}

/* 叶片 */
function leaf(x, y, len, wid, rot, fill, op = 0.5) {
  return mk('path', {
    d: `M0 0 C ${len * 0.4} ${-wid * 0.95} ${len * 0.9} ${-wid * 0.6} ${len} 0 C ${len * 0.9} ${wid * 0.6} ${len * 0.4} ${wid * 0.95} 0 0 Z`,
    transform: `translate(${x} ${y}) rotate(${rot})`,
    fill,
    opacity: op
  });
}

/* 水彩点彩 */
function splatter(prefix, cx, cy, rx, ry, seed, n = 16) {
  const rnd = rng(seed);
  const g = mk('g', {});
  for (let i = 0; i < n; i++) {
    const a = rnd() * Math.PI * 2;
    const rr = 0.7 + rnd() * 0.55;
    const tone = (rnd() * PALETTE.length) | 0;
    g.appendChild(mk('circle', {
      cx: (cx + Math.cos(a) * rx * rr).toFixed(1),
      cy: (cy + Math.sin(a) * ry * rr).toFixed(1),
      r: (0.7 + rnd() * 2.1).toFixed(2),
      fill: PALETTE[tone][1],
      opacity: (0.14 + rnd() * 0.3).toFixed(2)
    }));
  }
  return g;
}

/* ---------- 右上角花团 ---------- */
export function buildTopCluster(svg, prefix = 'tr') {
  svg.innerHTML = '';
  svg.appendChild(defsFor(prefix));
  const g = mk('g', {});

  /* 枝条与叶（先画，压在花下） */
  const gre = mk('g', { filter: `url(#${prefix}-soft)` });
  gre.appendChild(mk('path', {
    d: 'M52 152 C 82 138 102 118 118 96',
    fill: 'none', stroke: '#93a78a', 'stroke-width': '1.4', 'stroke-linecap': 'round', opacity: '.55'
  }));
  gre.appendChild(leaf(94, 112, 56, 13.5, -32, '#8ea884', 0.62));
  gre.appendChild(leaf(72, 134, 48, 11.5, 2, '#86a07c', 0.56));
  gre.appendChild(leaf(152, 116, 52, 12, 150, '#94ac8a', 0.5));
  g.appendChild(gre);

  g.appendChild(mk('ellipse', { cx: 146, cy: 82, rx: 74, ry: 50, fill: '#6a80c4', opacity: '.10', filter: `url(#${prefix}-pool)` }));
  const cl = mk('g', { filter: `url(#${prefix}-paint)` });
  cl.appendChild(cluster(prefix, { cx: 146, cy: 82, rx: 84, ry: 55, count: 68, seed: 21, rMin: 7.5, rMax: 15.5 }));
  g.appendChild(cl);
  /* 边缘散落的几朵 */
  g.appendChild(floret(prefix, 62, 128, 7, 24, 2, 0.55));
  g.appendChild(floret(prefix, 78, 148, 5.6, 60, 2, 0.45));
  g.appendChild(floret(prefix, 214, 128, 6.4, 12, 1, 0.5));

  g.appendChild(splatter(prefix, 146, 82, 92, 62, 5, 18));

  svg.appendChild(g);
}

/* ---------- 左下角小花枝 ---------- */
export function buildSprig(svg, prefix = 'bl') {
  svg.innerHTML = '';
  svg.appendChild(defsFor(prefix));
  const g = mk('g', {});

  g.appendChild(mk('path', {
    d: 'M30 160 C 34 132 52 112 70 96 C 82 85 90 74 94 62',
    fill: 'none', stroke: '#8ca081', 'stroke-width': '1.5',
    'stroke-linecap': 'round', opacity: '.7'
  }));

  g.appendChild(leaf(66, 108, 42, 11, -42, '#96ab8b', 0.55));
  g.appendChild(leaf(54, 126, 36, 9.5, 16, '#8ca081', 0.5));
  g.appendChild(leaf(42, 150, 30, 8, -20, '#9db094', 0.5));

  g.appendChild(mk('ellipse', { cx: 98, cy: 50, rx: 32, ry: 24, fill: '#6a80c4', opacity: '.10', filter: `url(#${prefix}-pool)` }));
  const cl2 = mk('g', { filter: `url(#${prefix}-paint)` });
  cl2.appendChild(cluster(prefix, { cx: 98, cy: 50, rx: 34, ry: 25, count: 18, seed: 33, rMin: 6, rMax: 11 }));
  g.appendChild(cl2);
  g.appendChild(splatter(prefix, 98, 50, 40, 30, 6, 10));

  svg.appendChild(g);
}

export function buildLetterDeco() {
  const tr = document.getElementById('decoTR');
  const bl = document.getElementById('decoBL');
  if (tr) buildTopCluster(tr, 'tr');
  if (bl) buildSprig(bl, 'bl');
}
