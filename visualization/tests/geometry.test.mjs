import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createFrame, area } from '../src/geo.js';
import { meshSurroundings, meshGround, prismsOf, Mesh, FLAT } from '../src/mesh.js';
import { matrixOf, groundAt, frameOn } from '../src/camera.js';
import { readCity } from '../src/tiles.js';
import { Q } from '../src/sun.js';
import { Scene3D } from '../src/scene3d.js';
import { SceneModel } from '../src/model.js';
import { City } from '../src/city.js';

const load = (n) => JSON.parse(readFileSync(new URL(`../demo/data/${n}`, import.meta.url)));
const scene = load('map-scene.json');
const near = (a, b, tol) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);
const square = (frame, x, y, w, extra) => ({ type: 'Feature', properties: extra, geometry: { type: 'Polygon', coordinates: [[[x, y], [x + w, y], [x + w, y + w], [x, y + w], [x, y]].map((p) => frame.toLngLat(...p))] } });
const top = (mesh) => { const v = new Int16Array(mesh.verts); let h = 0; for (let i = 2; i < v.length; i += 6) h = Math.max(h, v[i]); return h * Q; };

test('the local frame is true to scale and reversible in any city', () => {
  for (const c of [scene.camera.center, { lat: 52.5, lng: 13.4 }, { lat: -33.9, lng: 151.2 }]) {
    const f = createFrame(c), [lng, lat] = f.toLngLat(500, -300), [x, y] = f.toLocal(lng, lat); near(x, 500, 1e-3); near(y, -300, 1e-3);
    near(f.toLocal(c.lng, c.lat + 0.001)[1], 111.2, 0.3); near(f.ppmFor(f.zoomFor(0.7)), 0.7, 1e-9);
  }
  assert.throws(() => createFrame({ lat: NaN, lng: 0 }));
});

test('meshes hold the true height, whatever is drawn', () => {
  const f = createFrame({ lat: 0, lng: -30 }), { meshes, stats } = meshSurroundings({ features: [square(f, 10, 10, 20, { height_m: 42.5 }), square(f, 60, 10, 20, { height_m: null }), square(f, 0, 0, 0.2, { height_m: 9 })] }, f);
  near(top([...meshes.values()][0]), 42.5, Q); assert.deepEqual(stats, { drawn: 2, unknownHeight: 1, replaced: 0, skipped: 1 }); assert.ok(FLAT < 1);
});

test('surroundings batch by material within each cell and retain the original stats', () => {
  const f = createFrame(scene.camera.center);
  const materials = ['default', 'brick', 'glass', 'steel', 'landmark', 'glass'];
  const features = materials.map((material, i) => square(f, 10 + i * 40, 20, 12, { height_m: 10 + i, material }));
  features.push(square(f, 830, 20, 12, { height_m: 50, material: 'brick' }));
  const { stats, meshes } = meshSurroundings({ features }, f);
  assert.ok(meshes instanceof Map);
  assert.deepEqual(stats, { drawn: 7, unknownHeight: 0, replaced: 0, skipped: 0 });
  assert.equal(meshes.size, 6);
  const all = [...meshes.values()];
  assert.deepEqual(new Set(all.map((m) => m.material)), new Set(materials));
  assert.deepEqual(all.filter((m) => m.material === 'brick').map(top), [11, 50]);
  assert.equal(top(all.find((m) => m.material === 'glass')), 15);
});

test('omitted and unsupported materials use the same packed mesh as explicit default', () => {
  const f = createFrame(scene.camera.center);
  const pack = (materials) => meshSurroundings({ features: materials.map((props, i) =>
    square(f, 10 + i * 40, 20, 12, { height_m: i ? null : 23, ...props })) }, f);
  const legacy = pack([{}, {}, {}]);
  assert.equal(legacy.meshes.size, 1);
  assert.equal([...legacy.meshes.values()][0].material, 'default');
  assert.deepEqual(legacy.stats, { drawn: 3, unknownHeight: 2, replaced: 0, skipped: 0 });
  assert.deepEqual(pack([{ material: 'default' }, { material: 'marble' }, { material: '__proto__' }]), legacy);
});

test('hidden and zero-opacity context skip both surfaces and shadows', () => {
  const city = new City(createFrame(scene.camera.center));
  city.setMatrix(new Float64Array(16), 1);
  city.tiles.set('one', { ns: 1, src: { material: 'glass' } });
  const gl = new Proxy({}, { get: (_, name) => () => assert.fail('unexpected draw call: ' + name) });
  for (const state of [{ hidden: true, opacity: 1 }, { hidden: false, opacity: 0 }]) {
    Object.assign(city.around, state);
    city.drawModel(gl);
    city.drawShadows(gl);
  }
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

test('demo ground and surroundings all draw with the listed buildings in place', () => {
  const model = new SceneModel(scene), f = createFrame(scene.camera.center), buildings = load('surroundings.geojson');
  const { stats } = meshSurroundings(buildings, f, [...model.sites.values()]);
  assert.ok(stats.drawn > 1000);
  assert.deepEqual(stats, { drawn: buildings.features.length, unknownHeight: 0, replaced: 0, skipped: 0 });
  assert.deepEqual(meshGround(load('ground.geojson'), f).map((g) => g.kind), ['water', 'park', 'pier', 'road']);
});

test('the vault narrows above its masonry shell and the bridge spans the river at deck height', () => {
  const features = load('surroundings.geojson').features;
  const shell = features.find((f) => f.properties.name === 'Domino Sugar Refinery');
  assert.equal(shell.properties.material, 'brick');
  assert.equal(shell.geometry.coordinates.length, 2);
  const vault = features.filter((f) => f.properties.name?.endsWith('glass vault'));
  assert.equal(vault.length, 9);
  const frame = createFrame(scene.camera.center);
  let base = 38, lastArea = Infinity;
  for (const f of vault) {
    assert.equal(f.properties.material, 'glass');
    assert.equal(f.properties.base_m, base);
    assert.ok(f.properties.height_m > base);
    const footprint = area(prismsOf(f.geometry, frame, 1)[0].rings[0]);
    assert.ok(footprint < lastArea);
    base = f.properties.height_m;
    lastArea = footprint;
  }
  assert.equal(base, 68);
  const deck = features.find((f) => f.properties.name === 'Williamsburg Bridge');
  assert.equal(deck.properties.material, 'steel');
  assert.deepEqual([deck.properties.base_m, deck.properties.height_m], [38, 43]);
  const mesh = [...meshSurroundings({ features: [deck] }, frame).meshes.values()][0];
  const shadowZ = [...mesh.shade].filter((_, i) => i % 4 === 2).map((z) => z * Q);
  assert.deepEqual(new Set(shadowZ), new Set([38, 43]));
});

test('only designated decks lift routes and hiding the context returns paths to grade', () => {
  const model = new SceneModel(structuredClone(scene)), city = new City(model.frame), solid = new Scene3D(city, model);
  const selected = load('surroundings.geojson').features.filter((f) => f.properties.route_deck || f.properties.place_id);
  selected.push(square(model.frame, 0, 0, 20, { height_m: 60, material: 'steel' }));
  solid.setContext({ surroundings: { features: selected } });
  solid.routes();
  assert.equal(solid.deckHeight(10, 10), 0);
  const elevated = () => [...city.lines.values()].filter((l) => l.src.style.elevated);
  const marker = () => solid.marks().find((m) => m.id === 'place:refinery');
  near(marker().at[2], 12 + 68 * scene.surroundings.height_scale, 0.01);
  assert.equal(elevated().filter((l) => l.src.pts.some((p) => p[2] > 43)).length, 2);
  model.scene.surroundings.opacity = 0;
  Object.assign(city.around, model.around());
  solid.routes();
  assert.equal(elevated().length, 0);
  assert.equal(marker().at[2], 12);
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
