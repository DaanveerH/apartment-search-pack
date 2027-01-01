import assert from "node:assert/strict";
import test from "node:test";
import {
  bounds, box, cylinder, extrude, lathe, merge, sweep, transform, triangleCount,
} from "../src/part.js";
import { applyAO, bakeVertexAO, paint, projectUV } from "../src/paint.js";

const close = (a, b, tolerance = 1e-5) => assert.ok(Math.abs(a - b) <= tolerance, a + " ≠ " + b);
const get = (a, i, n = 3) => Array.from(a.subarray(i * n, (i + 1) * n));
const dot = (a, b) => a.reduce((sum, n, i) => sum + n * b[i], 0);
const sub = (a, b) => a.map((x, j) => x - b[j]);
const cross = ([x, y, z], [u, v, w]) => [y * w - z * v, z * u - x * w, x * v - y * u];

function check(part) {
  const { positions, normals, uvs, colors, indices } = part;
  const count = positions.length / 3;
  assert.equal(typeof part.name, "string");
  assert.ok(Number.isInteger(count) && count > 0);
  for (const [buffer, size] of [[positions, 3], [normals, 3], [uvs, 2], [colors, 4]]) {
    assert.ok(buffer instanceof Float32Array);
    assert.equal(buffer.length, count * size);
    assert.ok(buffer.every(Number.isFinite));
  }
  assert.ok(colors.every(c => c >= 0 && c <= 1));
  assert.ok(indices instanceof Uint32Array);
  assert.ok(indices.every(i => i < count));
  assert.equal(new Set(indices).size, count);
  assert.equal(indices.length % 3, 0);
  for (let i = 0; i < count; i++) close(Math.hypot(...get(normals, i)), 1);
  let volume = 0;
  for (let i = 0; i < indices.length; i += 3) {
    const [a, b, c] = get(indices, i / 3).map(j => get(positions, j));
    const area = cross(sub(b, a), sub(c, a));
    assert.ok(Math.hypot(...area) > 1e-9, "degenerate triangle " + i / 3);
    for (let j = 0; j < 3; j++) {
      assert.ok(dot(area, get(normals, indices[i + j])) > 0, "winding at triangle " + i / 3);
    }
    volume += dot(a, area) / 6;
  }
  return volume;
}

test("box has distinct faces and sits on the XZ plane", () => {
  const p = box("solid", 2, 4, 3, { color: [1, 0.5, 0.25] });
  assert.equal(p.name, "solid");
  assert.equal(triangleCount(p), 12);
  assert.equal(p.positions.length / 3, 24);
  assert.deepEqual(get(p.colors, 0, 4), [1, 0.5, 0.25, 1]);
  assert.deepEqual(bounds(p), { min: [-1, 0, -2], max: [1, 3, 2] });
  close(check(p), 24);
  close(check(box("taper", 2, 2, 3, { topScale: 0.5 })), 7);
});

test("concave extrusion preserves the notch for open and closed rings of either winding", () => {
  const ring = [[0, 0], [4, 0], [4, 3], [3, 3], [3, 1], [1, 1], [1, 3], [0, 3]];
  for (const input of [ring, [...ring, ring[0]].reverse()]) {
    const p = extrude("court", input, 5);
    assert.equal(triangleCount(p), 28);
    close(check(p), (4 * 3 - 2 * 2) * 5);
    let caps = 0;
    for (let i = 0; i < p.indices.length; i += 3) {
      if (Math.abs(p.normals[p.indices[i] * 3 + 1]) !== 1) continue;
      const face = get(p.indices, i / 3).map(j => get(p.positions, j));
      const [x, , z] = face[0].map((a, k) => (a + face[1][k] + face[2][k]) / 3);
      assert.ok(z <= 1 || x <= 1 || x >= 3);
      caps++;
    }
    assert.equal(caps, 12);
  }
  assert.equal(triangleCount(extrude("shell", ring, 5, { caps: false })), 16);
});

test("lathe revolves a profile, closes at poles and keeps radial normals across the seam", () => {
  const barrel = cylinder("barrel", 1, 1, 2, 8);
  close(check(barrel), 4 * Math.SQRT2);
  assert.deepEqual(bounds(barrel), { min: [-1, 0, -1], max: [1, 2, 1] });
  assert.equal(triangleCount(barrel), 32);
  for (const [top, bottom] of [[0, 1], [1, 0]]) {
    const cone = cylinder("cone", top, bottom, 3, 8);
    close(check(cone), 2 * Math.SQRT2);
    assert.equal(triangleCount(cone), 16);
  }
  const vase = lathe("vase", [[0, 0], [1, 0], [2, 1], [1, 2], [0.8, 2.4]], 12);
  check(vase);
  assert.equal(triangleCount(vase), 84);
  const band = lathe("band", [[1, 0], [1, 2]], 8);
  assert.deepEqual(get(band.positions, 0), get(band.positions, 16));
  assert.deepEqual(get(band.normals, 0), get(band.normals, 16));
  close(band.uvs[32] - band.uvs[0], 2 * Math.PI);
});

test("sweep transports a section across vertical and sloping segments with continuous UV distance", () => {
  const square = [[-0.1, -0.1], [0.1, -0.1], [0.1, 0.1], [-0.1, 0.1]];
  const post = sweep("post", [[0, 0, 0], [0, 3, 0]], square);
  close(check(post), 0.12);
  const path = [[0, 0, 0], [0, 2, 0], [0, 2, 0], [1, 3, 1], [2, 3, 1]];
  const rail = sweep("rail", path, square, { caps: false });
  assert.equal(triangleCount(rail), 24);
  check(rail);
  close(Math.max(...rail.uvs), 3 + Math.sqrt(3));
  for (let edge = 0; edge < 4; edge++) {
    for (let segment = 0; segment < 2; segment++) {
      const base = (edge * 3 + segment) * 4;
      assert.deepEqual(get(rail.positions, base + 3), get(rail.positions, base + 4));
      assert.deepEqual(get(rail.uvs, base + 3, 2), get(rail.uvs, base + 4, 2));
    }
  }
});

test("merge offsets indices and transform preserves independent attributes", () => {
  const a = box("a", 2, 4, 1);
  const b = transform(a, { translate: [3, 1, 0], scale: [2, 3, 0.5], rotateY: Math.PI / 2 });
  assert.deepEqual(bounds(b), { min: [2, 1, -2], max: [4, 4, 2] });
  const both = merge("both", [a, b]);
  close(check(both), 32);
  assert.deepEqual(bounds(both), { min: [-1, 0, -2], max: [4, 4, 2] });
  assert.equal(both.indices[36], b.indices[0] + 24);
  both.colors[0] = 0;
  b.uvs[0] = 7;
  assert.equal(a.colors[0], 1);
  assert.notEqual(a.uvs[0], 7);
  assert.deepEqual(bounds(merge("empty", [])), { min: [0, 0, 0], max: [0, 0, 0] });
});

test("non-uniform reflections preserve face orientation and inverse-transpose normals", () => {
  const wedge = extrude("slope", [[0, 0], [2, 0], [0, 1]], 3);
  const b = transform(wedge, { rotateX: 0.4, rotateY: -0.2, rotateZ: 1, scale: [-2, 1, 3] });
  close(check(b), 18);
  for (let i = 0; i < b.indices.length; i += 3) {
    const [a, c] = get(b.indices, i / 3);
    close(dot(get(b.normals, a), sub(get(b.positions, a), get(b.positions, c))), 0);
  }
});

test("paint isolates conflicting corners and filters against the original colors", () => {
  const p = box("panel", 1, 2, 3);
  const count = p.positions.length / 3;
  const old = p.indices.slice();
  let calls = 0;
  assert.equal(paint(p, ({ triangle, corner, color, position, normal, uv }) => {
    assert.deepEqual(color, [1, 1, 1, 1]);
    const i = old[triangle * 3 + corner];
    assert.deepEqual(position, get(p.positions, i));
    assert.deepEqual(normal, get(p.normals, i));
    assert.deepEqual(uv, get(p.uvs, i, 2));
    calls++;
    return [1, 0, 0, 0.5];
  }, v => v.triangle === 0), p);
  assert.equal(calls, 3);
  assert.equal(p.positions.length / 3, count + 2);
  for (let j = 0; j < p.indices.length; j++) {
    assert.deepEqual(get(p.colors, p.indices[j], 4), j < 3 ? [1, 0, 0, 0.5] : [1, 1, 1, 1]);
  }
  paint(p, () => [0.2, 0.4, 0.7, 1]);
  assert.equal(p.positions.length / 3, count + 2);
  check(p);
});

test("projectUV tiles on all three planes, including negative coordinates", () => {
  const p = box("wall", 4, 6, 2);
  for (const [plane, u, v] of [["xz", 0, 2], ["xy", 0, 1], ["yz", 1, 2]]) {
    assert.equal(projectUV(p, { plane, scaleU: 0.5, scaleV: 3 }), p);
    for (let i = 0; i < p.positions.length / 3; i++) {
      assert.deepEqual(get(p.uvs, i, 2), [p.positions[3 * i + u] / 2, p.positions[3 * i + v] * 3]);
    }
  }
});

test("AO darkens a sheltered wall, leaves the roof open and respects radius and occluder selection", () => {
  const house = box("house", 2, 2, 4, { color: [1, 0.5, 0.25, 0.75] });
  const wall = transform(box("wall", 1, 12, 3), { translate: [1.7, 0, 0] });
  const options = { radius: 2, samples: 64, occluders: [house, wall] };
  const ao = bakeVertexAO(house, options);
  assert.ok(ao instanceof Float32Array);
  assert.equal(ao.length, house.positions.length / 3);
  assert.ok(ao.every(v => v >= 0 && v <= 1));
  assert.deepEqual(ao, bakeVertexAO(house, options));
  assert.ok(bakeVertexAO(house, { ...options, radius: 0.1 }).every(v => v === 1));
  assert.ok(bakeVertexAO(house).every(v => v === 1));
  assert.ok(bakeVertexAO(house, { occluders: [] }).every(v => v === 1));
  const combined = bakeVertexAO(merge("pair", [house, wall]), { radius: 2, samples: 64 });
  assert.deepEqual(combined.slice(0, ao.length), ao);
  assert.equal(applyAO(house, ao, 0.5), house);
  let sheltered = 0, open = 0;
  for (let i = 0; i < ao.length; i++) {
    const [nx, ny] = get(house.normals, i);
    if (nx === 1 && house.positions[3 * i + 1] === 0) {
      assert.ok(ao[i] < 0.7);
      sheltered++;
    }
    if (ny === 1) {
      assert.equal(ao[i], 1);
      open++;
    }
    const f = (1 + ao[i]) / 2;
    assert.deepEqual(get(house.colors, i, 4), [f, f / 2, f / 4, 0.75]);
  }
  assert.equal(sheltered, 2);
  assert.equal(open, 4);
});

test("invalid geometry and paint inputs fail before producing unusable buffers", () => {
  const part = box("a", 1, 1, 1);
  assert.throws(() => box("a", 1, 0, 1), RangeError);
  assert.throws(() => extrude("flat", [[1, 1], [2, 2], [3, 3]], 1), RangeError);
  assert.throws(() => cylinder("a", 1, 1, 1, 2), RangeError);
  assert.throws(() => sweep("a", [[0, 0, 0]], []), RangeError);
  assert.throws(() => transform(part, { scale: [1, 1, 0] }), RangeError);
  assert.throws(() => paint(part, () => [1, 0, NaN, 1]), TypeError);
  assert.throws(() => projectUV(part, { plane: "xx" }), RangeError);
  assert.throws(() => bakeVertexAO(part, { samples: 0 }), RangeError);
  assert.throws(() => applyAO(part, new Float32Array(1)), RangeError);
  assert.throws(() => applyAO(part, new Float32Array(24).fill(NaN)), RangeError);
});
