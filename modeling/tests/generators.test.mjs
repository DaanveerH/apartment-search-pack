import assert from "node:assert/strict";
import test from "node:test";
import { bounds, merge, transform, triangleCount } from "../src/part.js";
import {
  block, groundPlane, rowhouse, streetLamp, streetTree,
  suspensionBridge, vaultDomeWorks, waterPlane, waterTower,
} from "../src/generators.js";

const close = (a, b, epsilon = 1e-5) => assert.ok(Math.abs(a - b) < epsilon, a + " ≠ " + b);

function validate(p) {
  const { positions: v, normals: n, colors, uvs, indices } = p;
  assert.ok(p.name.length > 0);
  const size = v.length / 3;
  for (const [buffer, stride] of [[v, 3], [n, 3], [colors, 4], [uvs, 2]]) {
    assert.ok(buffer instanceof Float32Array);
    assert.equal(buffer.length, size * stride);
    assert.ok(buffer.every(Number.isFinite));
  }
  assert.ok(colors.every(c => c >= 0 && c <= 1));
  assert.ok(indices instanceof Uint32Array);
  assert.ok(indices.length > 0 && indices.length % 3 === 0);
  assert.ok(indices.every(i => i < size));
  assert.equal(new Set(indices).size, size);
  for (let i = 0; i < n.length; i += 3) close(Math.hypot(n[i], n[i + 1], n[i + 2]), 1);
  for (let i = 0; i < indices.length; i += 3) {
    const a = indices[i] * 3, b = indices[i + 1] * 3, c = indices[i + 2] * 3;
    const ux = v[b] - v[a], uy = v[b + 1] - v[a + 1], uz = v[b + 2] - v[a + 2];
    const vx = v[c] - v[a], vy = v[c + 1] - v[a + 1], vz = v[c + 2] - v[a + 2];
    const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx;
    for (const j of [a, b, c]) {
      if (!(x * n[j] + y * n[j + 1] + z * n[j + 2] > 0)) {
        assert.fail(p.name + " has an empty or reversed triangle at " + i / 3);
      }
    }
  }
  const { min, max } = bounds(p);
  close(min[0], -max[0]);
  close(min[2], -max[2]);
  close(min[1], 0);
}

const budgets = [
  [rowhouse, 4000], [block, 11000], [waterTower, 1500], [streetLamp, 750],
  [streetTree, 1100], [vaultDomeWorks, 16500], [suspensionBridge, 7500],
  [groundPlane, 2], [waterPlane, 2],
];

for (const [make, budget] of budgets) {
  test(make.name + " produces valid, deterministic buffers within budget", () => {
    const spec = Object.freeze({ seed: "side-street" });
    const full = make(spec), low = make({ ...spec, detail: 0 });
    validate(full);
    validate(low);
    assert.deepEqual(full, make(spec));
    assert.ok(triangleCount(full) <= budget);
    if (budget > 2) assert.ok(triangleCount(low) < triangleCount(full) * 0.58);
  });
}

test("different seeds vary glass, timber and foliage", () => {
  for (const make of [rowhouse, block, waterTower, streetTree, vaultDomeWorks]) {
    assert.notDeepEqual(make({ seed: 0 }).colors, make({ seed: 7 }).colors);
  }
});

test("window glass sits behind masonry and trim projects past it", () => {
  const palette = { wall: "#ff0000", glass: [0, 0, 1], trim: [0, 1, 0] };
  const p = rowhouse({ palette, lit: 0, chimney: false });
  const layers = [[], [], []];
  for (let i = 0; i < p.positions.length / 3; i++) {
    const y = p.positions[3 * i + 1], z = p.positions[3 * i + 2];
    if (p.normals[3 * i + 2] < 0.99 || z < 5 || y < 3.3 || y > 11.5) continue;
    const rgb = p.colors.slice(i * 4, i * 4 + 3);
    if (rgb.filter(n => n > 0).length === 1) layers[rgb.findIndex(n => n > 0)].push(z);
  }
  const [wall, trim, glass] = layers;
  assert.ok(layers.every(values => values.length > 5));
  assert.ok(Math.max(...glass) + 0.08 < Math.min(...wall));
  assert.ok(Math.max(...trim) > Math.min(...wall) + 0.08);
});

test("roof profiles, chimney and floors change the silhouette inside the given lot", () => {
  const spec = { width: 6, depth: 9, floors: 3, floorHeight: 3.4, chimney: false };
  const flat = rowhouse(spec);
  for (const roof of ["mansard", "gable"]) {
    const p = rowhouse({ ...spec, roof });
    validate(p);
    const { max } = bounds(p);
    close(max[0], 3);
    close(max[2], 4.5);
    assert.ok(max[1] > bounds(flat).max[1] + 1);
  }
  assert.ok(bounds(rowhouse({ ...spec, chimney: true })).max[1] > bounds(flat).max[1]);
  close(bounds(rowhouse({ ...spec, floors: 4 })).max[1] - bounds(flat).max[1], 3.4);
});

test("roof services, trees and lamps scale with their envelopes", () => {
  const tank = waterTower({ radius: 2, height: 7 });
  assert.deepEqual(bounds(tank).max, [2, 7, 2]);
  const roof = block({ waterTower: false });
  assert.ok(bounds(block()).max[1] > bounds(roof).max[1]);
  assert.ok(triangleCount(block()) - triangleCount(roof) === triangleCount(waterTower()));
  const tree = streetTree({ height: 8, radius: 2.5 });
  assert.deepEqual(bounds(tree).max, [2.5, 8, 2.5]);
  close(bounds(streetLamp({ height: 5 })).max[1], 5);
});

test("each glass tier follows the vault and the stack is optional", () => {
  const spec = { width: 36, height: 15, radius: 7, stack: false, palette: { glass: "#0000ff" } };
  for (const tiers of [1, 5, 9]) {
    const p = vaultDomeWorks({ ...spec, tiers });
    validate(p);
    const slopes = new Set();
    for (let i = 0; i < p.positions.length; i += 3) {
      if (p.colors[i / 3 * 4] !== 0 || p.positions[i + 1] < 16 || p.normals[i + 2] <= 0) continue;
      const ny = p.normals[i + 1];
      if (ny > 0 && ny < 1) slopes.add(ny.toFixed(4));
    }
    assert.equal(slopes.size, tiers);
  }
  const shell = vaultDomeWorks(spec);
  assert.ok(bounds(vaultDomeWorks({ ...spec, stack: true })).max[1] > bounds(shell).max[1]);
});

test("bridge dimensions and symmetric suspender tops follow a catenary", () => {
  const p = suspensionBridge({ span: 180, width: 15, towerHeight: 46, deckHeight: 16 });
  assert.deepEqual(bounds(p), { min: [-90, 0, -7.5], max: [90, 46, 7.5] });
  // The upward caps in this part of the open span are the suspender tops.
  const caps = new Map();
  for (let i = 0; i < p.positions.length; i += 3) {
    const [x, y, z] = p.positions.subarray(i, i + 3);
    if (p.normals[i + 1] < 0.99999 || z <= 0 || y < 18 || Math.abs(x) >= 45) continue;
    if (!caps.has(y)) caps.set(y, []);
    caps.get(y).push(x);
  }
  const heights = [...caps.keys()].sort((a, b) => a - b);
  assert.ok(heights.length >= 9);
  for (const points of caps.values()) close(Math.min(...points), -Math.max(...points));
  // On a catenary y(x) - y(0) = a * (cosh(x/a) - 1). Infer x/a from
  // two measured rises and independently check the horizontal distance.
  const k = Math.floor((heights.length - 1) / 2);
  const first = heights[k] - heights[0], second = heights[2 * k] - heights[0];
  const angle = Math.acosh(second / (2 * first) - 1);
  const x = caps.get(heights[k]).filter(v => v > 0);
  const distance = x.reduce((sum, value) => sum + value, 0) / x.length;
  close(first, distance / angle * (Math.cosh(angle) - 1), 0.001);
});

test("ground and water tile in metres with upward normals and RGBA color", () => {
  const color = [0.125, 0.25, 0.5, 0.75];
  for (const make of [groundPlane, waterPlane]) {
    const p = make({ width: 12, depth: 8, color });
    assert.deepEqual(bounds(p), { min: [-6, 0, -4], max: [6, 0, 4] });
    for (let i = 0; i < 4; i++) {
      assert.equal(p.normals[3 * i + 1], 1);
      assert.deepEqual(Array.from(p.colors.slice(4 * i, 4 * i + 4)), color);
      assert.equal(Math.abs(p.uvs[2 * i]), 6);
      assert.equal(Math.abs(p.uvs[2 * i + 1]), 4);
    }
  }
});

test("a full-detail street stays below 160k triangles and merges beyond 16-bit indices", () => {
  const street = [vaultDomeWorks(), suspensionBridge(), groundPlane(), waterPlane()];
  const roofs = ["flat", "gable", "mansard"];
  for (let i = 0; i < 18; i++) {
    const seed = i + 1;
    const home = rowhouse({ seed, roof: roofs[i % 3] });
    street.push(transform(home, { translate: [8 * i, 0, 0] }));
    if (i % 6 === 0) street.push(block({ seed }));
    if (i % 3 !== 0) street.push(streetTree({ seed }), streetLamp());
  }
  const scene = merge("street", street);
  assert.ok(triangleCount(scene) < 160000);
  assert.ok(scene.indices.some(i => i > 65535));
  assert.ok(scene.indices.every(i => i < scene.positions.length / 3));
  assert.equal(triangleCount(scene), street.reduce((n, p) => n + triangleCount(p), 0));
});

test("generators reject invalid dimensions and impossible counts", () => {
  assert.throws(() => rowhouse({ roof: "unknown" }), RangeError);
  assert.throws(() => rowhouse({ floors: 2.5 }), RangeError);
  assert.throws(() => block({ width: -1 }), RangeError);
  assert.throws(() => vaultDomeWorks({ tiers: 0 }), RangeError);
  assert.throws(() => suspensionBridge({ deckHeight: 40, towerHeight: 20 }), RangeError);
  assert.throws(() => streetLamp({ height: 0 }), RangeError);
  assert.throws(() => streetTree({ radius: NaN }), RangeError);
  assert.throws(() => waterPlane({ color: [1, -1, 0, 1] }), TypeError);
});

test("scene height and story inputs agree with explicit floors and floor height", () => {
  for (const make of [rowhouse, block]) {
    const spec = { width: 10, depth: 12, material: "brick", seed: 12 };
    const p = make({ ...spec, height: 15, stories: 5 });
    assert.deepEqual(p, make({ ...spec, floorHeight: 3, floors: 5 }));
  }
  assert.deepEqual(suspensionBridge({ deckWidth: 19 }), suspensionBridge({ width: 19 }));
  const works = vaultDomeWorks({ width: 42, depth: 28, baseHeight: 18, height: 29, vaultHeight: 11, stack: false });
  validate(works);
  close(bounds(works).max[1], 29, 0.4);
  const glass = block({ width: 34, depth: 27, stories: 22, height: 72, material: "glass" });
  validate(glass);
  assert.ok(bounds(glass).max[1] > 72 && triangleCount(glass) < 6500);
  const pier = block({ width: 2, depth: 2, height: 14, material: "steel" });
  validate(pier);
  assert.deepEqual(bounds(pier).max, [1, 14, 1]);
});

test("emission weights distinguish lit panes and lanterns from ordinary surfaces", () => {
  const alpha = p => p.colors.filter((_, i) => i % 4 === 3);
  const dark = rowhouse({ lit: 0 }), light = rowhouse({ lit: 1 });
  assert.deepEqual(dark.positions, light.positions);
  assert.ok(alpha(dark).every(v => v === 0));
  assert.ok(alpha(light).some(v => v === 1));
  assert.ok(alpha(light).some(v => v === 0));
  assert.ok(alpha(groundPlane()).every(v => v === 0));
  assert.ok(alpha(streetLamp()).some(v => v === 1));
  assert.ok(alpha(vaultDomeWorks()).some(v => v > 0 && v < 1));
  const lamp = streetLamp({ palette: { light: [0.93, 0.78, 0.2, 0.5] } });
  assert.ok(alpha(lamp).some(v => v === 0.5));
});

test("changing detail keeps the front entrance, lit bays and chimney placement", () => {
  function features(p) {
    const windows = [], door = [];
    let chimney = false;
    for (let i = 0; i < p.positions.length / 3; i++) {
      const [x, y, z] = p.positions.subarray(3 * i, 3 * i + 3);
      if (y > 15 && z < 0) chimney = true;
      if (z < 6 || p.normals[i * 3 + 2] < 0.99) continue;
      const [r, g, b, a] = p.colors.subarray(4 * i, 4 * i + 4);
      if (a === 1) windows.push([x, y]);
      if (r === 1 && !g && b === 1) door.push(x);
    }
    const centers = [];
    for (let i = 0; i < windows.length; i += 4) {
      const [x, y] = windows[i], [u, v] = windows[i + 2];
      centers.push([Math.round((x + u) * 5), Math.floor((y + v) / 7)]);
    }
    assert.ok(door.length && centers.length);
    return { windows: centers.sort(), door: Math.sign(door[0]), chimney };
  }
  for (const seed of [13, 27, 52]) {
    const spec = { width: 17, depth: 14, height: 14, stories: 4, roof: "flat", seed,
      lit: 0.5, palette: { door: "#ff00ff" } };
    assert.deepEqual(features(rowhouse(spec)), features(rowhouse({ ...spec, detail: 0 })));
  }
});
