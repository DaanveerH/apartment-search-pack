import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { SceneModel, applyShortlist, slab } from '../src/model.js';

const read = (name) => JSON.parse(readFileSync(new URL(`../demo/data/${name}`, import.meta.url)));
const scene = read('map-scene.json'), copy = (change) => { const s = structuredClone(scene); change?.(s); return s; };
const one = (s, id) => s.buildings.find((b) => b.building_id === id);

test('the demo keeps nine archetypes, three connected journeys and its camera origin', () => {
  const model = new SceneModel(scene), { lng, lat } = scene.camera.center;
  assert.ok(Math.hypot(...model.frame.toLocal(lng, lat)) < 1e-6);
  assert.equal(model.sites.size, 9);
  assert.equal(model.sites.get('harbor-wisp').b.homes.length, 2);
  const court = model.sites.get('kiln-paper-lofts');
  assert.equal(court.prisms[0].rings.length, 2);
  assert.equal(court.b.badge, '1');
  assert.equal(model.sites.get('cobalt-weave').b.confirmed, false);
  assert.equal(model.routes.length, 3);
  assert.deepEqual(model.routes.map((r) => r.parts.find((p) => p.mode !== 'walk').mode), ['ferry', 'subway', 'bike']);
  for (const r of model.routes) {
    assert.equal(model.emphasisOf(r.building_id), 'interested');
    const destination = scene.places.find((p) => p.id === r.destination_id);
    assert.equal(destination.kind, 'destination');
    const { lng, lat } = destination.location;
    assert.deepEqual(r.parts.at(-1).path.at(-1), [lng, lat]);
    for (let i = 1; i < r.parts.length; i++) assert.deepEqual(r.parts[i-1].path.at(-1), r.parts[i].path[0]);
  }
});

test('only buildings that are not highlighted lose height, and none is ever drawn taller than it is', () => {
  const m = new SceneModel(scene);
  for (const id of m.sites.keys()) {
    const d = m.drawn(id); assert.ok(d.drawnHeight <= (d.trueHeight ?? 0));
    assert.equal(d.scale, d.emphasis === 'muted' ? scene.surroundings.height_scale : 1);
  }
  assert.equal(m.drawn('harbor-wisp').drawnHeight, 96); assert.equal(m.drawn('glint-spire').trueHeight, 118);
  m.select('glint-spire'); assert.equal(m.drawn('glint-spire').drawnHeight, 118);
  assert.equal(m.scene, scene);
});

test('spotlight sends candidates back only while something is shortlisted, and never hides what they are', () => {
  const m = new SceneModel(scene);
  assert.equal(m.emphasisOf('folio-house'), 'muted'); assert.match(m.describe('folio-house'), /Candidate/);
  m.spotlight = false; assert.equal(m.emphasisOf('folio-house'), 'candidate'); m.spotlight = true;
  for (const id of ['harbor-wisp', 'kiln-paper-lofts', 'cobalt-weave']) m.setEmphasis(id, 'muted');
  assert.equal(m.emphasisOf('folio-house'), 'candidate'); assert.equal(m.emphasisOf('glint-spire'), 'muted');
});

test('the notice gives the scale that is really drawn, even when the scene words disagree', () => {
  const lie = new SceneModel(copy((s) => { s.surroundings.scale_note = 'Everything is drawn at true height.'; }));
  assert.match(lie.note({ drawn: 5 }), /All others are drawn at 70% of their height/); assert.match(lie.note({ drawn: 5 }), /Everything is drawn/);
  const silent = new SceneModel(copy((s) => { s.surroundings.scale_note = null; })); assert.match(silent.note(), /70%/);
  const m = new SceneModel(scene); assert.equal(m.note({ drawn: 5 }).match(/70%/g).length, 1);
  m.trueHeights = true; assert.doesNotMatch(m.note({ drawn: 5 }) || '', /%/); assert.equal(m.drawn('glint-spire').scale, 1);
  const hidden = new SceneModel(copy((s) => { s.surroundings.style = 'hidden'; })); assert.match(hidden.note({ drawn: 5 }), /hidden/); assert.equal(hidden.drawn('glint-spire').visible, false);
});

test('unknown heights and shapes are admitted, never invented', () => {
  const m = new SceneModel(scene);
  assert.deepEqual([m.drawn('inkbell-works').flat, m.drawn('inkbell-works').trueHeight, m.drawn('inkbell-works').drawnHeight], [true, null, 0]);
  assert.equal(m.drawn('pipit-annex').pin, true); assert.match(m.heightText('pipit-annex'), /unknown.*pin/); assert.match(m.heightText('cobalt-weave'), /estimated from its floors/);
  assert.match(m.note({ unknownHeight: 2 }), /3 buildings have no recorded height/);
  assert.match(m.describe('cobalt-weave'), /not confirmed/);
});

test('a floor that cannot be in the building is not marked on it', () => {
  assert.equal(slab(10, 20), null); assert.equal(slab(-1, 20), null); assert.deepEqual(slab(1, 20), [0, 3.1]); assert.equal(slab(6, 17)[1], 17);
  const m = new SceneModel(copy((s) => { one(s, 'sketchbook-row').homes[0].floor = 30; }));
  assert.deepEqual(m.sites.get('sketchbook-row').floors, []); assert.match(m.homesText('sketchbook-row')[0], /does not fit/);
});

test('a new scene keeps the selection, and a broken one changes nothing', () => {
  const m = new SceneModel(scene); m.select('harbor-wisp');
  m.load(copy((s) => { one(s, 'harbor-wisp').label = '$1'; })); assert.equal(m.selected, 'harbor-wisp');
  const before = m.sites;
  for (const bad of [null, { schema_version: '2.0' }, copy((s) => { delete s.routes; }), copy((s) => { s.surroundings.height_scale = 0; }), copy((s) => { s.buildings[0].emphasis = 'loud'; }), copy((s) => { s.camera.center.lat = null; })]) assert.throws(() => m.load(bad));
  assert.equal(m.sites, before);
  m.load(copy((s) => { s.buildings.shift(); })); assert.equal(m.selected, null);
});

test('a broken outline becomes a pin and is reported', () => {
  const m = new SceneModel(copy((s) => { s.buildings[0].footprint.coordinates = [[[1, 1], [1, 1], [1, 1], [1, 1]]]; }));
  assert.equal(m.drawn('harbor-wisp').pin, true); assert.match(m.problems[0], /harbor-wisp/);
});

test('emphasis follows a shortlist document by the shared rule', () => {
  const entry = (listing_id, interest, verdict = 'fit') => ({ listing_id, interest, verdict });
  const out = applyShortlist(scene, { entries: [entry('harbor-wisp-22d', 'passed'), entry('harbor-wisp-9a', 'visiting', 'miss'), entry('kiln-paper-lofts-6f', 'passed'), entry('sketchbook-row-2', 'none', 'check'), entry('dovetail-yard-4', 'none', 'miss')] }, { focus: 'glint-spire' });
  const got = Object.fromEntries(out.buildings.map((b) => [b.building_id, b.emphasis]));
  assert.deepEqual([got['harbor-wisp'], got['kiln-paper-lofts'], got['sketchbook-row'], got['dovetail-yard'], got['glint-spire'], got['inkbell-works']], ['interested', 'muted', 'candidate', 'muted', 'focus', 'muted']);
  assert.equal(one(scene, 'kiln-paper-lofts').emphasis, 'interested');
});

test('a selected building is not taken for a shortlisted one', () => {
  const m = new SceneModel(copy((s) => { for (const b of s.buildings) if (b.emphasis === 'interested') b.emphasis = 'candidate'; one(s, 'folio-house').emphasis = 'focus'; }));
  assert.equal(m.selected, 'folio-house'); assert.equal(m.emphasisOf('folio-house'), 'focus');
  assert.equal(m.shortlisted(), false); assert.equal(m.emphasisOf('harbor-wisp'), 'candidate');
  assert.match(m.describe('folio-house'), /Selected/); assert.doesNotMatch(m.describe('folio-house'), /shortlisted|candidate/i);
  assert.equal(m.order()[0], 'folio-house'); // first in the signs' Tab order
  m.select(null); assert.doesNotMatch(m.describe('folio-house'), /shortlisted|candidate/i);
  m.setEmphasis('folio-house', 'interested'); assert.match(m.describe('folio-house'), /Shortlisted/);
});

test('selecting the only shortlisted building does not bring the candidates back up', () => {
  const only = (e) => copy((s) => { for (const b of s.buildings) if (b.emphasis === 'interested') b.emphasis = 'candidate'; one(s, 'harbor-wisp').emphasis = e; });
  const m = new SceneModel(only('interested')); assert.equal(m.emphasisOf('folio-house'), 'muted');
  m.load(only('focus')); m.select('harbor-wisp'); assert.equal(m.emphasisOf('folio-house'), 'muted');
});

test('the notice is not fooled by a number that only contains the right one', () => {
  const at = (k, words) => new SceneModel(copy((s) => { s.surroundings.height_scale = k; s.surroundings.scale_note = words; })).note({ drawn: 5 });
  assert.match(at(0.05, 'Others are drawn at 95% of their height.'), /All others are drawn at 5% of their height/);
  assert.doesNotMatch(at(0.05, 'Others are drawn at 95% of their height.'), /95%/);
  assert.equal(at(0.7, 'Others are drawn at 70% of their height.').match(/70%/g).length, 1);
});
