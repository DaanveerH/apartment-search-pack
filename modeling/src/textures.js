// Deterministic, seeded, dependency-free procedural RGBA textures.
// Pure functions returning { width, height, data: Uint8Array } (RGBA, row-major, top-left origin).

const DEFAULT_SIZE = 256;

function hashSeed(seed) {
  if (typeof seed === 'number' && Number.isFinite(seed)) {
    let h = (seed | 0) ^ 0x9e3779b9;
    h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    return (h ^ (h >>> 16)) >>> 0;
  }
  const s = String(seed ?? '0');
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function hash2i(ix, iy, seed) {
  let h = (Math.imul(ix | 0, 374761393) + Math.imul(iy | 0, 668265263) + Math.imul(seed | 0, 1442695041)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clamp01(v) {
  return v <= 0 ? 0 : v >= 1 ? 1 : v;
}

function toByte(v) {
  return v <= 0 ? 0 : v >= 1 ? 255 : (v * 255 + 0.5) | 0;
}

function parseColor(value, fallback) {
  if (typeof value === 'string') {
    const hex = value.trim().replace(/^#/, '');
    if (hex.length === 3) {
      const r = parseInt(hex[0] + hex[0], 16) / 255;
      const g = parseInt(hex[1] + hex[1], 16) / 255;
      const b = parseInt(hex[2] + hex[2], 16) / 255;
      return [r, g, b];
    }
    if (hex.length === 6 || hex.length === 8) {
      const r = parseInt(hex.slice(0, 2), 16) / 255;
      const g = parseInt(hex.slice(2, 4), 16) / 255;
      const b = parseInt(hex.slice(4, 6), 16) / 255;
      return [r, g, b];
    }
  }
  if (Array.isArray(value) || ArrayBuffer.isView(value)) {
    if (value.length >= 3) {
      return [clamp01(Number(value[0])), clamp01(Number(value[1])), clamp01(Number(value[2]))];
    }
  }
  return fallback;
}

function parsePaletteList(list, defaults) {
  if (!Array.isArray(list) || list.length === 0) return defaults;
  return list.map((c, i) => parseColor(c, defaults[i % defaults.length]));
}

function dims(opts = {}) {
  const width = Math.max(1, Math.floor(opts.width ?? opts.size ?? DEFAULT_SIZE));
  const height = Math.max(1, Math.floor(opts.height ?? opts.size ?? DEFAULT_SIZE));
  const seed = hashSeed(opts.seed ?? 1);
  return { width, height, seed };
}

// Tileable periodic value noise grid (precomputed once per octave for fast per-pixel lookups).
function makePeriodicGrid(px, py, seed) {
  const grid = new Float32Array(px * py);
  for (let y = 0; y < py; y++) {
    const row = y * px;
    for (let x = 0; x < px; x++) {
      grid[row + x] = hash2i(x, y, seed);
    }
  }
  return { px, py, grid };
}

function sampleGrid(g, u, v) {
  const { px, py, grid } = g;
  const fx = (u - Math.floor(u)) * px;
  const fy = (v - Math.floor(v)) * py;
  const x0 = Math.floor(fx);
  const y0 = Math.floor(fy);
  const x1 = x0 + 1 >= px ? 0 : x0 + 1;
  const y1 = y0 + 1 >= py ? 0 : y0 + 1;
  const tx = fx - x0;
  const ty = fy - y0;
  const sx = tx * tx * (3 - 2 * tx);
  const sy = ty * ty * (3 - 2 * ty);
  const r0 = y0 * px;
  const r1 = y1 * px;
  const a = grid[r0 + x0] + (grid[r0 + x1] - grid[r0 + x0]) * sx;
  const b = grid[r1 + x0] + (grid[r1 + x1] - grid[r1 + x0]) * sx;
  return a + (b - a) * sy;
}

function makeFbm(seed, baseFreq = 8, octaves = 4, persistence = 0.5) {
  const layers = [];
  let amp = 1;
  let totalAmp = 0;
  for (let i = 0; i < octaves; i++) {
    const freq = Math.max(2, Math.round(baseFreq * (1 << i)));
    layers.push({ grid: makePeriodicGrid(freq, freq, seed + i * 1013), amp });
    totalAmp += amp;
    amp *= persistence;
  }
  const invTotal = 1 / totalAmp;
  return (u, v) => {
    let sum = 0;
    for (let i = 0; i < layers.length; i++) {
      sum += sampleGrid(layers[i].grid, u, v) * layers[i].amp;
    }
    return sum * invTotal;
  };
}

function mix3(a, b, t, out) {
  out[0] = a[0] + (b[0] - a[0]) * t;
  out[1] = a[1] + (b[1] - a[1]) * t;
  out[2] = a[2] + (b[2] - a[2]) * t;
  return out;
}

export function noiseTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const octaves = Math.max(1, Math.min(6, Math.floor(opts.octaves ?? 4)));
  const baseFreq = Math.max(2, Math.floor(opts.baseFreq ?? 8));
  const persistence = opts.persistence ?? 0.5;
  const pal = opts.palette || {};
  const low = parseColor(Array.isArray(pal) ? pal[0] : pal.low, [0.12, 0.12, 0.12]);
  const high = parseColor(Array.isArray(pal) ? pal[1] : pal.high, [0.96, 0.96, 0.96]);

  const fbm = makeFbm(seed, baseFreq, octaves, persistence);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const c = [0, 0, 0];

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    for (let x = 0; x < width; x++) {
      const n = fbm((x + 0.5) * invW, v);
      mix3(low, high, n, c);
      data[idx++] = toByte(c[0]);
      data[idx++] = toByte(c[1]);
      data[idx++] = toByte(c[2]);
      data[idx++] = 255;
    }
  }
  return { width, height, data };
}

export function brickTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const rows = Math.max(2, Math.floor(opts.rows ?? 16));
  const cols = Math.max(2, Math.floor(opts.cols ?? 8));
  const mortar = clamp01(opts.mortar ?? 0.08);
  const pal = opts.palette || {};
  const defaultBricks = [
    [0.78, 0.43, 0.31],
    [0.72, 0.38, 0.27],
    [0.83, 0.49, 0.36],
    [0.65, 0.35, 0.26],
  ];
  const bricks = parsePaletteList(Array.isArray(pal) ? pal : pal.bricks, defaultBricks);
  const mortarCol = parseColor(pal.mortar, [0.78, 0.75, 0.70]);

  const grain = makeFbm(seed ^ 0x13579bdf, 16, 3, 0.55);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const mortarY = mortar;
  const mortarX = mortar * (cols / rows);

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    const rowF = v * rows;
    const row = Math.floor(rowF) % rows;
    const fy = rowF - Math.floor(rowF);
    const offset = (row & 1) ? 0.5 : 0;

    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const colF = u * cols + offset;
      const col = ((Math.floor(colF) % cols) + cols) % cols;
      const fx = colF - Math.floor(colF);

      const g = grain(u, v);
      const isMortar = fy < mortarY || fy > 1 - mortarY * 0.5 || fx < mortarX || fx > 1 - mortarX * 0.5;
      if (isMortar) {
        const shade = 0.86 + g * 0.24;
        data[idx++] = toByte(mortarCol[0] * shade);
        data[idx++] = toByte(mortarCol[1] * shade);
        data[idx++] = toByte(mortarCol[2] * shade);
        data[idx++] = 255;
      } else {
        const pick = hash2i(col, row, seed);
        const base = bricks[Math.floor(pick * bricks.length) % bricks.length];
        const tone = 0.90 + hash2i(col + 37, row + 71, seed) * 0.20;
        // Subtle top lip highlight and bottom mortar shadow
        const bevel = fy < mortarY + 0.12 ? 1.06 : fy > 0.84 ? 0.91 : 1.0;
        const grit = 0.88 + g * 0.24;
        const m = tone * bevel * grit;
        data[idx++] = toByte(base[0] * m);
        data[idx++] = toByte(base[1] * m);
        data[idx++] = toByte(base[2] * m);
        data[idx++] = 255;
      }
    }
  }
  return { width, height, data };
}

export function stoneTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const rows = Math.max(2, Math.floor(opts.rows ?? 8));
  const cols = Math.max(2, Math.floor(opts.cols ?? 4));
  const mortar = clamp01(opts.mortar ?? 0.045);
  const pal = opts.palette || {};
  const defaultStones = [
    [0.80, 0.77, 0.71],
    [0.74, 0.71, 0.65],
    [0.85, 0.82, 0.75],
    [0.69, 0.66, 0.61],
  ];
  const stones = parsePaletteList(Array.isArray(pal) ? pal : pal.stones, defaultStones);
  const mortarCol = parseColor(pal.mortar, [0.58, 0.56, 0.52]);

  const rand = mulberry32(seed ^ 0x2468ace1);
  // Precompute variable block splits per row so every course tiles cleanly across [0, 1).
  const rowSplits = [];
  for (let r = 0; r < rows; r++) {
    const weights = [];
    let sum = 0;
    for (let c = 0; c < cols; c++) {
      const w = 0.65 + rand() * 0.7;
      weights.push(w);
      sum += w;
    }
    const edges = [0];
    let acc = 0;
    for (let c = 0; c < cols; c++) {
      acc += weights[c] / sum;
      edges.push(acc);
    }
    edges[cols] = 1;
    rowSplits.push({ edges, shift: rand() });
  }

  const mottle = makeFbm(seed ^ 0x55aa55aa, 8, 4, 0.55);
  const fine = makePeriodicGrid(32, 32, seed ^ 0x33cc33cc);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const seamX = mortar * (cols / rows);

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    const rowF = v * rows;
    const row = Math.floor(rowF) % rows;
    const fy = rowF - Math.floor(rowF);
    const { edges, shift } = rowSplits[row];

    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const us = (u + shift) % 1;
      let col = cols - 1;
      for (let c = 0; c < cols; c++) {
        if (us < edges[c + 1]) {
          col = c;
          break;
        }
      }
      const span = edges[col + 1] - edges[col];
      const fx = (us - edges[col]) / span;

      const m = mottle(u, v);
      const f = sampleGrid(fine, u, v);
      const isSeam = fy < mortar || fy > 1 - mortar * 0.5 || fx * span < seamX || (1 - fx) * span < seamX * 0.5;
      if (isSeam) {
        const s = 0.85 + m * 0.25;
        data[idx++] = toByte(mortarCol[0] * s);
        data[idx++] = toByte(mortarCol[1] * s);
        data[idx++] = toByte(mortarCol[2] * s);
        data[idx++] = 255;
      } else {
        const pick = hash2i(col, row, seed);
        const base = stones[Math.floor(pick * stones.length) % stones.length];
        const blockTint = 0.92 + hash2i(col + 19, row + 53, seed) * 0.16;
        const bevel = fy < mortar + 0.08 ? 1.05 : fy > 0.90 ? 0.92 : 1.0;
        const grain = 0.86 + m * 0.20 + (f - 0.5) * 0.08;
        const k = blockTint * bevel * grain;
        data[idx++] = toByte(base[0] * k);
        data[idx++] = toByte(base[1] * k);
        data[idx++] = toByte(base[2] * k);
        data[idx++] = 255;
      }
    }
  }
  return { width, height, data };
}

export function glassTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const cols = Math.max(1, Math.floor(opts.cols ?? 8));
  const rows = Math.max(1, Math.floor(opts.rows ?? 8));
  const mullion = clamp01(opts.mullion ?? 0.08);
  const litRatio = clamp01(opts.litRatio ?? 0.24);
  const pal = opts.palette || {};
  const frameCol = parseColor(pal.mullion, [0.22, 0.27, 0.32]);
  const glassTop = parseColor(pal.sky, [0.76, 0.90, 0.97]);
  const glassBot = parseColor(pal.glass, [0.36, 0.58, 0.72]);
  const litCol = parseColor(pal.lit, [0.99, 0.87, 0.58]);
  const spandrelCol = parseColor(pal.spandrel, [0.30, 0.42, 0.50]);

  const reflNoise = makePeriodicGrid(16, 16, seed ^ 0x7711aa33);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const c = [0, 0, 0];

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    const rowF = v * rows;
    const row = Math.floor(rowF) % rows;
    const fy = rowF - Math.floor(rowF);

    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const colF = u * cols;
      const col = Math.floor(colF) % cols;
      const fx = colF - Math.floor(colF);

      const isFrame = fx < mullion || fx > 1 - mullion * 0.5 || fy < mullion || fy > 1 - mullion * 0.5;
      if (isFrame) {
        const rim = (fx < mullion * 0.4 || fy < mullion * 0.4) ? 1.15 : 0.92;
        data[idx++] = toByte(frameCol[0] * rim);
        data[idx++] = toByte(frameCol[1] * rim);
        data[idx++] = toByte(frameCol[2] * rim);
        data[idx++] = 255;
      } else if (fy > 0.78) {
        // Horizontal spandrel band at floor slab level
        const g = 0.92 + sampleGrid(reflNoise, u, v) * 0.14;
        data[idx++] = toByte(spandrelCol[0] * g);
        data[idx++] = toByte(spandrelCol[1] * g);
        data[idx++] = toByte(spandrelCol[2] * g);
        data[idx++] = 255;
      } else {
        const paneSeed = hash2i(col, row, seed);
        const lit = paneSeed < litRatio;
        const paneY = (fy - mullion) / Math.max(0.01, 0.78 - mullion);
        const streak = 0.5 + 0.5 * Math.sin((u * 3 + v * 2 + sampleGrid(reflNoise, u, v) * 0.4) * Math.PI * 2);
        if (lit) {
          const glow = 0.78 + 0.22 * (1 - paneY) + (hash2i(col + 13, row + 29, seed) - 0.5) * 0.14;
          const blind = paneY < 0.22 ? 0.84 : 1.0;
          data[idx++] = toByte(litCol[0] * glow * blind);
          data[idx++] = toByte(litCol[1] * glow * blind);
          data[idx++] = toByte(litCol[2] * glow * blind);
          data[idx++] = 255;
        } else {
          const skyMix = clamp01(1 - paneY * 0.75 + streak * 0.18 + (hash2i(col + 7, row + 41, seed) - 0.5) * 0.16);
          mix3(glassBot, glassTop, skyMix, c);
          const sheen = 0.92 + streak * 0.16;
          data[idx++] = toByte(c[0] * sheen);
          data[idx++] = toByte(c[1] * sheen);
          data[idx++] = toByte(c[2] * sheen);
          data[idx++] = 255;
        }
      }
    }
  }
  return { width, height, data };
}

export function plasterTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const pal = opts.palette || {};
  const base = parseColor(Array.isArray(pal) ? pal[0] : pal.base, [0.91, 0.88, 0.82]);
  const warm = parseColor(Array.isArray(pal) ? pal[1] : pal.accent, [0.83, 0.79, 0.72]);

  const broad = makeFbm(seed ^ 0x11223344, 6, 3, 0.55);
  const trowel = makePeriodicGrid(24, 12, seed ^ 0x55667788);
  const grit = makePeriodicGrid(64, 64, seed ^ 0x99aabbcc);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const c = [0, 0, 0];

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const b = broad(u, v);
      const t = sampleGrid(trowel, u, v);
      const g = sampleGrid(grit, u, v);
      mix3(warm, base, clamp01(b * 0.7 + t * 0.3), c);
      const micro = 0.94 + (g - 0.5) * 0.10 + (t - 0.5) * 0.05;
      data[idx++] = toByte(c[0] * micro);
      data[idx++] = toByte(c[1] * micro);
      data[idx++] = toByte(c[2] * micro);
      data[idx++] = 255;
    }
  }
  return { width, height, data };
}

export function concreteTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const panels = Math.max(1, Math.floor(opts.panels ?? 4));
  const pal = opts.palette || {};
  const base = parseColor(Array.isArray(pal) ? pal[0] : pal.base, [0.76, 0.76, 0.74]);
  const dark = parseColor(Array.isArray(pal) ? pal[1] : pal.dark, [0.60, 0.61, 0.60]);

  const mottle = makeFbm(seed ^ 0x31415926, 8, 4, 0.58);
  const streaks = makePeriodicGrid(32, 6, seed ^ 0x27182818);
  const speckle = makePeriodicGrid(64, 64, seed ^ 0x16180339);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const c = [0, 0, 0];

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    const py = (v * panels) % 1;
    const isHSeam = py < 0.018 || py > 0.985;

    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const px = (u * panels) % 1;
      const isVSeam = px < 0.018 || px > 0.985;

      const m = mottle(u, v);
      const st = sampleGrid(streaks, u, v);
      const sp = sampleGrid(speckle, u, v);

      // Tie-rod dimples near panel quarter points
      const dx = Math.min(Math.abs(px - 0.25), Math.abs(px - 0.75));
      const dy = Math.abs(py - 0.5);
      const isTie = dx * dx + dy * dy < 0.00055;

      mix3(dark, base, clamp01(m * 0.72 + st * 0.28), c);
      let k = 0.92 + (sp - 0.5) * 0.14;
      if (isHSeam || isVSeam) k *= 0.76;
      else if (isTie) k *= 0.68;

      data[idx++] = toByte(c[0] * k);
      data[idx++] = toByte(c[1] * k);
      data[idx++] = toByte(c[2] * k);
      data[idx++] = 255;
    }
  }
  return { width, height, data };
}

export function waterTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const waves = Math.max(2, Math.floor(opts.waves ?? 6));
  const pal = opts.palette || {};
  const deep = parseColor(Array.isArray(pal) ? pal[0] : pal.deep, [0.36, 0.53, 0.61]);
  const shallow = parseColor(Array.isArray(pal) ? pal[1] : pal.shallow, [0.58, 0.72, 0.78]);
  const crestCol = parseColor(Array.isArray(pal) ? pal[2] : pal.crest, [0.88, 0.95, 0.98]);

  const rand = mulberry32(seed ^ 0x4a5b6c7d);
  const p1 = rand() * Math.PI * 2;
  const p2 = rand() * Math.PI * 2;
  const p3 = rand() * Math.PI * 2;
  const ripple = makeFbm(seed ^ 0x89abcdef, 12, 3, 0.5);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const twoPi = Math.PI * 2;
  const c = [0, 0, 0];

  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const r = ripple(u, v);
      // Periodic multi-directional wave height and analytic slope (normal-ish shading)
      const a1 = twoPi * (u * 2 + v * waves) + p1 + r * 1.4;
      const a2 = twoPi * (-u * 3 + v * (waves + 2)) + p2;
      const a3 = twoPi * (u * (waves * 2) - v * 4) + p3;
      const h = 0.5 + 0.25 * Math.sin(a1) + 0.16 * Math.sin(a2) + 0.09 * Math.sin(a3);
      const slope = 0.55 * Math.cos(a1) + 0.35 * Math.cos(a2) + 0.18 * Math.cos(a3);
      const specular = Math.pow(Math.max(0, slope * 0.55 + 0.45), 6) * (0.45 + 0.55 * r);

      mix3(deep, shallow, clamp01(h * 0.75 + r * 0.25), c);
      const highlight = clamp01(specular * 0.55);
      mix3(c, crestCol, highlight, c);

      data[idx++] = toByte(c[0]);
      data[idx++] = toByte(c[1]);
      data[idx++] = toByte(c[2]);
      data[idx++] = 255;
    }
  }
  return { width, height, data };
}

export function foliageTexture(opts = {}) {
  const { width, height, seed } = dims(opts);
  const clusters = Math.max(16, Math.floor(opts.clusters ?? 96));
  const pal = opts.palette || {};
  const shade = parseColor(Array.isArray(pal) ? pal[0] : pal.shade, [0.22, 0.36, 0.21]);
  const mid = parseColor(Array.isArray(pal) ? pal[1] : pal.mid, [0.38, 0.55, 0.31]);
  const sunlit = parseColor(Array.isArray(pal) ? pal[2] : pal.sunlit, [0.58, 0.72, 0.40]);

  const rand = mulberry32(seed ^ 0x61728394);
  const canopy = makeFbm(seed ^ 0x19283746, 10, 3, 0.55);
  const fine = makePeriodicGrid(48, 48, seed ^ 0x56473829);
  const data = new Uint8Array(width * height * 4);
  const invW = 1 / width;
  const invH = 1 / height;
  const c = [0, 0, 0];

  // Base canopy fill
  let idx = 0;
  for (let y = 0; y < height; y++) {
    const v = (y + 0.5) * invH;
    for (let x = 0; x < width; x++) {
      const u = (x + 0.5) * invW;
      const n = canopy(u, v) * 0.7 + sampleGrid(fine, u, v) * 0.3;
      if (n < 0.5) mix3(shade, mid, n * 2, c);
      else mix3(mid, sunlit, (n - 0.5) * 2, c);
      data[idx++] = toByte(c[0]);
      data[idx++] = toByte(c[1]);
      data[idx++] = toByte(c[2]);
      data[idx++] = 255;
    }
  }

  // Stamp tiled leaf-cluster dabs for crisp dappled foliage
  for (let i = 0; i < clusters; i++) {
    const cx = rand() * width;
    const cy = rand() * height;
    const rx = (0.025 + rand() * 0.045) * width;
    const ry = (0.020 + rand() * 0.038) * height;
    const tone = rand();
    if (tone < 0.35) mix3(shade, mid, tone / 0.35, c);
    else mix3(mid, sunlit, (tone - 0.35) / 0.65, c);
    const cr = toByte(c[0]);
    const cg = toByte(c[1]);
    const cb = toByte(c[2]);

    const xMin = Math.floor(cx - rx);
    const xMax = Math.ceil(cx + rx);
    const yMin = Math.floor(cy - ry);
    const yMax = Math.ceil(cy + ry);
    const invRx2 = 1 / (rx * rx);
    const invRy2 = 1 / (ry * ry);

    for (let py = yMin; py <= yMax; py++) {
      const dy = py - cy;
      const dy2 = dy * dy * invRy2;
      if (dy2 > 1) continue;
      const wy = ((py % height) + height) % height;
      const rowOff = wy * width;
      for (let px = xMin; px <= xMax; px++) {
        const dx = px - cx;
        const d2 = dx * dx * invRx2 + dy2;
        if (d2 > 1) continue;
        const wx = ((px % width) + width) % width;
        const o = (rowOff + wx) * 4;
        const blend = (1 - d2) * 0.72;
        const invB = 1 - blend;
        data[o] = (data[o] * invB + cr * blend + 0.5) | 0;
        data[o + 1] = (data[o + 1] * invB + cg * blend + 0.5) | 0;
        data[o + 2] = (data[o + 2] * invB + cb * blend + 0.5) | 0;
      }
    }
  }
  return { width, height, data };
}
