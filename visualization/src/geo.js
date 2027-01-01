// A local flat frame around any city centre: x = metres east, y = metres north, z = metres up.
const CIRC = 40075016.686;
const mx = (lng) => (lng + 180) / 360;
const my = (lat) => (1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2;
export const RAD = Math.PI / 180;

export function createFrame({ lat, lng }) {
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 85) throw new Error('The map centre needs a latitude and longitude');
  const ox = mx(lng), oy = my(lat), unit = 1 / (CIRC * Math.cos(lat * RAD)); // mercator units per metre
  return {
    ox, oy, unit,
    toLocal: (a, b) => [(mx(a) - ox) / unit, (oy - my(b)) / unit],
    toLngLat: (x, y) => [(ox + x * unit) * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * (oy - y * unit)))) / RAD],
    mercToLocal: (x, y) => [(x - ox) / unit, (oy - y) / unit],
    // Zoom at which one metre covers `ppm` CSS pixels, and back (512 px world tiles).
    zoomFor: (ppm) => Math.log2(ppm / (512 * unit)),
    ppmFor: (zoom) => 512 * unit * 2 ** zoom,
  };
}

export function area(ring) {
  let a = 0;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) a += ring[j][0] * ring[i][1] - ring[i][0] * ring[j][1];
  return a / 2;
}
export function centroid(ring) {
  let a = 0, x = 0, y = 0;
  const [bx, by] = ring[0];
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const x0 = ring[j][0] - bx, y0 = ring[j][1] - by, x1 = ring[i][0] - bx, y1 = ring[i][1] - by;
    const c = x0 * y1 - x1 * y0;
    a += c; x += (x0 + x1) * c; y += (y0 + y1) * c;
  }
  if (Math.abs(a) < 1e-6) return [bx, by];
  return [bx + x / (3 * a), by + y / (3 * a)];
}
export function inRing(px, py, ring) {
  let hit = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}
// A point certainly inside the ring: the centroid, or the middle of the widest horizontal chord.
export function innerPoint(ring) {
  const c = centroid(ring);
  if (inRing(c[0], c[1], ring)) return c;
  let best = c, w = 0;
  const ys = ring.map((p) => p[1]), lo = Math.min(...ys), hi = Math.max(...ys);
  for (let k = 1; k < 8; k++) {
    const y = lo + ((hi - lo) * k) / 8, xs = [];
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if (yi > y !== yj > y) xs.push(((xj - xi) * (y - yi)) / (yj - yi) + xi);
    }
    xs.sort((a, b) => a - b);
    for (let i = 0; i + 1 < xs.length; i += 2) if (xs[i + 1] - xs[i] > w) { w = xs[i + 1] - xs[i]; best = [(xs[i] + xs[i + 1]) / 2, y]; }
  }
  return best;
}
// Drop the closing point and near-duplicate points.
export function clean(ring) {
  const out = [];
  for (const p of ring) {
    const q = out[out.length - 1];
    if (!q || Math.hypot(p[0] - q[0], p[1] - q[1]) > 0.05) out.push(p);
  }
  while (out.length > 1 && Math.hypot(out[0][0] - out.at(-1)[0], out[0][1] - out.at(-1)[1]) <= 0.05) out.pop();
  return out;
}
// Fewer corners for an outline: drops wiggles smaller than `tol` metres (balconies, notches).
export function simplify(ring, tol) {
  if (ring.length < 6) return ring;
  const far = (a) => ring.reduce((m, p, i) => (Math.hypot(p[0] - ring[a][0], p[1] - ring[a][1]) > m[0] ? [Math.hypot(p[0] - ring[a][0], p[1] - ring[a][1]), i] : m), [0, 0])[1];
  const i = far(0), j = far(i), [lo, hi] = i < j ? [i, j] : [j, i];
  const dp = (pts) => {
    const a = pts[0], b = pts.at(-1), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; let m = 0, k = 0;
    for (let n = 1; n < pts.length - 1; n++) { const d = Math.abs((b[0] - a[0]) * (a[1] - pts[n][1]) - (a[0] - pts[n][0]) * (b[1] - a[1])) / L; if (d > m) { m = d; k = n; } }
    return m > tol ? [...dp(pts.slice(0, k + 1)).slice(0, -1), ...dp(pts.slice(k))] : [a, b];
  };
  const out = [...dp(ring.slice(lo, hi + 1)).slice(0, -1), ...dp([...ring.slice(hi), ...ring.slice(0, lo + 1)]).slice(0, -1)];
  return out.length > 2 ? out : ring;
}
export const bearingOf = (dx, dy) => (Math.atan2(dx, dy) / RAD + 360) % 360;
export const angleDiff = (a, b) => ((a - b + 540) % 360) - 180;
