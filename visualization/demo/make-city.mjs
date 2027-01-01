// Writes the made-up city used by the demo and the tests. Same output every time. Nothing here is a real place:
// the coordinates are open ocean, and every name, price and route is invented.
import { writeFileSync } from 'node:fs';
import { createFrame } from '../src/geo.js';

const centre = { lat: 0.01, lng: -30 }, frame = createFrame(centre);
let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const TURN = 0.31, c = Math.cos(TURN), s = Math.sin(TURN);
const ll = ([x, y]) => frame.toLngLat(x * c - y * s, x * s + y * c).map((v) => Math.round(v * 1e6) / 1e6);
const box = (x, y, w, d) => [[x, y], [x + w, y], [x + w, y + d], [x, y + d], [x, y]].map(ll);
const feature = (properties, type, coordinates) => ({ type: 'Feature', properties, geometry: { type, coordinates } });
const point = (x, y) => { const [lng, lat] = ll([x, y]); return { lat, lng }; };

const AVE = 170, ST = 92, shore = (y) => -430 + 70 * Math.sin(y / 420), COLS = 9, ROWS = 21;
const ground = [], around = [];
const bank = []; for (let y = -2600; y <= 2600; y += 100) bank.push([shore(y) - 45, y]);
ground.push(feature({ kind: 'water' }, 'Polygon', [[...bank, [-1500, 2600], [-1500, -2600], bank[0]].map(ll)]));
ground.push(feature({ kind: 'park' }, 'Polygon', [box(2 * AVE + 12, 2 * ST + 8, AVE - 24, 3 * ST - 16)]));
ground.push(feature({ kind: 'pier' }, 'Polygon', [box(-640, -3 * ST - 8, 270, 16)]));
for (let i = -2; i <= COLS - 1; i++) ground.push(feature({ kind: 'road', width_m: i % 3 ? 14 : 20 }, 'LineString', [[i * AVE, -10 * ST], [i * AVE, 10 * ST]].map(ll)));
for (let j = -10; j <= 10; j++) ground.push(feature({ kind: 'road', width_m: 11 }, 'LineString', [[-2 * AVE, j * ST], [(COLS - 1) * AVE, j * ST]].map(ll)));

// The homes on the list. Lots are [column, row] of the street grid, so nothing else is built there.
const LOTS = [
  { id: 'tern-tower', name: 'Tern Tower', lot: [-2, -2], size: [44, 40], h: 96, basis: 'surveyed', label: '2 from $3,480', emphasis: 'interested', homes: [['tern-tower-22d', 22, false], ['tern-tower-9a', 9, true]] },
  { id: 'saltbox-lofts', name: 'Saltbox Lofts', lot: [0, 1], size: [70, 34], h: 31, basis: 'surveyed', label: '$2,890', emphasis: 'interested', court: true, homes: [['saltbox-lofts-6f', 6, false]], badge: '1' },
  { id: 'pavilion-court', name: 'Pavilion Court', lot: [3, 4], size: [58, 44], h: 52, basis: 'floors_estimate', label: '$3,120', emphasis: 'interested', confirmed: false, homes: [['pavilion-court-11b', 11, true]] },
  { id: 'kestrel-house', name: 'Kestrel House', lot: [1, -5], size: [40, 40], h: 74, basis: 'surveyed', label: '$3,300', emphasis: 'candidate', homes: [['kestrel-house-17c', 17, false]] },
  { id: 'mill-and-main', name: 'Mill and Main', lot: [4, -1], size: [66, 40], h: 43, basis: 'floors_estimate', label: '$2,640', emphasis: 'candidate', homes: [['mill-and-main-4', 4, false]] },
  { id: 'cooper-row', name: 'Cooper Row', lot: [2, -3], size: [90, 28], h: 17, basis: 'surveyed', label: '$2,450', emphasis: 'candidate', homes: [['cooper-row-2', 2, false]] },
  { id: 'foundry-12', name: 'Foundry 12', lot: [-1, 5], size: [60, 40], h: null, basis: 'unknown', label: '$2,975', emphasis: 'candidate', homes: [['foundry-12-3r', 3, true]] },
  { id: 'lark-annex', name: 'Lark Annex', lot: [5, 3], size: null, h: null, basis: 'unknown', label: 'Ask rent', emphasis: 'candidate', homes: [['lark-annex-1', null, false]] },
  { id: 'granite-point', name: 'Granite Point', lot: [5, -6], size: [46, 46], h: 118, basis: 'surveyed', label: '$4,900', emphasis: 'muted', homes: [['granite-point-30a', 30, false]] },
];
const taken = new Set(LOTS.map((b) => b.lot.join()));
const buildings = LOTS.map((b) => {
  const [i, j] = b.lot, [w, d] = b.size || [0, 0], x = i * AVE + (AVE - w) / 2, y = j * ST + (ST - d) / 2, ring = b.size && [box(x, y, w, d)];
  if (b.court) ring.push(box(x + 22, y + 11, w - 44, d - 22).reverse());
  return {
    building_id: b.id, name: b.name, label: b.label, location: point(x + w / 2, y + d / 2), footprint: ring ? { type: 'Polygon', coordinates: ring } : null, height_m: b.h, height_basis: b.basis,
    emphasis: b.emphasis, confirmed: b.confirmed ?? true, homes: b.homes.map(([listing_id, floor, floor_estimated]) => ({ listing_id, floor, floor_estimated })), badge: b.badge ?? null,
  };
});

for (let i = -2; i < COLS - 1; i++) for (let j = -10; j < 10; j++) {
  if (taken.has([i, j].join()) || (i === 2 && j >= 2 && j <= 4)) continue;
  const tall = Math.exp(-(((i - 3) / 2.4) ** 2) - (((j + 4) / 4.5) ** 2)); // one denser district
  for (let k = 0, x = i * AVE + 12; x < (i + 1) * AVE - 26; k++) {
    const w = Math.min(18 + rnd() * 34, (i + 1) * AVE - 12 - x);
    for (const back of [0, 1]) {
      if (rnd() < 0.07) continue;
      const d = 26 + rnd() * 7, y = back ? (j + 1) * ST - 9 - d : j * ST + 9, h = rnd() < 0.015 ? null : Math.round((8 + rnd() * 14 + tall * rnd() ** 1.6 * 105) * 10) / 10;
      const ring = box(x, y, w - 1.5, d);
      around.push(feature({ height_m: h }, 'Polygon', [ring]));
      if (h > 60) around.push(feature({ height_m: Math.round(h * 1.25), base_m: h }, 'Polygon', [box(x + w * 0.2, y + d * 0.2, w * 0.55, d * 0.6)]));
    }
    x += w;
  }
}

const part = (mode, pts, line = null, color = null) => ({ mode, line, color, path: pts.map(ll) });
const landing = [-3 * AVE + 65, -3 * ST], office = [3 * AVE, -8 * ST], clinic = [6 * AVE, 7 * ST];
const scene = {
  schema_version: '1.0', city_id: 'tideline-demo', generated_at: '2030-01-10T09:00:00-02:00', theme: 'day',
  camera: { center: point(210, -60), zoom: 15.3, pitch: 60, bearing: 32 },
  buildings, surroundings: { style: 'scaled', opacity: 0.55, height_scale: 0.3, scale_note: 'Other buildings are drawn at 30% of their height.' },
  routes: [
    { id: 'tern-tower-studio', building_id: 'tern-tower', destination_id: 'studio', parts: [part('walk', [[-2 * AVE + 85, -2 * ST], [-2 * AVE, -2 * ST], [-2 * AVE, -3 * ST], landing]), part('ferry', [landing, [-760, -4 * ST], [-760, -9 * ST], [-2 * AVE - 90, -10 * ST]], 'Ferry B', '#1F6FB2'), part('walk', [[-2 * AVE - 90, -10 * ST], [-2 * AVE, -8 * ST], office])] },
    { id: 'saltbox-lofts-clinic', building_id: 'saltbox-lofts', destination_id: 'clinic', parts: [part('walk', [[85, ST], [AVE, ST], [AVE, 0]]), part('subway', [[AVE, 0], [6 * AVE, 0], [6 * AVE, 6 * ST]], 'Line 4', '#8A3FA0'), part('walk', [[6 * AVE, 6 * ST], clinic])] },
    { id: 'pavilion-court-clinic', building_id: 'pavilion-court', destination_id: 'clinic', parts: [part('bike', [[3 * AVE + 85, 5 * ST], [6 * AVE, 5 * ST], clinic])] },
  ],
  places: [
    { id: 'studio', name: 'Studio', kind: 'destination', location: point(...office) }, { id: 'clinic', name: 'Clinic', kind: 'destination', location: point(...clinic) },
    { id: 'pier', name: 'South Pier', kind: 'stop', location: point(...landing) }, { id: 'green', name: 'Lantern Green', kind: 'landmark', location: point(2.5 * AVE, 3.5 * ST) },
    { id: 'tideline', name: 'Tideline', kind: 'neighborhood', location: point(-90, -7 * ST) },
  ],
  attributions: ['Made-up city, synthetic data'],
};
const save = (name, data) => writeFileSync(new URL(`./data/${name}`, import.meta.url), data);
const collection = (list) => `{"type":"FeatureCollection","features":[\n${list.map((f) => JSON.stringify(f)).join(',\n')}\n]}\n`;
save('map-scene.json', JSON.stringify(scene, null, 1) + '\n'); save('surroundings.geojson', collection(around)); save('ground.geojson', collection(ground));
console.log(`${buildings.length} listed buildings, ${around.length} surrounding shapes, ${ground.length} ground shapes`);
