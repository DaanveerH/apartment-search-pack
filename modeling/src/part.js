// Right-handed, metres, +Y up. Faces wind counterclockwise from outside.
import earcut from "../../visualization/vendor/earcut/earcut.js";

const TAU = 2 * Math.PI;
const WHITE = [1, 1, 1, 1];
const sub = (a, b) => a.map((x, i) => x - b[i]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = ([x, y, z], [u, v, w]) => [y * w - z * v, z * u - x * w, x * v - y * u];

function unit(v) {
  const length = Math.hypot(...v);
  if (!length) throw new RangeError("Cannot normalize a zero direction");
  return v.map(x => x / length);
}

function positive(...lengths) {
  if (!lengths.every(x => Number.isFinite(x) && x > 0)) {
    throw new RangeError("Expected positive dimensions");
  }
}

function vector(v, size) {
  if (v?.length !== size || !v.every(Number.isFinite)) throw new TypeError("Invalid coordinates");
  return v;
}

function points(input, size) {
  const result = [];
  for (const p of input) {
    vector(p, size);
    if (!result.length || p.some((n, i) => n !== result.at(-1)[i])) result.push(p);
  }
  return result;
}

// Both caps and sides use the same open, counterclockwise ring.
function outline(input) {
  const ring = points(input, 2);
  if (ring.length && ring[0].every((n, i) => n === ring.at(-1)[i])) ring.pop();
  let area = 0;
  for (let i = 0; i < ring.length; i++) {
    const [x, y] = ring[i], [u, v] = ring[(i + 1) % ring.length];
    area += x * v - y * u;
  }
  if (ring.length < 3 || !area) throw new RangeError("Expected a nonempty polygon");
  return area < 0 ? ring.reverse() : ring;
}

function allocate(name, count, indexCount) {
  return {
    name: String(name),
    positions: new Float32Array(3 * count),
    normals: new Float32Array(3 * count),
    uvs: new Float32Array(2 * count),
    colors: new Float32Array(4 * count),
    indices: new Uint32Array(indexCount),
  };
}

class Surface {
  positions = [];
  normals = [];
  uvs = [];
  indices = [];

  vertex(position, normal, uv) {
    this.positions.push(...position);
    this.normals.push(...normal);
    this.uvs.push(...uv);
    return this.positions.length / 3 - 1;
  }

  quad(a, b, c, d, u0, u1, v1, v0 = 0) {
    const n = unit(cross(sub(b, a), sub(d, a)));
    const i = this.vertex(a, n, [u0, v0]);
    this.vertex(b, n, [u1, v0]);
    this.vertex(c, n, [u1, v1]);
    this.vertex(d, n, [u0, v1]);
    this.indices.push(i, i + 1, i + 2, i, i + 2, i + 3);
  }

  cap(ring, profile, triangles, normal, reverse) {
    const start = this.positions.length / 3;
    ring.forEach((p, i) => this.vertex(p, normal, profile[i]));
    for (let i = 0; i < triangles.length; i += 3) {
      this.indices.push(start + triangles[i], start + triangles[i + (reverse ? 2 : 1)],
        start + triangles[i + (reverse ? 1 : 2)]);
    }
  }

  finish(name, color = WHITE) {
    const part = allocate(name, this.positions.length / 3, this.indices.length);
    part.positions.set(this.positions);
    part.normals.set(this.normals);
    part.uvs.set(this.uvs);
    part.indices.set(this.indices);
    const [r, g, b, a = 1] = color;
    if (![r, g, b, a].every(x => x >= 0 && x <= 1)) throw new RangeError("Invalid color");
    for (let i = 0; i < part.colors.length; i += 4) {
      part.colors[i] = r;
      part.colors[i + 1] = g;
      part.colors[i + 2] = b;
      part.colors[i + 3] = a;
    }
    return part;
  }
}

export function box(name, w, d, h, opts) {
  positive(w, d);
  const x = w / 2, z = d / 2;
  return extrude(name, [[-x, -z], [x, -z], [x, z], [-x, z]], h, opts);
}

export function extrude(name, polygon, depth, { caps = true, topScale = 1, color } = {}) {
  positive(depth, topScale);
  const ring = outline(polygon);
  const bottom = ring.map(([x, z]) => [x, 0, z]);
  const top = ring.map(([x, z]) => [x * topScale, depth, z * topScale]);
  const surface = new Surface();
  if (caps) {
    const triangles = earcut(ring.flat());
    surface.cap(bottom, ring, triangles, [0, -1, 0], false);
    surface.cap(top, top.map(([x, , z]) => [x, z]), triangles, [0, 1, 0], true);
  }
  let u = 0;
  for (let i = 0; i < ring.length; i++) {
    const j = (i + 1) % ring.length;
    const length = Math.hypot(...sub(ring[j], ring[i]));
    surface.quad(bottom[j], bottom[i], top[i], top[j], u + length, u, depth);
    u += length;
  }
  return surface.finish(name, color);
}

export function cylinder(name, rTop, rBottom, h, segments = 16) {
  positive(h);
  return lathe(name, [[0, 0], [rBottom, 0], [rTop, h], [0, h]], segments);
}

// Duplicate the seam for UVs and the profile corners for hard edges. A pole
// contributes just one triangle per sector, even at a cone tip.
export function lathe(name, profile, segments = 16) {
  if (!Number.isInteger(segments) || segments < 3) throw new RangeError("Expected at least 3 segments");
  const path = points(profile, 2);
  const radius = Math.max(...path.map(([r]) => r));
  if (path.length < 2 || !(radius > 0) || path.some(([r]) => r < 0)) {
    throw new RangeError("Invalid radius profile");
  }
  const surface = new Surface();
  let distance = 0;
  for (let j = 1; j < path.length; j++) {
    const [r0, y0] = path[j - 1], [r1, y1] = path[j];
    if (!r0 && !r1) continue;
    const dr = r1 - r0, dy = y1 - y0, length = Math.hypot(dr, dy);
    const vertex = (i, r, y, v) => {
      const theta = i === segments ? 0 : i * TAU / segments;
      const x = Math.cos(theta), z = Math.sin(theta);
      const uv = dy ? [i * TAU * radius / segments, v] : [x * r, z * r];
      return surface.vertex([r * x, y, r * z], [x * dy / length, -dr / length, z * dy / length], uv);
    };
    let lower = r0 && vertex(0, r0, y0, distance);
    let upper = r1 && vertex(0, r1, y1, distance + length);
    for (let i = 1; i <= segments; i++) {
      const nextLower = vertex(r0 ? i : i - 0.5, r0, y0, distance);
      const nextUpper = vertex(r1 ? i : i - 0.5, r1, y1, distance + length);
      if (r1) surface.indices.push(r0 ? lower : nextLower, upper, nextUpper);
      if (r0) surface.indices.push(lower, nextUpper, nextLower);
      lower = nextLower;
      upper = nextUpper;
    }
    distance += length;
  }
  return surface.finish(name);
}

// Minimal rotation between successive tangents. A fresh "up" at each point
// would flip a rail as it crosses vertical.
function transport(u, from, to) {
  const axis = cross(from, to);
  const turn = cross(axis, u);
  const denom = 1 + dot(from, to);
  if (denom < 1e-10) throw new RangeError("Sweep path reverses direction");
  const correction = cross(axis, turn);
  return unit(u.map((x, i) => x + turn[i] + correction[i] / denom));
}

export function sweep(name, path, profile, { up = [0, 1, 0], caps = true, color } = {}) {
  const line = points(path, 3);
  if (line.length < 2) throw new RangeError("Expected two distinct path points");
  const ring = outline(profile);
  const directions = line.slice(1).map((p, i) => unit(sub(p, line[i])));
  const tangents = line.map((_, i) => {
    if (i === 0) return directions[0];
    if (i === line.length - 1) return directions.at(-1);
    return unit(directions[i - 1].map((n, j) => n + directions[i][j]));
  });
  const surface = new Surface();
  const t = tangents[0];
  let u = cross(unit(vector(up, 3)), t);
  if (Math.hypot(...u) < 1e-8) u = cross(Math.abs(t[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], t);
  u = unit(u);
  const rings = line.map((p, i) => {
    if (i) u = transport(u, tangents[i - 1], tangents[i]);
    const v = cross(tangents[i], u);
    return ring.map(([a, b]) => p.map((x, k) => x + u[k] * a + v[k] * b));
  });
  if (caps) {
    const triangles = earcut(ring.flat());
    surface.cap(rings[0], ring, triangles, t.map(x => -x), true);
    surface.cap(rings.at(-1), ring, triangles, tangents.at(-1), false);
  }
  let s = 0;
  for (let i = 0; i < ring.length; i++) {
    const j = (i + 1) % ring.length;
    const width = Math.hypot(...sub(ring[j], ring[i]));
    let distance = 0;
    for (let k = 1; k < rings.length; k++) {
      const prev = rings[k - 1], next = rings[k];
      const length = Math.hypot(...sub(line[k], line[k - 1]));
      surface.quad(prev[i], prev[j], next[j], next[i], s, s + width, distance + length, distance);
      distance += length;
    }
    s += width;
  }
  return surface.finish(name, color);
}

export function merge(name, parts) {
  let count = 0, indexCount = 0;
  for (const p of parts) {
    count += p.positions.length / 3;
    indexCount += p.indices.length;
  }
  const out = allocate(name, count, indexCount);
  let offset = 0, index = 0;
  for (const p of parts) {
    out.positions.set(p.positions, 3 * offset);
    out.normals.set(p.normals, 3 * offset);
    out.uvs.set(p.uvs, 2 * offset);
    out.colors.set(p.colors, 4 * offset);
    for (const i of p.indices) out.indices[index++] = offset + i;
    offset += p.positions.length / 3;
  }
  return out;
}

export function transform(part, {
  translate = [0, 0, 0], rotateX = 0, rotateY = 0, rotateZ = 0, scale = 1,
} = {}) {
  vector(translate, 3);
  vector([rotateX, rotateY, rotateZ], 3);
  const [sx, sy, sz] = vector(typeof scale === "number" ? [scale, scale, scale] : scale, 3);
  if (!sx || !sy || !sz) throw new RangeError("Scale must be nonzero");
  const out = merge(part.name, [part]);
  const cx = Math.cos(rotateX), cy = Math.cos(rotateY), cz = Math.cos(rotateZ);
  const ax = Math.sin(rotateX), ay = Math.sin(rotateY), az = Math.sin(rotateZ);
  // Rz Ry Rx, applied to scaled positions and inverse-scaled normals.
  function rotate(data, offset, x, y, z, normal) {
    const a = y * cx - z * ax, b = y * ax + z * cx;
    const c = x * cy + b * ay, d = b * cy - x * ay;
    const length = normal ? Math.hypot(x, y, z) : 1;
    data[offset] = (c * cz - a * az) / length + (normal ? 0 : translate[0]);
    data[offset + 1] = (c * az + a * cz) / length + (normal ? 0 : translate[1]);
    data[offset + 2] = d / length + (normal ? 0 : translate[2]);
  }
  const { positions: p, normals: n, indices } = out;
  for (let i = 0; i < p.length; i += 3) {
    rotate(p, i, p[i] * sx, p[i + 1] * sy, p[i + 2] * sz, false);
    rotate(n, i, n[i] / sx, n[i + 1] / sy, n[i + 2] / sz, true);
  }
  if (sx * sy * sz < 0) {
    for (let i = 0; i < indices.length; i += 3) {
      [indices[i], indices[i + 1]] = [indices[i + 1], indices[i]];
    }
  }
  return out;
}

export function bounds(part) {
  const min = [Infinity, Infinity, Infinity], max = min.map(x => -x);
  if (!part.positions.length) return { min: [0, 0, 0], max: [0, 0, 0] };
  for (let i = 0; i < part.positions.length; i++) {
    const v = part.positions[i], axis = i % 3;
    min[axis] = Math.min(min[axis], v);
    max[axis] = Math.max(max[axis], v);
  }
  return { min, max };
}

export function triangleCount(part) {
  return part.indices.length / 3;
}
