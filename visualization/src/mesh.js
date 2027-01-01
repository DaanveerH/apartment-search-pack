// Turns building outlines into compact geometry: walls, roofs, edges and shadows.
import earcut from '../vendor/earcut/earcut.js';
import { area, centroid, clean, inRing, innerPoint } from './geo.js';
import { materialOf } from './palette.js';
import { SHADOW, Q } from './sun.js';

const REACH = 32767 * Q; // packed vertices are 16-bit steps from the mesh centre
export const orient = (ring, ccw) => (area(ring) > 0 === ccw ? ring : [...ring].reverse());

export class Mesh {
  constructor(cx, cy) { this.cx = cx; this.cy = cy; this.v = []; this.f = []; this.e = []; this.s = []; this.si = []; this.n = 0; this.sn = 0; }
  fits(rings, h) { return h <= REACH && rings.every((r) => r.every(([x, y]) => Math.abs(x - this.cx) <= REACH && Math.abs(y - this.cy) <= REACH)); }
  // rings[0] is the outline (counter-clockwise), the rest are courtyards (clockwise).
  prism(rings, h, base, seed, cut) {
    const q = (n) => Math.round(n / Q);
    const { cx, cy } = this, H = q(h), B = q(base);
    for (const ring of rings) {
      let u = 0;
      const n = ring.length, dir = [];
      for (let i = 0; i < n; i++) { const a = ring[i], b = ring[(i + 1) % n], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; dir.push([(b[0] - a[0]) / l, (b[1] - a[1]) / l, l]); }
      for (let i = 0; i < n; i++) {
        const a = ring[i], b = ring[(i + 1) % n], [dx, dy, len] = dir[i];
        if (cut && cut(a, b)) continue;
        const nx = Math.round(dy * 127), ny = Math.round(-dx * 127);
        const ax = q(a[0] - cx), ay = q(a[1] - cy), bx = q(b[0] - cx), by = q(b[1] - cy);
        const u0 = Math.round(u * 10) % 30000, u1 = u0 + Math.min(2700, Math.round(len * 10));
        u += len;
        // Walls use the normal's spare z byte as a ramp to the cornice. Roof normals stay at 127.
        // Narrow piers and trim use -2..-1 instead of 0..1 to suppress window patterns.
        const ramp = len < 2.5 || h - base < 2 ? -2 : 0;
        this.v.push(ax, ay, B, u0, nx, ny, ramp, seed, bx, by, B, u1, nx, ny, ramp, seed,
          bx, by, H, u1, nx, ny, ramp + 1, seed, ax, ay, H, u0, nx, ny, ramp + 1, seed);
        const o = this.n; this.n += 4;
        this.f.push(o, o + 1, o + 2, o, o + 2, o + 3);
        this.e.push(ax, ay, H, 0, bx, by, H, 0);
        const p = dir[(i + n - 1) % n];
        if (p[0] * dx + p[1] * dy < 0.94) this.e.push(ax, ay, B, 0, ax, ay, H, 0);
        if (dy * SHADOW[0] - dx * SHADOW[1] > 0) {
          this.s.push(ax, ay, B, 0, bx, by, B, 0, bx, by, H, 0, ax, ay, H, 0);
          const k = this.sn; this.sn += 4;
          this.si.push(k, k + 1, k + 2, k, k + 2, k + 3);
        }
      }
    }
    const flat = [], holes = [];
    rings.forEach((r, i) => { if (i) holes.push(flat.length / 2); for (const p of r) flat.push(p[0] - cx, p[1] - cy); });
    const o = this.n;
    for (let i = 0; i < flat.length; i += 2) this.v.push(q(flat[i]), q(flat[i + 1]), H, 0, 0, 0, 127, seed);
    this.n += flat.length / 2;
    const triangles = earcut(flat, holes.length ? holes : null);
    for (const i of triangles) this.f.push(o + i);
    // Elevated decks cast a separate shadow at their altitude, without a wall down to grade.
    if (B > 0) {
      for (let i = 0; i < flat.length; i += 2) this.s.push(q(flat[i]), q(flat[i + 1]), B, 0);
      for (const i of triangles) this.si.push(this.sn + i);
      this.sn += flat.length / 2;
    }
  }
  pack() {
    const count = this.v.length / 8, buf = new ArrayBuffer(count * 12), i16 = new Int16Array(buf), i8 = new Int8Array(buf), v = this.v;
    for (let i = 0; i < count; i++) {
      for (let k = 0; k < 4; k++) i16[i * 6 + k] = v[i * 8 + k];
      for (let k = 0; k < 4; k++) i8[i * 12 + 8 + k] = v[i * 8 + 4 + k];
    }
    return { cx: this.cx, cy: this.cy, verts: buf, faces: new Uint32Array(this.f), edges: new Int16Array(this.e), shade: new Int16Array(this.s), shadeIdx: new Uint32Array(this.si) };
  }
}

/** Pairs of points along every visible edge of some prisms, for the drawn outline. */
export function wire(prisms) {
  const frame = [];
  for (const p of prisms) for (const r of p.rings) for (let i = 0; i < r.length; i++) {
    const a = r[i], b = r[(i + 1) % r.length], z = r[(i + r.length - 1) % r.length];
    frame.push([...a, p.h], [...b, p.h]);
    if (p.base < 1) frame.push([...a, 0.3], [...b, 0.3]);
    const u = [a[0] - z[0], a[1] - z[1]], v = [b[0] - a[0], b[1] - a[1]];
    if ((u[0] * v[0] + u[1] * v[1]) / (Math.hypot(...u) * Math.hypot(...v) || 1) < 0.94) frame.push([...a, p.base], [...a, p.h]);
  }
  return frame;
}

/** GeoJSON Polygon or MultiPolygon to prisms in local metres. Rings that collapse are dropped. */
export function prismsOf(geometry, frame, h, base = 0) {
  const polys = geometry?.type === 'Polygon' ? [geometry.coordinates] : geometry?.type === 'MultiPolygon' ? geometry.coordinates : [];
  return polys.map((rings) => ({
    rings: rings.map((r) => clean(r.map(([lng, lat]) => frame.toLocal(lng, lat)))).filter((r) => r.length > 2 && r.flat().every(Number.isFinite) && Math.abs(area(r)) > 1).map((r, i) => orient(r, i === 0)),
    h, base,
  })).filter((p) => p.rings.length);
}

export const FLAT = 0.6; // metres: a slab for buildings whose height nobody recorded
const CELL = 800;

/**
 * Meshes for the buildings around the ones that matter, grouped in cells of a few blocks.
 * `replaced` holds buildings ({id, ring}) that have their own model, so they are not drawn twice.
 */
export function meshSurroundings(collection, frame, replaced = []) {
  const cells = new Map(), stats = { drawn: 0, unknownHeight: 0, replaced: 0, skipped: 0 };
  const own = new Set(replaced.map((s) => s.id)), cuts = replaced.filter((s) => s.ring).map(({ ring }) => { const c = centroid(ring); return { ring, c, area: Math.abs(area(ring)), r: Math.max(...ring.map((p) => Math.hypot(p[0] - c[0], p[1] - c[1]))) }; });
  for (const f of collection?.features || []) {
    if (own.has(f.properties?.building_id)) { stats.replaced++; continue; }
    const p = f.properties || {}, known = Number.isFinite(p.height_m) && p.height_m > 0, h = known ? p.height_m : FLAT;
    const base = known && p.base_m > 0 ? Math.min(p.base_m, h - 0.5) : 0, prisms = prismsOf(f.geometry, frame, h, Math.max(0, base));
    if (!prisms.length) { stats.skipped++; continue; }
    for (const { rings } of prisms) {
      const [ix, iy] = innerPoint(rings[0]);
      if (cuts.some((c) => (Math.hypot(c.c[0] - ix, c.c[1] - iy) < c.r && inRing(ix, iy, c.ring)) || (inRing(...c.c, rings[0]) && Math.abs(area(rings[0])) < 1.5 * c.area))) { stats.replaced++; continue; }
      const gx = Math.floor(ix / CELL), gy = Math.floor(iy / CELL), material = materialOf(p.material), key = `${gx}/${gy}:${material}`;
      let mesh = cells.get(key);
      if (!mesh) {
        mesh = new Mesh((gx + 0.5) * CELL, (gy + 0.5) * CELL);
        mesh.material = material;
        cells.set(key, mesh);
      }
      if (!mesh.fits(rings, h)) { stats.skipped++; continue; }
      mesh.prism(rings, h, Math.max(0, base), (Math.abs(Math.round(ix * 7 + iy * 13)) % 251) - 125, null);
      stats.drawn++; if (!known) stats.unknownHeight++;
    }
  }
  return { meshes: new Map([...cells].map(([k, m]) => [k, { ...m.pack(), material: m.material }])), stats };
}

/** Flat ground shapes: water, parks and piers as polygons, streets as lines with a width. */
export function meshGround(collection, frame) {
  const kinds = new Map(), put = (kind, pts) => { if (!kinds.has(kind)) kinds.set(kind, []); kinds.get(kind).push(...pts); };
  for (const f of collection?.features || []) {
    const kind = f.properties?.kind, g = f.geometry;
    if (!['water', 'park', 'pier', 'road'].includes(kind) || !g) continue;
    for (const { rings } of prismsOf(g, frame, 1)) {
      const flat = [], holes = [];
      rings.forEach((r, i) => { if (i) holes.push(flat.length / 2); for (const p of r) flat.push(...p); });
      put(kind, earcut(flat, holes.length ? holes : null).flatMap((i) => [flat[i * 2], flat[i * 2 + 1]]));
    }
    const lines = g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : [];
    const half = (f.properties.width_m || 8) / 2;
    for (const line of lines) {
      const pts = line.map(([a, b]) => frame.toLocal(a, b));
      for (let i = 1; i < pts.length; i++) {
        const [a, b] = [pts[i - 1], pts[i]], l = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!l) continue;
        const dx = ((b[0] - a[0]) / l) * half, dy = ((b[1] - a[1]) / l) * half;
        const q = [[a[0] - dx - dy, a[1] - dy + dx], [a[0] - dx + dy, a[1] - dy - dx], [b[0] + dx + dy, b[1] + dy - dx], [b[0] + dx - dy, b[1] + dy + dx]];
        put(kind, [q[0], q[1], q[2], q[0], q[2], q[3]].flat());
      }
    }
  }
  return ['water', 'park', 'pier', 'road'].filter((k) => kinds.has(k)).map((kind) => ({ kind, pts: new Float32Array(kinds.get(kind)) }));
}
