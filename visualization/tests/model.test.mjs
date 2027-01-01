import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { SceneModel, applyShortlist, slab } from '../src/model.js';

const read = (name) => JSON.parse(readFileSync(new URL(`../demo/data/${name}`, import.meta.url)));
const scene = read('map-scene.json'), copy = (change) => { const s = structuredClone(scene); change?.(s); return s; };
const one = (s, id) => s.buildings.find((b) => b.building_id === id);

test('only buildings that are not highlighted lose height, and none is ever drawn taller than it is', () => {
  const m = new SceneModel(scene);
  for (const id of m.sites.keys()) {
    const d = m.drawn(id); assert.ok(d.drawnHeight <= (d.trueHeight ?? 0));
    assert.equal(d.scale, d.emphasis === 'muted' ? 0.3 : 1);
  }
  assert.equal(m.drawn('tern-tower').drawnHeight, 96); assert.equal(m.drawn('granite-point').trueHeight, 118);
  m.select('granite-point'); assert.equal(m.drawn('granite-point').drawnHeight, 118);
  assert.equal(m.scene, scene);
});

test('spotlight sends candidates back only while something is shortlisted, and never hides what they are', () => {
  const m = new SceneModel(scene);
  assert.equal(m.emphasisOf('kestrel-house'), 'muted'); assert.match(m.describe('kestrel-house'), /Candidate/);
  m.spotlight = false; assert.equal(m.emphasisOf('kestrel-house'), 'candidate'); m.spotlight = true;
  for (const id of ['tern-tower', 'saltbox-lofts', 'pavilion-court']) m.setEmphasis(id, 'muted');
  assert.equal(m.emphasisOf('kestrel-house'), 'candidate'); assert.equal(m.emphasisOf('granite-point'), 'muted');
});

test('the notice gives the scale that is really drawn, even when the scene words disagree', () => {
  const lie = new SceneModel(copy((s) => { s.surroundings.scale_note = 'Everything is drawn at true height.'; }));
  assert.match(lie.note({ drawn: 5 }), /All others are drawn at 30% of their height/); assert.match(lie.note({ drawn: 5 }), /Everything is drawn/);
  const silent = new SceneModel(copy((s) => { s.surroundings.scale_note = null; })); assert.match(silent.note(), /30%/);
  const m = new SceneModel(scene); assert.equal(m.note({ drawn: 5 }).match(/30%/g).length, 1);
  m.trueHeights = true; assert.doesNotMatch(m.note({ drawn: 5 }) || '', /%/); assert.equal(m.drawn('granite-point').scale, 1);
  const hidden = new SceneModel(copy((s) => { s.surroundings.style = 'hidden'; })); assert.match(hidden.note({ drawn: 5 }), /hidden/); assert.equal(hidden.drawn('granite-point').visible, false);
});

test('unknown heights and shapes are admitted, never invented', () => {
  const m = new SceneModel(scene);
  assert.deepEqual([m.drawn('foundry-12').flat, m.drawn('foundry-12').trueHeight, m.drawn('foundry-12').drawnHeight], [true, null, 0]);
  assert.equal(m.drawn('lark-annex').pin, true); assert.match(m.heightText('lark-annex'), /unknown.*pin/); assert.match(m.heightText('pavilion-court'), /estimated from its floors/);
  assert.match(m.note({ unknownHeight: 2 }), /3 buildings have no recorded height/);
  assert.match(m.describe('pavilion-court'), /not confirmed/);
});

test('a floor that cannot be in the building is not marked on it', () => {
  assert.equal(slab(10, 20), null); assert.equal(slab(-1, 20), null); assert.deepEqual(slab(1, 20), [0, 3.1]); assert.equal(slab(6, 17)[1], 17);
  const m = new SceneModel(copy((s) => { one(s, 'cooper-row').homes[0].floor = 30; }));
  assert.deepEqual(m.sites.get('cooper-row').floors, []); assert.match(m.homesText('cooper-row')[0], /does not fit/);
});

test('a new scene keeps the selection, and a broken one changes nothing', () => {
  const m = new SceneModel(scene); m.select('tern-tower');
  m.load(copy((s) => { one(s, 'tern-tower').label = '$1'; })); assert.equal(m.selected, 'tern-tower');
  const before = m.sites;
  for (const bad of [null, { schema_version: '2.0' }, copy((s) => { delete s.routes; }), copy((s) => { s.surroundings.height_scale = 0; }), copy((s) => { s.buildings[0].emphasis = 'loud'; }), copy((s) => { s.camera.center.lat = null; })]) assert.throws(() => m.load(bad));
  assert.equal(m.sites, before);
  m.load(copy((s) => { s.buildings.shift(); })); assert.equal(m.selected, null);
});

test('a broken outline becomes a pin and is reported', () => {
  const m = new SceneModel(copy((s) => { s.buildings[0].footprint.coordinates = [[[1, 1], [1, 1], [1, 1], [1, 1]]]; }));
  assert.equal(m.drawn('tern-tower').pin, true); assert.match(m.problems[0], /tern-tower/);
});

test('emphasis follows a shortlist document by the shared rule', () => {
  const entry = (listing_id, interest, verdict = 'fit') => ({ listing_id, interest, verdict });
  const out = applyShortlist(scene, { entries: [entry('tern-tower-22d', 'passed'), entry('tern-tower-9a', 'visiting', 'miss'), entry('saltbox-lofts-6f', 'passed'), entry('cooper-row-2', 'none', 'check'), entry('mill-and-main-4', 'none', 'miss')] }, { focus: 'granite-point' });
  const got = Object.fromEntries(out.buildings.map((b) => [b.building_id, b.emphasis]));
  assert.deepEqual([got['tern-tower'], got['saltbox-lofts'], got['cooper-row'], got['mill-and-main'], got['granite-point'], got['foundry-12']], ['interested', 'muted', 'candidate', 'muted', 'focus', 'muted']);
  assert.equal(one(scene, 'saltbox-lofts').emphasis, 'interested');
});

test('a selected building is not taken for a shortlisted one', () => {
  const m = new SceneModel(copy((s) => { for (const b of s.buildings) if (b.emphasis === 'interested') b.emphasis = 'candidate'; one(s, 'kestrel-house').emphasis = 'focus'; }));
  assert.equal(m.selected, 'kestrel-house'); assert.equal(m.emphasisOf('kestrel-house'), 'focus');
  assert.equal(m.shortlisted(), false); assert.equal(m.emphasisOf('tern-tower'), 'candidate');
  assert.match(m.describe('kestrel-house'), /Selected/); assert.doesNotMatch(m.describe('kestrel-house'), /shortlisted|candidate/i);
  assert.equal(m.order()[0], 'kestrel-house'); // first in the signs' Tab order
  m.select(null); assert.doesNotMatch(m.describe('kestrel-house'), /shortlisted|candidate/i);
  m.setEmphasis('kestrel-house', 'interested'); assert.match(m.describe('kestrel-house'), /Shortlisted/);
});

test('selecting the only shortlisted building does not bring the candidates back up', () => {
  const only = (e) => copy((s) => { for (const b of s.buildings) if (b.emphasis === 'interested') b.emphasis = 'candidate'; one(s, 'tern-tower').emphasis = e; });
  const m = new SceneModel(only('interested')); assert.equal(m.emphasisOf('kestrel-house'), 'muted');
  m.load(only('focus')); m.select('tern-tower'); assert.equal(m.emphasisOf('kestrel-house'), 'muted');
});

test('the notice is not fooled by a number that only contains the right one', () => {
  const at = (k, words) => new SceneModel(copy((s) => { s.surroundings.height_scale = k; s.surroundings.scale_note = words; })).note({ drawn: 5 });
  assert.match(at(0.05, 'Others are drawn at 95% of their height.'), /All others are drawn at 5% of their height/);
  assert.doesNotMatch(at(0.05, 'Others are drawn at 95% of their height.'), /95%/);
  assert.equal(at(0.3, 'Others are drawn at 30% of their height.').match(/30%/g).length, 1);
});
