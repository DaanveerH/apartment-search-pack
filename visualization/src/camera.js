// The camera: a pinhole above a flat city, using the same centre, zoom, pitch and bearing as web maps.
import { RAD } from './geo.js';

export const FOV = 36.87;
export const axes = (b, p) => { const s = Math.sin(b * RAD), c = Math.cos(b * RAD), sp = Math.sin(p * RAD), cp = Math.cos(p * RAD); return { d: [s * sp, c * sp, -cp], u: [s * cp, c * cp, sp], r: [c, -s, 0], f: [s, c] }; };
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const focal = (height, fov = FOV) => height / 2 / Math.tan((fov / 2) * RAD);

/** Local metres to clip space, column-major, with w in CSS pixels. cam: {x, y, ppm, bearing, pitch}. */
export function matrixOf(cam, W, H) {
  const a = axes(cam.bearing, cam.pitch), F = focal(H), D = F / cam.ppm, eye = [cam.x - a.d[0] * D, cam.y - a.d[1] * D, -a.d[2] * D];
  const n = Math.max(1, D / 40), f = D * 14 + 6000, k = cam.ppm, m = new Float64Array(16);
  const rows = [[a.r, (2 * F) / W, 0], [a.u, (2 * F) / H, 0], [a.d, (f + n) / (f - n), (-2 * f * n) / (f - n)], [a.d, 1, 0]];
  rows.forEach(([v, s, t], r) => { for (let c = 0; c < 3; c++) m[c * 4 + r] = v[c] * s * k; m[12 + r] = (-dot(v, eye) * s + t) * k; });
  return m;
}

/** The ground point under a screen point, or null above the horizon. */
export function groundAt(cam, W, H, px, py) {
  const a = axes(cam.bearing, cam.pitch), F = focal(H), D = F / cam.ppm, sx = px - W / 2, sy = H / 2 - py;
  const v = [0, 1, 2].map((i) => a.d[i] * F + a.r[i] * sx + a.u[i] * sy);
  if (v[2] > -F * 0.03) return null;
  const t = (D * a.d[2]) / v[2]; // the eye stands D * -d.z above the ground
  return [cam.x - a.d[0] * D + v[0] * t, cam.y - a.d[1] * D + v[1] * t];
}

/** Places the camera so every 3D point fits, at any pitch. inset: free edge as a share of the view [top, right, bottom, left]. */
export function frameOn(pts, { W, H, bearing, pitch, inset = [0, 0, 0, 0], minD = 300 }) {
  const F = focal(H), a = axes(bearing, pitch), w = Math.max(120, W), h = Math.max(120, H);
  const x0 = -w / 2 + inset[3] * w, x1 = w / 2 - inset[1] * w, y0 = -h / 2 + inset[2] * h, y1 = h / 2 - inset[0] * h;
  let c = pts.reduce((s, p) => [s[0] + p[0] / pts.length, s[1] + p[1] / pts.length], [0, 0]), D = 3000;
  for (let k = 0; k < 40; k++) {
    let l = 1e9, r = -1e9, b = 1e9, t = -1e9;
    for (const p of pts) { const q = [p[0] - c[0], p[1] - c[1], p[2]], z = Math.max(50, D + dot(q, a.d)), sx = (F * dot(q, a.r)) / z, sy = (F * dot(q, a.u)) / z; l = Math.min(l, sx); r = Math.max(r, sx); b = Math.min(b, sy); t = Math.max(t, sy); }
    const grow = Math.max((r - l) / (x1 - x0), (t - b) / (y1 - y0));
    D = Math.max(minD, D * (1 + (grow - 1) * 0.6));
    const ex = ((l + r) / 2 - (x0 + x1) / 2) * (D / F), ey = ((b + t) / 2 - (y0 + y1) / 2) * (D / F) / Math.max(0.35, Math.cos(pitch * RAD));
    c = [c[0] + (a.r[0] * ex + a.f[0] * ey) * 0.6, c[1] + (a.r[1] * ex + a.f[1] * ey) * 0.6];
  }
  return { x: c[0], y: c[1], ppm: F / D, bearing, pitch };
}
