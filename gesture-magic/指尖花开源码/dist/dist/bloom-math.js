// Flower layers extend ParticleGarden's flower/core/halo sampling approach.
export const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
export const damp = (a, b, speed, dt) => a + (b - a) * (1 - Math.exp(-speed * dt));

export function handOpenness(hand, aspect = 1) {
  const distance = (a, b) => Math.hypot((a.x - b.x) * aspect, a.y - b.y);
  const palm = distance(hand[0], hand[9]);
  if (palm < 0.015) return 0;
  const reach = [8, 12, 16, 20].reduce((sum, id) => sum + distance(hand[id], hand[0]) / palm, 0) / 4;
  const pinch = distance(hand[4], hand[8]) / palm;
  return clamp((reach - 0.98) / 1.05) * (0.35 + 0.65 * clamp((pinch - 0.12) / 0.7));
}

// Match mirrored landmark coordinates to a CSS object-fit: cover video.
export function palmOnScreen(palm, videoWidth, videoHeight, width, height) {
  const scale = Math.max(width / videoWidth, height / videoHeight);
  return {
    x: 1 - (palm.x * videoWidth * scale - (videoWidth * scale - width) / 2) / width,
    y: (palm.y * videoHeight * scale - (videoHeight * scale - height) / 2) / height
  };
}

export function flowerData(count, random = Math.random) {
  const closed = new Float32Array(count * 3), open = new Float32Array(count * 3);
  const info = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) {
    const k = i * 3, m = i * 4, f = i / count;
    const seed = random(), angle = random() * Math.PI * 2;
    let x, y, z, bx, by, bz, kind, shade, delay;
    if (f < 0.80) {
      const layer = Math.floor(random() * 3), petals = [9, 8, 7][layer];
      const petal = Math.floor(random() * petals);
      const u = Math.pow(random(), 0.72);
      // Concentrate some points into delicate veins, retaining a diffuse petal surface.
      const side = random() < .42
        ? (Math.floor(random() * 5) - 2) * .36 + (random() - .5) * .08
        : random() * 2 - 1;
      const theta = petal / petals * Math.PI * 2 + layer * 0.39;
      const length = [65, 49, 34][layer];
      const width = [15, 13, 10][layer] * Math.pow(Math.sin(Math.PI * u), 0.85);
      const r = 4 + u * length;
      const twist = theta + 0.19 * u * u;
      const lateral = side * width;
      x = Math.cos(twist) * r - Math.sin(twist) * lateral;
      y = Math.sin(twist) * r + Math.cos(twist) * lateral;
      z = layer * 4 + Math.sin(u * Math.PI) * 12 - u * u * [14, 4, -7][layer] + side * side * 6 + (random() - .5) * 1.3;
      const budR = 2 + Math.sin(Math.PI * u) * (8.5 - layer * 1.8);
      bx = Math.cos(theta + side * .28 + u * .4) * budR;
      by = -14 + u * (37 - layer * 5);
      bz = Math.sin(theta + side * .28 + u * .4) * budR;
      kind = 0; shade = clamp(u * .72 + random() * .28); delay = layer * .09;
    } else if (f < .845) {
      const r = Math.sqrt(random()) * 10;
      x = Math.cos(angle) * r; y = Math.sin(angle) * r;
      z = 13 + (1 - r / 10) * 7 + random() * 2;
      bx = x * .38; by = y * .55 - 4; bz = z * .25;
      kind = 1; shade = random(); delay = 0.13;
    } else {
      const r = 36 + Math.pow(random(), .6) * 66;
      x = Math.cos(angle) * r; y = Math.sin(angle) * r * .85;
      z = (random() - .5) * 90;
      bx = x * .48; by = y * .48; bz = z * .6;
      kind = 2; shade = random(); delay = 0;
    }
    closed.set([bx, by, bz], k); open.set([x, y, z], k);
    info.set([seed, kind, shade, delay], m);
  }
  return {closed, open, info};
}
