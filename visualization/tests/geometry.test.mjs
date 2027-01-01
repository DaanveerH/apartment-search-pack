import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createFrame, area } from '../src/geo.js';
import { meshSurroundings, meshGround, prismsOf, Mesh, FLAT } from '../src/mesh.js';
import { matrixOf, groundAt, frameOn } from '../src/camera.js';
import { readCity } from '../src/tiles.js';
import { Q } from '../src/sun.js';
import { City } from '../src/city.js';

const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);
const square = (frame, x, y, w, extra) => ({ type: 'Feature', properties: extra, geometry: { type: 'Polygon', coordinates: [[[x, y], [x + w, y], [x + w, y + w], [x, y + w], [x, y]].map((p) => frame.toLngLat(...p))] } });
const top = (mesh) => { const v = new Int16Array(mesh.verts); let h = 0; for (let i = 2; i < v.length; i += 6) h = Math.max(h, v[i]); return h * Q; };

test('the local frame is true to scale and reversible in any city', () => {
  for (const c of [{ lat: 0.01, lng: -30 }, { lat: 52.5, lng: 13.4 }, { lat: -33.9, lng: 151.2 }]) {
    const f = createFrame(c), [lng, lat] = f.toLngLat(500, -300), [x, y] = f.toLocal(lng, lat); near(x, 500, 1e-3); near(y, -300, 1e-3);
    near(f.toLocal(c.lng, c.lat + 0.001)[1], 111.2, 0.3); near(f.ppmFor(f.zoomFor(0.7)), 0.7, 1e-9);
  }
  assert.throws(() => createFrame({ lat: NaN, lng: 0 }));
});

test('meshes hold the true height, whatever is drawn', () => {
  const f = createFrame({ lat: 0, lng: -30 }), { meshes, stats } = meshSurroundings({ features: [square(f, 10, 10, 20, { height_m: 42.5 }), square(f, 60, 10, 20, { height_m: null }), square(f, 0, 0, 0.2, { height_m: 9 })] }, f);
  near(top([...meshes.values()][0]), 42.5, Q); assert.deepEqual(stats, { drawn: 2, unknownHeight: 1, replaced: 0, skipped: 1 }); assert.ok(FLAT < 1);
});

test('a listed building is not drawn twice, by id or by place', () => {
  const f = createFrame({ lat: 0, lng: -30 }), ring = [[0, 0], [20, 0], [20, 20], [0, 20]];
  const { stats } = meshSurroundings({ features: [square(f, 1, 1, 18, { height_m: 30 }), square(f, 500, 0, 20, { height_m: 30, building_id: 'mine' }), square(f, 40, 0, 20, { height_m: 30 })] }, f, [{ id: 'mine', ring }, { id: 'pin', ring: null }]);
  assert.equal(stats.replaced, 2); assert.equal(stats.drawn, 1);
});

test('courtyards stay open and rings may wind either way', () => {
  const f = createFrame({ lat: 0, lng: -30 }), ring = (a, b) => [[a, a], [b, a], [b, b], [a, b], [a, a]].map((p) => f.toLngLat(...p));
  for (const hole of [ring(20, 40), ring(20, 40).reverse()]) {
    const [p] = prismsOf({ type: 'Polygon', coordinates: [ring(0, 60).reverse(), hole] }, f, 10); assert.ok(area(p.rings[0]) > 0 && area(p.rings[1]) < 0);
    const m = new Mesh(30, 30); m.prism(p.rings, 10, 0, 0, null); const { verts, faces } = m.pack(), v = new Int16Array(verts); let roof = 0;
    for (let i = 0; i < faces.length; i += 3) { const [a, b, c] = [0, 1, 2].map((k) => faces[i + k] * 6), z = [a, b, c].every((k) => v[k + 2] === 10 / Q); if (z) roof += Math.abs((v[b] - v[a]) * (v[c + 1] - v[a + 1]) - (v[c] - v[a]) * (v[b + 1] - v[a + 1])) / 2 * Q * Q; }
    near(roof, 60 * 60 - 20 * 20, 2);
  }
});

test('the camera, its inverse and the framing agree', () => {
  const W = 900, H = 600, cam = { x: 40, y: -20, ppm: 0.5, bearing: 33, pitch: 60 }, m = matrixOf(cam, W, H);
  const see = (mm, x, y, z) => { const w = mm[3] * x + mm[7] * y + mm[11] * z + mm[15]; return [((mm[0] * x + mm[4] * y + mm[8] * z + mm[12]) / w / 2 + 0.5) * W, (0.5 - (mm[1] * x + mm[5] * y + mm[9] * z + mm[13]) / w / 2) * H]; };
  const mid = see(m, 40, -20, 0); near(mid[0], W / 2, 1e-6); near(mid[1], H / 2, 1e-6);
  const g = groundAt(cam, W, H, 200, 450), back = see(m, ...g, 0); near(back[0], 200, 1e-6); near(back[1], 450, 1e-6); assert.equal(groundAt({ ...cam, pitch: 78 }, W, H, 450, 0), null);
  const pts = [[0, 0, 0], [900, 200, 0], [400, 900, 120]], fit = matrixOf(frameOn(pts, { W, H, bearing: 20, pitch: 55 }), W, H);
  for (const p of pts) { const [x, y] = see(fit, ...p); assert.ok(x > -2 && x < W + 2 && y > -2 && y < H + 2); }
});

test('demo ground and surroundings all draw', () => {
  const load = (n) => JSON.parse(readFileSync(new URL(`../demo/data/${n}`, import.meta.url))), f = createFrame({ lat: 0.01, lng: -30 });
  const { stats } = meshSurroundings(load('surroundings.geojson'), f); assert.equal(stats.skipped, 0); assert.ok(stats.drawn > 1000);
  assert.deepEqual(meshGround(load('ground.geojson'), f).map((g) => g.kind), ['water', 'park', 'pier', 'road']);
});

// A tiny vector tile, written by hand: enough to prove the reader against the published format.
const varint = (n) => { const o = []; do { const b = n % 128; n = Math.floor(n / 128); o.push(n ? b | 128 : b); } while (n); return o; };
const bytes = (tag, body) => [...varint(tag * 8 + 2), ...varint(body.length), ...body], number = (tag, n) => [...varint(tag * 8), ...varint(n)], words = (s) => [...new TextEncoder().encode(s)];
const zig = (n) => (n < 0 ? -n * 2 - 1 : n * 2);
function geometry(rings, closed = true) { let x = 0, y = 0; const o = []; for (const r of rings) { r.forEach(([a, b], i) => { if (i < 2) o.push(i ? ((r.length - 1) << 3) | 2 : (1 << 3) | 1); o.push(zig(a - x), zig(b - y)); x = a; y = b; }); if (closed) o.push(15); } return o.flatMap(varint); }
function layer(name, features) {
  const keys = [], values = [], out = [...bytes(1, words(name))];
  for (const { props, geom, type } of features) { const tags = Object.entries(props).flatMap(([k, v]) => { if (!keys.includes(k)) keys.push(k); values.push(v); return [...varint(keys.indexOf(k)), ...varint(values.length - 1)]; }); out.push(...bytes(2, [...bytes(2, tags), ...number(3, type), ...bytes(4, geom)])); }
  for (const k of keys) out.push(...bytes(3, words(k))); for (const v of values) out.push(...bytes(4, typeof v === 'string' ? bytes(1, words(v)) : number(5, v)));
  return bytes(3, [...out, ...number(5, 4096), ...number(15, 2)]);
}
test('buildings, water and streets are read from a vector tile', () => {
  const box = (a, b) => [[a, a], [b, a], [b, b], [a, b]], hole = [[140, 140], [140, 160], [160, 160], [160, 140]];
  const tile = new Uint8Array([...layer('building', [{ type: 3, props: { render_height: 24, render_min_height: 3 }, geom: geometry([box(100, 200), hole, box(300, 340)]) }, { type: 3, props: { render_height: 9, hide_3d: 1 }, geom: geometry([box(10, 20)]) }]), ...layer('water', [{ type: 3, props: { class: 'river' }, geom: geometry([box(500, 900)]) }]), ...layer('transportation', [{ type: 2, props: { class: 'primary' }, geom: geometry([[[0, 0], [400, 300]]], false) }, { type: 2, props: { class: 'rail' }, geom: geometry([[[0, 0], [9, 9]]], false) }]), ...layer('poi', [])]);
  const { surroundings: s, ground: g } = readCity(tile, { z: 14, x: 6826, y: 8191 });
  assert.deepEqual(s.features.map((f) => [f.properties.height_m, f.properties.base_m, f.geometry.coordinates.length]), [[24, 3, 2], [24, 3, 1]]);
  assert.deepEqual(g.features.map((f) => f.properties.kind), ['water', 'road']);
  const [lng, lat] = s.features[0].geometry.coordinates[0][0]; near(lng, ((6826 + 100 / 4096) / 16384) * 360 - 180, 1e-9); assert.ok(lat > 0 && lat < 0.022);
  assert.deepEqual(readCity(new Uint8Array(), { z: 14, x: 0, y: 0 }).surroundings.features, []);
});

test('what changed while the graphics context was lost is still right when it returns', () => {
  // Answers every WebGL call well enough to build buffers, and draws nothing.
  const gl = () => new Proxy({}, { get: (t, k) => (/^[A-Z0-9_]+$/.test(k) ? k : (...a) => (/Parameter$/.test(k) ? (a[1] === 'ACTIVE_UNIFORMS' ? 0 : 1) : {})) });
  const city = new City(createFrame({ lat: 0, lng: 0 })), map = { triggerRepaint() {} }, pts = [[0, 0, 0], [9, 0, 0]], mesh = () => { const m = new Mesh(0, 0); m.prism([[[0, 0], [9, 0], [9, 9], [0, 9]]], 20, 0, 0, null); return m.pack(); };
  city.start(map, gl()); city.setGround([]); city.setTile('old', mesh()); city.setTile('kept', mesh()); city.setSite('gone', mesh(), pts, pts); city.setSite('stays', mesh(), pts, pts); city.setLine('path:a', { pts }); city.setLine('path:b', { pts });
  city.forget();
  city.dropTile('old'); city.dropSite('gone'); city.dropLine('path:a'); city.setLine('path:c', { pts }); city.setSite('new', mesh(), pts, pts);
  city.start(map, gl());
  assert.deepEqual([...city.tiles.keys()], ['kept']); assert.deepEqual([...city.sites.keys()], ['stays', 'new']);
  assert.deepEqual([...city.lines.keys()].sort(), ['edge:new', 'edge:stays', 'frame:new', 'frame:stays', 'path:b', 'path:c']);
  assert.ok([...city.sites.values()].every((s) => s.g)); assert.ok([...city.lines.values()].every((l) => l.n > 0)); assert.equal(city.ground[0].kind, 'land');
});
