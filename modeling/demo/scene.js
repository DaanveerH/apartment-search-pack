// Data-driven code-modeled waterfront city scene builder and browser demo entry point.
// Pure buildScene({ surroundings, ground }, { quality }) is Node-testable with zero DOM usage.

import { extrude, merge, transform, bounds, triangleCount } from '../src/part.js';
import { paint, projectUV, bakeVertexAO, applyAO } from '../src/paint.js';
import {
  rowhouse,
  block,
  waterTower,
  streetTree,
  streetLamp,
  vaultDomeWorks,
  suspensionBridge,
  groundPlane,
  waterPlane,
} from '../src/generators.js';
import {
  brickTexture,
  stoneTexture,
  glassTexture,
  plasterTexture,
  concreteTexture,
  waterTexture,
  foliageTexture,
  noiseTexture,
} from '../src/textures.js';

const EARTH_CIRCUMFERENCE = 40075016.686;
const DEG = Math.PI / 180;

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function createProjection(lat, lng) {
  const mx = (lo) => (lo + 180) / 360;
  const my = (la) => (1 - Math.asinh(Math.tan(la * DEG)) / Math.PI) / 2;
  const ox = mx(lng);
  const oy = my(lat);
  const unit = 1 / (EARTH_CIRCUMFERENCE * Math.cos(lat * DEG));
  // Right-handed Y-up: +X east, +Y up, +Z south
  return (lo, la) => [(mx(lo) - ox) / unit, (my(la) - oy) / unit];
}

function outerRing(geometry) {
  if (!geometry) return null;
  if (geometry.type === 'Polygon' && Array.isArray(geometry.coordinates?.[0])) {
    return geometry.coordinates[0];
  }
  if (geometry.type === 'MultiPolygon' && Array.isArray(geometry.coordinates?.[0]?.[0])) {
    return geometry.coordinates[0][0];
  }
  return null;
}

function ringCentroidLngLat(ring) {
  const n = ring.length > 1 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]
    ? ring.length - 1
    : ring.length;
  let lng = 0;
  let lat = 0;
  for (let i = 0; i < n; i++) {
    lng += ring[i][0];
    lat += ring[i][1];
  }
  return [lng / Math.max(1, n), lat / Math.max(1, n)];
}

function cleanRingXZ(ring, toXZ) {
  const pts = [];
  for (let i = 0; i < ring.length; i++) {
    const p = toXZ(ring[i][0], ring[i][1]);
    const prev = pts[pts.length - 1];
    if (!prev || Math.hypot(p[0] - prev[0], p[1] - prev[1]) > 0.15) {
      pts.push(p);
    }
  }
  while (pts.length > 2 && Math.hypot(pts[0][0] - pts[pts.length - 1][0], pts[0][1] - pts[pts.length - 1][1]) < 0.15) {
    pts.pop();
  }
  return pts;
}

function orientedFootprint(pts) {
  let cx = 0;
  let cz = 0;
  for (let i = 0; i < pts.length; i++) {
    cx += pts[i][0];
    cz += pts[i][1];
  }
  cx /= pts.length;
  cz /= pts.length;

  let bestLen = 0;
  let angle = 0;
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    const dx = b[0] - a[0];
    const dz = b[1] - a[1];
    const len = Math.hypot(dx, dz);
    if (len > bestLen) {
      bestLen = len;
      angle = Math.atan2(dz, dx);
    }
  }

  const ca = Math.cos(-angle);
  const sa = Math.sin(-angle);
  let minU = Infinity;
  let maxU = -Infinity;
  let minV = Infinity;
  let maxV = -Infinity;
  for (let i = 0; i < pts.length; i++) {
    const rx = pts[i][0] - cx;
    const rz = pts[i][1] - cz;
    const u = rx * ca - rz * sa;
    const v = rx * sa + rz * ca;
    if (u < minU) minU = u;
    if (u > maxU) maxU = u;
    if (v < minV) minV = v;
    if (v > maxV) maxV = v;
  }

  return {
    cx,
    cz,
    width: Math.max(2, maxU - minU),
    depth: Math.max(2, maxV - minV),
    angle,
  };
}

function pointInRingXZ(x, z, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const zi = ring[i][1];
    const xj = ring[j][0];
    const zj = ring[j][1];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

function clipRingRadius(pts, maxRadius) {
  let inside = false;
  for (let i = 0; i < pts.length; i++) {
    if (Math.hypot(pts[i][0], pts[i][1]) <= maxRadius) {
      inside = true;
      break;
    }
  }
  if (!inside) return null;
  return pts.map(([x, z]) => {
    const r = Math.hypot(x, z);
    if (r <= maxRadius) return [x, z];
    const s = maxRadius / r;
    return [x * s, z * s];
  });
}

function pickSceneOrigin(surroundings) {
  const features = surroundings?.features || [];
  // Prefer the elevated glass vault cluster as the focal waterfront origin when present
  const elevatedGlass = [];
  for (const f of features) {
    const p = f.properties || {};
    if (p.material === 'glass' && Number(p.base_m) > 20) {
      const ring = outerRing(f.geometry);
      if (ring && ring.length >= 3) elevatedGlass.push(ringCentroidLngLat(ring));
    }
  }
  if (elevatedGlass.length > 0) {
    let lng = 0;
    let lat = 0;
    for (const c of elevatedGlass) {
      lng += c[0];
      lat += c[1];
    }
    return { lat: lat / elevatedGlass.length, lng: lng / elevatedGlass.length };
  }

  // Fallback: median centroid of all surroundings features
  const lngs = [];
  const lats = [];
  for (const f of features) {
    const ring = outerRing(f.geometry);
    if (ring && ring.length >= 3) {
      const [lo, la] = ringCentroidLngLat(ring);
      lngs.push(lo);
      lats.push(la);
    }
  }
  if (lngs.length === 0) return { lat: 0, lng: 0 };
  lngs.sort((a, b) => a - b);
  lats.sort((a, b) => a - b);
  return { lat: lats[Math.floor(lats.length / 2)], lng: lngs[Math.floor(lngs.length / 2)] };
}

function detectVaultComplex(records) {
  const glassTiers = records.filter((r) => r.material === 'glass' && r.base > 20);
  if (glassTiers.length < 3) return null;

  let cx = 0;
  let cz = 0;
  let maxH = 0;
  let minBase = Infinity;
  for (const t of glassTiers) {
    cx += t.fp.cx;
    cz += t.fp.cz;
    if (t.height > maxH) maxH = t.height;
    if (t.base < minBase) minBase = t.base;
  }
  cx /= glassTiers.length;
  cz /= glassTiers.length;

  // Find the primary brick shell directly underneath the glass vault tiers
  let shell = null;
  let bestScore = Infinity;
  for (const r of records) {
    if (r.material !== 'brick' || r.base > 1 || r.height < 25) continue;
    const d = Math.hypot(r.fp.cx - cx, r.fp.cz - cz);
    if (d < 45 && d < bestScore) {
      bestScore = d;
      shell = r;
    }
  }

  const centerX = shell ? shell.fp.cx : cx;
  const centerZ = shell ? shell.fp.cz : cz;
  // Each stepped glass tier's long axis runs along the barrel-vault ridge.
  const ridgeAngle = glassTiers[0].fp.angle;
  let width = 52;
  let depth = 68;
  if (shell) {
    const ca = Math.cos(-ridgeAngle);
    const sa = Math.sin(-ridgeAngle);
    let minU = Infinity, maxU = -Infinity, minV = Infinity, maxV = -Infinity;
    for (const [px, pz] of shell.pts) {
      const rx = px - centerX;
      const rz = pz - centerZ;
      const u = rx * ca - rz * sa;
      const v = rx * sa + rz * ca;
      if (u < minU) minU = u;
      if (u > maxU) maxU = u;
      if (v < minV) minV = v;
      if (v > maxV) maxV = v;
    }
    width = Math.max(20, maxU - minU);
    depth = Math.max(20, maxV - minV);
  }
  const baseHeight = shell ? shell.height : minBase;

  const absorbed = new Set();
  for (const r of records) {
    const dist = Math.hypot(r.fp.cx - centerX, r.fp.cz - centerZ);
    if (r.material === 'glass' && r.base > 20 && dist < 70) absorbed.add(r.index);
    else if (r.material === 'brick' && dist < 62 && r.height >= 20) absorbed.add(r.index);
  }

  return {
    cx: centerX,
    cz: centerZ,
    width,
    depth,
    baseHeight,
    height: maxH,
    angle: ridgeAngle,
    absorbed,
  };
}

function detectSuspensionBridge(records) {
  const towers = records.filter((r) => r.material === 'steel' && r.height >= 75 && r.base <= 1);
  if (towers.length < 2) return null;

  // Split tower legs into two piers by farthest pair
  let farA = towers[0];
  let farB = towers[1];
  let bestDist = 0;
  for (let i = 0; i < towers.length; i++) {
    for (let j = i + 1; j < towers.length; j++) {
      const d = Math.hypot(towers[i].fp.cx - towers[j].fp.cx, towers[i].fp.cz - towers[j].fp.cz);
      if (d > bestDist) {
        bestDist = d;
        farA = towers[i];
        farB = towers[j];
      }
    }
  }
  if (bestDist < 120) return null;

  const pierA = [];
  const pierB = [];
  for (const t of towers) {
    const da = Math.hypot(t.fp.cx - farA.fp.cx, t.fp.cz - farA.fp.cz);
    const db = Math.hypot(t.fp.cx - farB.fp.cx, t.fp.cz - farB.fp.cz);
    if (da <= db) pierA.push(t);
    else pierB.push(t);
  }

  const avg = (list) => ({
    x: list.reduce((s, r) => s + r.fp.cx, 0) / list.length,
    z: list.reduce((s, r) => s + r.fp.cz, 0) / list.length,
    h: Math.max(...list.map((r) => r.height)),
  });

  const a = avg(pierA);
  const b = avg(pierB);
  const dx = b.x - a.x;
  const dz = b.z - a.z;
  const mainSpan = Math.hypot(dx, dz);
  const angle = Math.atan2(dz, dx);
  const mx = (a.x + b.x) * 0.5;
  const mz = (a.z + b.z) * 0.5;
  const ux = dx / mainSpan;
  const uz = dz / mainSpan;

  // Absorb all steel bridge components along the bridge corridor
  let deckHeight = 40;
  const absorbed = new Set();
  for (const r of records) {
    if (r.material !== 'steel') continue;
    const rx = r.fp.cx - mx;
    const rz = r.fp.cz - mz;
    const along = rx * ux + rz * uz;
    const across = Math.abs(-rx * uz + rz * ux);
    if (Math.abs(along) < mainSpan * 1.15 && across < 45) {
      absorbed.add(r.index);
      if (r.base >= 30 && r.height <= 48 && r.fp.width > 30) {
        deckHeight = (r.base + r.height) * 0.5;
      }
    }
  }

  return {
    cx: mx,
    cz: mz,
    span: mainSpan,
    towerHeight: Math.max(a.h, b.h),
    deckHeight,
    deckWidth: 22,
    angle,
    absorbed,
  };
}

function makeRoadStrip(pts, width, height) {
  const parts = [];
  const half = width * 0.5;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const dx = b[0] - a[0];
    const dz = b[1] - a[1];
    const len = Math.hypot(dx, dz);
    if (len < 1) continue;
    const nx = (-dz / len) * half;
    const nz = (dx / len) * half;
    const quad = [
      [a[0] + nx, a[1] + nz],
      [b[0] + nx, b[1] + nz],
      [b[0] - nx, b[1] - nz],
      [a[0] - nx, a[1] - nz],
    ];
    parts.push(extrude('road-seg', quad, height));
  }
  return parts;
}

function buildTextures(quality) {
  const texSize = quality === 'low' ? 128 : 256;
  return {
    // High-key architectural textures designed to multiply cleanly with vertex-painted Parts
    brick: brickTexture({
      width: texSize,
      height: texSize,
      seed: 101,
      rows: 16,
      cols: 8,
      palette: {
        bricks: ['#f5ece6', '#ebd9ce', '#f2e2d7', '#e2cec2'],
        mortar: '#d4cfc7',
      },
    }),
    plaster: plasterTexture({
      width: texSize,
      height: texSize,
      seed: 202,
      palette: { base: '#faf8f4', accent: '#ece7de' },
    }),
    glass: glassTexture({
      width: texSize,
      height: texSize,
      seed: 303,
      cols: 8,
      rows: 8,
      litRatio: 0.25,
      palette: {
        mullion: '#687682',
        sky: '#edf7fc',
        glass: '#c8dfe9',
        lit: '#fff2cc',
        spandrel: '#9db1bd',
      },
    }),
    stone: stoneTexture({
      width: texSize,
      height: texSize,
      seed: 404,
      palette: {
        stones: ['#f2efe8', '#e6e2d8', '#f7f4ee', '#dcd7cc'],
        mortar: '#c4bfb4',
      },
    }),
    concrete: concreteTexture({
      width: texSize,
      height: texSize,
      seed: 505,
      palette: { base: '#f4f3ef', dark: '#deddd7' },
    }),
    water: waterTexture({
      width: texSize,
      height: texSize,
      seed: 606,
      waves: 6,
      palette: { deep: '#6a8e9c', shallow: '#96b6c2', crest: '#e4f2f7' },
    }),
    foliage: foliageTexture({
      width: texSize,
      height: texSize,
      seed: 707,
      clusters: 84,
      palette: { shade: '#9eb696', mid: '#c6d8b8', sunlit: '#e4f0d0' },
    }),
    steel: noiseTexture({
      width: texSize,
      height: texSize,
      seed: 808,
      octaves: 3,
      baseFreq: 12,
      palette: { low: '#dadfe3', high: '#f6f8fa' },
    }),
  };
}

function tryBakeAO(part, radius, samples, occluders) {
  try {
    const ao = bakeVertexAO(part, { radius, samples, occluders });
    if (ao && ao.length > 0) {
      applyAO(part, ao, 0.55);
    }
  } catch {
    // Graceful fallback if AO is skipped on degenerate input
  }
  return part;
}

/**
 * Pure, deterministic scene assembly from pack sample GeoJSON.
 * Returns an array of draw items: { name, part, texture? }.
 */
export function buildScene({ surroundings, ground } = {}, { quality = 'standard' } = {}) {
  const isLow = quality === 'low';
  const isHigh = quality === 'high';
  const detail = isLow ? 0 : 1;
  const radius = isLow ? 340 : isHigh ? 640 : 480;
  const rand = mulberry32(20260417);

  const origin = pickSceneOrigin(surroundings);
  const toXZ = createProjection(origin.lat, origin.lng);
  const textures = buildTextures(quality);

  const records = [];
  const surFeatures = surroundings?.features || [];
  for (let i = 0; i < surFeatures.length; i++) {
    const f = surFeatures[i];
    const ring = outerRing(f.geometry);
    if (!ring || ring.length < 3) continue;
    const pts = cleanRingXZ(ring, toXZ);
    if (pts.length < 3) continue;
    const fp = orientedFootprint(pts);
    const props = f.properties || {};
    records.push({
      index: i,
      pts,
      fp,
      height: Number.isFinite(props.height_m) && props.height_m > 0 ? props.height_m : 12,
      base: Number.isFinite(props.base_m) && props.base_m > 0 ? props.base_m : 0,
      material: props.material || 'default',
    });
  }

  const vaultSpec = detectVaultComplex(records);
  const bridgeSpec = detectSuspensionBridge(records);

  const items = [];

  // 1. Base ground plane & water plane
  const landExtent = radius * 2.8;
  const land = groundPlane({ width: landExtent, depth: landExtent, size: landExtent, seed: 11, detail });
  projectUV(land, { scaleU: 1 / 48, scaleV: 1 / 48, plane: 'xz' });
  items.push({ name: 'ground-plane', part: land, texture: textures.concrete });

  // Ground overlays from ground.json: water channel, parks, piers, roads
  const parkRings = [];
  const roadLines = [];
  const waterParts = [];
  const parkParts = [];
  const pierParts = [];
  const roadParts = [];

  for (const f of ground?.features || []) {
    const kind = f.properties?.kind;
    const geom = f.geometry;
    if (!kind || !geom) continue;

    if (kind === 'water' || kind === 'park' || kind === 'pier') {
      const ring = outerRing(geom);
      if (!ring || ring.length < 3) continue;
      const pts = cleanRingXZ(ring, toXZ);
      if (pts.length < 3) continue;
      const clipped = clipRingRadius(pts, radius * 1.45);
      if (!clipped || clipped.length < 3) continue;

      if (kind === 'water') {
        const wPart = extrude('water-channel', clipped, 0.14);
        paint(wPart, () => [0.76, 0.87, 0.92, 0]);
        projectUV(wPart, { scaleU: 1 / 65, scaleV: 1 / 65, plane: 'xz' });
        waterParts.push(transform(wPart, { translate: [0, 0.04, 0] }));
      } else if (kind === 'park') {
        parkRings.push(clipped);
        const pPart = extrude('park-strip', clipped, 0.28);
        paint(pPart, () => [0.58, 0.72, 0.50, 0]);
        projectUV(pPart, { scaleU: 1 / 28, scaleV: 1 / 28, plane: 'xz' });
        parkParts.push(transform(pPart, { translate: [0, 0.08, 0] }));
      } else if (kind === 'pier') {
        const pierPart = extrude('waterfront-pier', clipped, 0.95);
        paint(pierPart, ({ normal }) => (normal[1] > 0.5 ? [0.79, 0.75, 0.68, 0] : [0.52, 0.49, 0.44, 0]));
        projectUV(pierPart, { scaleU: 1 / 12, scaleV: 1 / 12, plane: 'xz' });
        pierParts.push(transform(pierPart, { translate: [0, 0.15, 0] }));
      }
    } else if (kind === 'road' && geom.type === 'LineString') {
      const pts = geom.coordinates
        .map(([lo, la]) => toXZ(lo, la))
        .filter(([x, z]) => Math.hypot(x, z) <= radius * 1.12);
      if (pts.length >= 2) {
        roadLines.push(pts);
        const width = Math.max(6, Math.min(18, Number(f.properties?.width_m) || 11));
        const strips = makeRoadStrip(pts, width, 0.12);
        for (const s of strips) {
          roadParts.push(s);
        }
      }
    }
  }

  if (waterParts.length > 0) {
    const mergedWater = merge('water-surface', waterParts);
    items.push({ name: 'water-surface', part: mergedWater, texture: textures.water });
  } else {
    const fallbackWater = transform(
      waterPlane({ width: radius * 0.8, depth: radius * 2.2, seed: 22, detail }),
      { translate: [-radius * 0.45, 0.12, 0] },
    );
    projectUV(fallbackWater, { scaleU: 1 / 60, scaleV: 1 / 60, plane: 'xz' });
    items.push({ name: 'water-surface', part: fallbackWater, texture: textures.water });
  }

  if (parkParts.length > 0) {
    items.push({ name: 'parks', part: merge('parks', parkParts), texture: textures.foliage });
  }
  if (pierParts.length > 0) {
    items.push({ name: 'piers', part: merge('piers', pierParts), texture: textures.stone });
  }
  if (roadParts.length > 0) {
    const mergedRoads = merge('roads', roadParts);
    paint(mergedRoads, () => [0.76, 0.75, 0.72, 0]);
    projectUV(mergedRoads, { scaleU: 1 / 20, scaleV: 1 / 20, plane: 'xz' });
    items.push({ name: 'roads', part: transform(mergedRoads, { translate: [0, 0.06, 0] }), texture: textures.concrete });
  }

  // 2. Hero tiered vault-dome industrial building (data-driven placement)
  if (vaultSpec) {
    // Vault-dome ridge runs along local X; align with the complex's axis from data
    const vaultRaw = vaultDomeWorks({
      width: vaultSpec.width,
      depth: vaultSpec.depth,
      baseHeight: vaultSpec.baseHeight,
      height: vaultSpec.height,
      vaultHeight: Math.max(16, vaultSpec.height - vaultSpec.baseHeight),
      seed: 1001,
      detail,
    });
    const vaultPlaced = transform(vaultRaw, {
      rotateY: -vaultSpec.angle,
      translate: [vaultSpec.cx, 0, vaultSpec.cz],
    });
    if (!isLow) {
      tryBakeAO(vaultPlaced, 10, 8, [vaultPlaced]);
    }
    items.push({ name: 'vault-dome-works', part: vaultPlaced, texture: textures.brick });
  }

  // 3. Hero suspension bridge (data-driven span & tower placement)
  if (bridgeSpec) {
    // Bridge span runs along local X; rotate to match pier-to-pier axis
    const bridgeRaw = suspensionBridge({
      span: bridgeSpec.span,
      length: bridgeSpec.span,
      towerHeight: bridgeSpec.towerHeight,
      deckHeight: bridgeSpec.deckHeight,
      deckWidth: bridgeSpec.deckWidth,
      seed: 2002,
      detail,
    });
    const bridgePlaced = transform(bridgeRaw, {
      rotateY: -bridgeSpec.angle,
      translate: [bridgeSpec.cx, 0, bridgeSpec.cz],
    });
    if (!isLow) {
      tryBakeAO(bridgePlaced, 12, 6, [bridgePlaced]);
    }
    items.push({ name: 'suspension-bridge', part: bridgePlaced, texture: textures.steel });
  }

  // 4. Row houses, urban blocks, and rooftop water towers from footprints
  const rowhouseBrick = [];
  const rowhousePlaster = [];
  const blockBrick = [];
  const blockGlass = [];
  const blockPlaster = [];
  const towers = [];
  const occupiedFootprints = [];

  const maxBuildings = isLow ? 75 : isHigh ? 220 : 145;
  const candidates = records
    .filter((r) => {
      if (vaultSpec?.absorbed.has(r.index)) return false;
      if (bridgeSpec?.absorbed.has(r.index)) return false;
      if (r.base > 2) return false;
      const dist = Math.hypot(r.fp.cx, r.fp.cz);
      return dist <= radius;
    })
    .sort((a, b) => Math.hypot(a.fp.cx, a.fp.cz) - Math.hypot(b.fp.cx, b.fp.cz))
    .slice(0, maxBuildings);

  for (let i = 0; i < candidates.length; i++) {
    const r = candidates[i];
    const { cx, cz, width, depth, angle } = r.fp;
    const h = r.height;
    const seed = 3000 + r.index;
    const isNear = Math.hypot(cx, cz) < radius * 0.55;
    const bDetail = isNear ? detail : 0;

    occupiedFootprints.push({ cx, cz, r: Math.hypot(width, depth) * 0.55 });

    const isRowhouse = h <= 17.5 && Math.max(width, depth) <= 24 && r.material !== 'glass' && r.material !== 'steel';
    if (isRowhouse) {
      const rh = rowhouse({
        width,
        depth,
        height: h,
        stories: Math.max(2, Math.round(h / 3.4)),
        material: r.material,
        seed,
        detail: bDetail,
      });
      const placed = transform(rh, { rotateY: -angle, translate: [cx, 0, cz] });
      if (r.material === 'brick') rowhouseBrick.push(placed);
      else rowhousePlaster.push(placed);
    } else {
      const blk = block({
        width,
        depth,
        height: h,
        stories: Math.max(3, Math.round(h / 3.5)),
        material: r.material,
        seed,
        detail: bDetail,
      });
      const placed = transform(blk, { rotateY: -angle, translate: [cx, 0, cz] });
      if (r.material === 'glass') blockGlass.push(placed);
      else if (r.material === 'brick') blockBrick.push(placed);
      else blockPlaster.push(placed);

      // Rooftop water towers on mid-rise masonry/plaster blocks
      if (h >= 19 && h <= 46 && Math.min(width, depth) >= 12 && r.material !== 'glass' && (r.index % 5 === 0)) {
        const wt = waterTower({ seed: seed + 17, detail: bDetail });
        const offX = (rand() - 0.5) * width * 0.25;
        const offZ = (rand() - 0.5) * depth * 0.25;
        towers.push(transform(wt, { translate: [cx + offX, h, cz + offZ] }));
      }
    }
  }

  const pushMerged = (name, list, texture, bakeAo = false) => {
    if (list.length === 0) return;
    const merged = merge(name, list);
    if (bakeAo && !isLow && triangleCount(merged) <= 18000) {
      tryBakeAO(merged, 8, 6, [merged]);
    }
    items.push({ name, part: merged, texture });
  };

  pushMerged('rowhouses-brick', rowhouseBrick, textures.brick, true);
  pushMerged('rowhouses-plaster', rowhousePlaster, textures.plaster, false);
  pushMerged('blocks-brick', blockBrick, textures.brick, false);
  pushMerged('blocks-glass', blockGlass, textures.glass, false);
  pushMerged('blocks-plaster', blockPlaster, textures.plaster, false);
  pushMerged('rooftop-water-towers', towers, textures.stone, false);

  // 5. Street trees & street lamps along parks and waterfront roads
  const treeParts = [];
  const lampParts = [];
  const overlapsBuilding = (x, z, pad = 4) => {
    for (let i = 0; i < occupiedFootprints.length; i++) {
      const o = occupiedFootprints[i];
      if (Math.hypot(x - o.cx, z - o.cz) < o.r + pad) return true;
    }
    return false;
  };

  const maxTrees = isLow ? 28 : isHigh ? 90 : 56;
  const maxLamps = isLow ? 20 : isHigh ? 64 : 40;

  // Populate parks with trees
  for (let pIdx = 0; pIdx < parkRings.length && treeParts.length < maxTrees; pIdx++) {
    const ring = parkRings[pIdx];
    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    for (const [x, z] of ring) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (z < minZ) minZ = z;
      if (z > maxZ) maxZ = z;
    }
    let attempts = 0;
    const targetForPark = Math.min(maxTrees - treeParts.length, 28);
    let placedHere = 0;
    while (placedHere < targetForPark && attempts < targetForPark * 8) {
      attempts++;
      const tx = minX + rand() * (maxX - minX);
      const tz = minZ + rand() * (maxZ - minZ);
      if (Math.hypot(tx, tz) > radius * 0.95) continue;
      if (!pointInRingXZ(tx, tz, ring)) continue;
      if (overlapsBuilding(tx, tz, 5)) continue;
      const t = streetTree({
        height: 6.5 + rand() * 4.5,
        radius: 2.2 + rand() * 1.6,
        seed: 5000 + treeParts.length,
        detail,
      });
      treeParts.push(transform(t, { rotateY: rand() * Math.PI * 2, translate: [tx, 0.28, tz] }));
      placedHere++;
    }
  }

  // Place street lamps and roadside trees along avenues near the focal area
  for (let rIdx = 0; rIdx < roadLines.length && lampParts.length < maxLamps; rIdx++) {
    const line = roadLines[rIdx];
    let distAcc = 0;
    const step = isLow ? 58 : 42;
    for (let i = 1; i < line.length && lampParts.length < maxLamps; i++) {
      const a = line[i - 1];
      const b = line[i];
      const dx = b[0] - a[0];
      const dz = b[1] - a[1];
      const seg = Math.hypot(dx, dz);
      if (seg < 0.5) continue;
      distAcc += seg;
      if (distAcc < step) continue;
      distAcc = 0;

      const mx = (a[0] + b[0]) * 0.5;
      const mz = (a[1] + b[1]) * 0.5;
      if (Math.hypot(mx, mz) > radius * 0.85) continue;
      const nx = -dz / seg;
      const nz = dx / seg;
      const side = (lampParts.length & 1) ? 1 : -1;
      const lx = mx + nx * 7.5 * side;
      const lz = mz + nz * 7.5 * side;
      if (overlapsBuilding(lx, lz, 3)) continue;

      const lamp = streetLamp({ height: 6.5, seed: 6000 + lampParts.length, detail });
      lampParts.push(transform(lamp, {
        rotateY: Math.atan2(-nx * side, -nz * side),
        translate: [lx, 0.12, lz],
      }));

      if (treeParts.length < maxTrees && (lampParts.length % 2 === 0)) {
        const tx = mx + nx * 9.5 * -side;
        const tz = mz + nz * 9.5 * -side;
        if (!overlapsBuilding(tx, tz, 4)) {
          const t = streetTree({
            height: 6.0 + rand() * 3.0,
            radius: 2.0 + rand() * 1.1,
            seed: 5500 + treeParts.length,
            detail: 0,
          });
          treeParts.push(transform(t, { rotateY: rand() * Math.PI * 2, translate: [tx, 0.1, tz] }));
        }
      }
    }
  }

  pushMerged('street-trees', treeParts, textures.foliage, false);
  pushMerged('street-lamps', lampParts, null, false);

  return items;
}

export function sceneStats(items) {
  let triangles = 0;
  let vertices = 0;
  for (const item of items) {
    if (!item?.part) continue;
    triangles += triangleCount(item.part);
    vertices += (item.part.positions?.length || 0) / 3;
  }
  return { parts: items.length, triangles, vertices };
}

export function openingCamera(items) {
  // Frame the waterfront hero complex and bridge nicely from over the river looking inland
  let target = [-60, 18, 60];
  const vault = items.find((i) => i.name === 'vault-dome-works');
  if (vault?.part) {
    const b = bounds(vault.part);
    if (b?.min && b?.max) {
      target = [
        (b.min[0] + b.max[0]) * 0.5 - 45,
        Math.max(14, (b.max[1] - b.min[1]) * 0.3),
        (b.min[2] + b.max[2]) * 0.5 + 55,
      ];
    }
  }
  return {
    target,
    distance: 440,
    yaw: -0.92,
    pitch: 0.38,
    minDistance: 45,
    maxDistance: 1500,
    far: 3800,
  };
}

async function bootBrowserDemo() {
  const { createRenderer } = await import('./renderer.js');
  const canvas = document.getElementById('viewport');
  const btnTheme = document.getElementById('toggle-theme');
  const btnRotate = document.getElementById('toggle-rotate');
  const btnReset = document.getElementById('reset-view');
  const statStatus = document.getElementById('stat-status');
  const statParts = document.getElementById('stat-parts');
  const statTris = document.getElementById('stat-triangles');
  const fallback = document.getElementById('fallback');
  const fallbackMsg = document.getElementById('fallback-message');

  if (!canvas) return;

  const showFallback = (msg) => {
    if (fallbackMsg) fallbackMsg.textContent = msg;
    if (fallback) fallback.hidden = false;
    if (statStatus) statStatus.textContent = '3D unavailable';
  };

  try {
    const [surRes, gndRes] = await Promise.all([
      fetch('../../starter/sample/surroundings.json'),
      fetch('../../starter/sample/ground.json'),
    ]);
    if (!surRes.ok || !gndRes.ok) {
      throw new Error('Could not load starter/sample JSON files. Serve the repository root over HTTP.');
    }
    const [surroundings, ground] = await Promise.all([surRes.json(), gndRes.json()]);

    const t0 = performance.now();
    const items = buildScene({ surroundings, ground }, { quality: 'standard' });
    const buildMs = Math.round(performance.now() - t0);
    const cam = openingCamera(items);

    const renderer = createRenderer(canvas, { theme: 'day', autoRotate: false, camera: cam });
    if (!renderer.available) {
      showFallback(renderer.reason);
      return;
    }

    const stats = renderer.setScene(items);
    if (statParts) statParts.textContent = stats.parts.toLocaleString();
    if (statTris) statTris.textContent = stats.triangles.toLocaleString();
    if (statStatus) statStatus.textContent = `Built in ${buildMs} ms`;

    const applyThemeUI = (theme) => {
      document.documentElement.dataset.theme = theme;
      const isDusk = theme === 'dusk';
      if (btnTheme) {
        btnTheme.setAttribute('aria-pressed', String(isDusk));
        btnTheme.textContent = isDusk ? 'Day' : 'Dusk';
      }
      renderer.setTheme(theme);
    };

    btnTheme?.addEventListener('click', () => {
      applyThemeUI(renderer.getTheme() === 'day' ? 'dusk' : 'day');
    });

    btnRotate?.addEventListener('click', () => {
      const next = !renderer.getAutoRotate();
      renderer.setAutoRotate(next);
      btnRotate.setAttribute('aria-pressed', String(next));
    });

    btnReset?.addEventListener('click', () => {
      renderer.resetView();
    });

    window.addEventListener('pagehide', () => renderer.dispose(), { once: true });
  } catch (err) {
    showFallback(err instanceof Error ? err.message : String(err));
  }
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { bootBrowserDemo(); }, { once: true });
  } else {
    bootBrowserDemo();
  }
}
