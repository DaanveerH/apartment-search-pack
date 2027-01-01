// An illustrative waterfront drawn in metres, with a deterministic, fictional housing sample.
// All dimensions and journeys are schematic. No address, parcel, listing or trip data is read.
import { writeFileSync } from 'node:fs';
import { createFrame } from '../src/geo.js';

const center = { lat: 40.7145, lng: -73.9645 }, frame = createFrame(center);
const [east, north] = frame.toLocal(-73.9675, 40.7147);
const angle = 23 * Math.PI / 180, c = Math.cos(angle), s = Math.sin(angle);
const round = (x) => Math.round(x * 1e6) / 1e6;
// Local axes run along the numbered streets and avenues, with the refinery at the origin.
const grid = ([x, y]) => [east + c * x + s * y, north - s * x + c * y];
const ll = (p) => frame.toLngLat(...grid(p)).map(round);
const point = (p) => { const [lng, lat] = ll(p); return { lng, lat }; };
const local = (x, y) => [(x - east) * c - (y - north) * s, (x - east) * s + (y - north) * c];
const feature = (properties, type, coordinates) => ({ type: 'Feature', properties, geometry: { type, coordinates } });
const closed = (pts) => [...pts, pts[0]].map(ll);
const rect = (x, y, w, d) => [[x, y], [x + w, y], [x + w, y + d], [x, y + d]];
const box = (...args) => closed(rect(...args));
const circle = (x, y, r) => Array.from({ length: 20 }, (_, i) => [x + r * Math.cos(i * Math.PI / 10), y + r * Math.sin(i * Math.PI / 10)]);
let seed = 7;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const ground = [], around = [];
const area = (kind, name, pts) => ground.push(feature({ kind, name }, 'Polygon', [closed(pts)]));
const road = (name, width_m, ...pts) => ground.push(feature({ kind: 'road', name, width_m }, 'LineString', pts.map(ll)));
function solid(pts, height_m, material, base_m = 0, name, court) {
  const rings = [closed(pts)];
  if (court) rings.push(closed(court).reverse());
  const properties = { height_m: round(height_m), base_m: base_m ? round(base_m) : undefined, material, name };
  around.push(feature(properties, 'Polygon', rings));
  return properties;
}
const block = (x, y, w, d, ...args) => solid(rect(x, y, w, d), ...args);

// Shore stations run south to north. The opposite bank uses east/north offsets from the camera.
const brooklyn = [[-85,-3300],[-92,-1200],[7,-780],[42,-505],[20,-405],[-62,-305],[-99,-234],
  [-99,155],[-84,244],[-64,295],[-68,400],[-34,520],[5,685],[26,838],[43,500],
  [18,1040],[-26,1100],[-50,1330],[-170,1840],[-520,3300]];
const manhattan = [[-2190,-3200],[-1660,-1000],[-1440,-640],[-1310,-462],[-1140,-246],
  [-1040,-70],[-978,135],[-940,350],[-958,570],[-1020,810],[-1140,1170],[-1220,1760],[-1450,3300]];
area('water', 'East River', [...brooklyn, ...manhattan.map((p) => local(...p)).reverse()]);
area('park', 'Domino Park', [...brooklyn.slice(4,9), [-48,244],[-52,150],[-52,-213],[40,-405]]);
area('park', 'Grand Ferry Park', [[-80,250],[-12,250],[-12,318],[-64,292]]);
area('park', 'Marsha P. Johnson State Park', [...brooklyn.slice(14,18),[66,1330],[66,975]]);
area('park', 'McCarren Park', rect(501, 972, 426, 443));
area('pier', 'South 2nd Street Pier', rect(-187, 38, 94, 15));
area('pier', 'South 3rd Street Pier', rect(-214, -57, 121, 21));
area('pier', 'North Williamsburg Ferry Pier', [[-122,669],[-108,669],[-108,683],[15,683],[15,697],[-108,697],[-108,709],[-122,709]]);
area('pier', 'Greenpoint Ferry Pier', rect(-150,1603,49,14));
road('River Street', 6, [33,-398],[-57,-230],[-57,230]);
road('Waterfront esplanade', 4, [24,-395],[-91,-225],[-91,153],[-79,237]);
const avenues = ['Kent Avenue','Wythe Avenue','Berry Street','Bedford Avenue','Driggs Avenue','Roebling Street','Havemeyer Street','Union Avenue','Lorimer Street','Leonard Street'];
const streets = new Map([[-7,'Broadway'],[-6,'S 6th Street'],[-5,'S 5th Street'],[-4,'S 4th Street'],[-3,'S 3rd Street'],
  [-2,'S 2nd Street'],[-1,'S 1st Street'],[0,'Grand Street'],[1,'N 1st Street'],[2,'Metropolitan Avenue'],
  [3,'N 3rd Street'],[4,'N 4th Street'],[5,'N 5th Street'],[6,'N 6th Street'],[7,'N 7th Street'],[8,'N 8th Street'],[9,'N 9th Street']]);
const avenue = (i) => 78 + i * 140, street = (j) => 230 + j * 92;
avenues.forEach((name, i) => road(name, i === 0 || i === 3 ? 19 : 13, [avenue(i),street(-16)], [avenue(i),street(i === 4 || i === 5 ? 8 : 16)]));
for (let j = -16; j <= 16; j++) {
  const y = street(j), x = j === 5 ? 16 : j === -2 || j === -3 ? 40 : j === 0 ? -50 : avenue(0);
  const name = streets.get(j) || 'Cross street', width = [-7,0,2].includes(j) ? 18 : 11;
  if (j > 8 && j < 13) {
    road(name, width, [x,y], [avenue(3),y]);
    road(name, width, [avenue(6),y], [avenue(9),y]);
  } else road(name, width, [x,y], [avenue(9),y]);
}

// The old brick envelope frames an inset glass building. The long ridge parallels the river.
const refinery = 'Domino Sugar Refinery';
solid(rect(-34,-43,68,86), 41, 'brick', 0, refinery, rect(-28,-38,56,76));
for (const side of [-1,1]) {
  const y = side === 1 ? 43 : -61;
  block(-29,y,58,18,34,'brick');
  block(-29,y,58,18,35,'landmark',34);
  const facade = side === 1 ? 61 : -62.5;
  for (let x = -27; x <= 27; x += 9) block(x-0.9,facade,1.8,1.5,34,'brick');
  for (let x = -22.5; x < 27; x += 9) {
    // Recessed loading bays with limestone lintels.
    block(x-2.6,facade+0.4,5.2,0.7,5.4,'steel');
    block(x-3,facade,6,1.5,6.2,'landmark',5.4);
  }
  for (const x of [-37,27]) {
    block(x,side === 1 ? 32 : -46,10,14,44,'brick');
    block(x-0.6,side === 1 ? 31.4 : -46.6,11.2,15.2,45,'landmark',44);
  }
  for (let v = -28; v <= 28; v += 7) block(side === 1 ? 34 : -35.5,v-1,1.5,2,40.5,'brick');
  block(side === 1 ? 33 : -36,-32,3,64,42,'landmark',40.5);
}
// Nine slices of an ellipse, with a vertical spring line just inside the parapet.
for (let i = 0; i < 9; i++) {
  const width = 52 * Math.cos(i * Math.PI / 18);
  const z = (n) => n === 0 ? 38 : 45 + 23 * Math.sin(n * Math.PI / 18);
  block(-width/2,-36,width,72,z(i+1),'glass',z(i),refinery + ' · glass vault').place_id = 'refinery';
}
solid(circle(-20,53,4), 56, 'brick', 35, refinery + ' · smokestack', circle(-20,53,3.6));
solid(circle(-20,53,4.6), 56, 'brick', 54, refinery + ' · chimney rim', circle(-20,53,4));
block(18,-59,9,11,48,'brick',35);
block(17,-60,11,13,49,'landmark',48);

// Artifact Walk, paired unloading cranes and salvaged tanks.
for (let y = -214; y <= 138; y += 16) {
  for (const x of [-74,-67]) block(x,y,1.4,1.6,8,'steel');
  block(-74,y,8.4,1.6,8,'steel',6.5);
}
block(-74,-214,8.4,354,6.5,'steel',5.6,'Artifact Walk');
for (const y of [-152,-96]) {
  for (const x of [-92,-78]) for (const dy of [-7,6]) block(x,y+dy,2,2,19,'steel');
  for (const dy of [-7,6]) block(-110,y+dy,41,2,21,'steel',18);
  block(-86,y-7,10,15,25,'steel',21,'Raw sugar crane');
  block(-110,y-7,3,15,21,'steel',19);
  block(-108,y-1,1.5,2,19,'steel',10);
}
for (let j = 0; j < 5; j++) solid(circle(-82,75+10*j,3.5), 9, 'landmark');

// Williamsburg Bridge. Chainage is measured eastwards from mid-channel along the deck.
// The central 488 m span runs between paired portals, with two parabolic cable profiles.
const mid = local(-711,-282);
const bridge = (t, cross = 0) => [mid[0]+t,mid[1]+cross];
const steel = (t,y,w,d,h,b,name) => block(...bridge(t,y),w,d,h,'steel',b,name);
steel(-445,-18,890,36,43,38,'Williamsburg Bridge').route_deck = true;
for (const side of [-1,1]) {
  const t = side*244;
  block(...bridge(t-12,-25),24,50,7,'landmark');
  for (const y of [-19,19]) {
    steel(t-6,y-3.5,12,7,100,7,'Williamsburg Bridge · tower');
    steel(t-7,y-4.5,14,9,102,98);
  }
  for (const h of [37,61,79,97]) steel(t-5,-19,10,38,h,h-3);
  // Stepped X-bracing keeps the portals open above the roadway.
  for (const z of [9,63,81]) for (let i = 0; i < 12; i++) {
    for (const dir of [-1,1]) steel(t-2,dir*(i-5.5)*3-2,4,4,z+i*1.4+2.6,z+i*1.4);
  }
  for (let i = 0; i < 32; i++) {
    const x = 445+i*18, z = 43-i*1.25;
    steel(side === 1 ? x : -x-18,-18,18,36,z,z-5).route_deck = true;
    if (i%3 === 0 && z>6) for (const y of [-14,10]) steel(side*(x+9)-2,y,4,4,z-5,0);
  }
}
for (const y of [-17,17]) {
  steel(-445,y-1,890,2,46,43);
  for (const side of [-1,1]) {
    const cable = (t) => t < 244 ? 50 + 49*(t/244)**2 : 99 - 53*((t-244)/201)**0.75;
    for (const [from,to,count] of [[0,244,40],[244,445,34]]) {
      const step = (to-from)/count;
      for (let i = 0; i < count; i++) {
        const a = from+i*step, b = a+step, z = cable(a), next = cable(b);
        steel(side === 1 ? a : -b,y-0.8,step,1.6,Math.max(z,next)+1.4,Math.min(z,next));
        if (i%3 === 0 && z>47) steel(side*a-0.6,y-0.6,1.2,1.2,z,45);
      }
    }
  }
}

// Each fictional listing reserves one block, keeping the model clear of other geometry.
const LOTS = [
  { id: 'harbor-wisp', name: 'Harbor Wisp', lot: [0, 1], size: [44, 40], h: 96, basis: 'surveyed', label: '2 from $4,250', emphasis: 'interested', homes: [['harbor-wisp-22d', 22, false], ['harbor-wisp-9a', 9, true]] },
  { id: 'kiln-paper-lofts', name: 'Kiln Paper Lofts', lot: [1, -5], size: [70, 34], h: 31, basis: 'surveyed', label: '$3,650', emphasis: 'interested', court: true, homes: [['kiln-paper-lofts-6f', 6, false]], badge: '1' },
  { id: 'cobalt-weave', name: 'Cobalt Weave', lot: [2, -1], size: [58, 44], h: 52, basis: 'floors_estimate', label: '$3,950', emphasis: 'interested', confirmed: false, homes: [['cobalt-weave-11b', 11, true]] },
  { id: 'folio-house', name: 'Folio House', lot: [1, -2], size: [40, 40], h: 74, basis: 'surveyed', label: '$4,100', emphasis: 'candidate', homes: [['folio-house-17c', 17, false]] },
  { id: 'dovetail-yard', name: 'Dovetail Yard', lot: [3, 1], size: [66, 40], h: 43, basis: 'floors_estimate', label: '$3,350', emphasis: 'candidate', homes: [['dovetail-yard-4', 4, false]] },
  { id: 'sketchbook-row', name: 'Sketchbook Row', lot: [2, -4], size: [90, 28], h: 17, basis: 'surveyed', label: '$3,150', emphasis: 'candidate', homes: [['sketchbook-row-2', 2, false]] },
  { id: 'inkbell-works', name: 'Inkbell Works', lot: [1, 3], size: [60, 40], h: null, basis: 'unknown', label: '$3,500', emphasis: 'candidate', homes: [['inkbell-works-3r', 3, true]] },
  { id: 'pipit-annex', name: 'Pipit Annex', lot: [3, -2], size: null, h: null, basis: 'unknown', label: 'Ask rent', emphasis: 'candidate', homes: [['pipit-annex-1', null, false]] },
  { id: 'glint-spire', name: 'Glint Spire', lot: [0, 4], size: [46, 46], h: 118, basis: 'surveyed', label: '$6,800', emphasis: 'muted', homes: [['glint-spire-30a', 30, false]] },
];
const taken = new Set(LOTS.map((b) => b.lot.join()));
const buildings = LOTS.map((b) => {
  const [i, j] = b.lot, [w, d] = b.size || [0, 0], x = avenue(i) + (140 - w) / 2, y = street(j) + (92 - d) / 2, ring = b.size && [box(x, y, w, d)];
  if (b.court) ring.push(box(x + 22, y + 11, w - 44, d - 22).reverse());
  return {
    building_id: b.id, name: b.name, label: b.label, location: point([x + w / 2, y + d / 2]), footprint: ring ? { type: 'Polygon', coordinates: ring } : null, height_m: b.h, height_basis: b.basis,
    emphasis: b.emphasis, confirmed: b.confirmed ?? true, homes: b.homes.map(([listing_id, floor, floor_estimated]) => ({ listing_id, floor, floor_estimated })), badge: b.badge ?? null,
  };
});

// Setbacks, small rooftop penthouses, brick warehouses and pairs of narrow rowhouse terraces.
function tower(x,y,w,d,h,mat) {
  block(x,y,w,d,14,'landmark');
  block(x+5,y+4,w-10,d-8,h-9,mat,14);
  block(x+9,y+7,w-18,d-14,h,mat,h-9);
  block(x+w*0.4,y+d*0.35,11,12,h+3,'steel',h);
}
tower(-28,-212,52,42,84,'glass');
tower(-23,123,59,53,79,'default');
tower(-38,346,67,45,115,'glass');
tower(7,537,49,48,92,'glass');
for (let i = 0; i < avenues.length-1; i++) for (let j = -16; j < 16; j++) {
  if (taken.has([i,j].join()) || (j >= 8 && j < 13 && i >= 3 && i < 6) || (j === -8 && i < 5)) continue;
  const x = avenue(i)+13, y = street(j)+11;
  if (i === 0 && [0,3,6,8,10,-6,-10].includes(j)) {
    tower(x,y,54,54,65+Math.floor(rnd()*62),j%3 ? 'glass' : 'default');
    block(x+61,y,51,65,19,'brick');
  } else if (i === 0 || rnd() < 0.22) {
    const h = 15 + Math.floor(rnd()*6)*3;
    block(x,y,66,66,h,rnd()<0.5 ? 'brick' : undefined,0,undefined,rect(x+15,y+17,36,32));
    block(x+73,y,41,42,h+5);
    block(x+73,y+48,41,20,13,'brick');
    block(x+3,y+4,10,9,h+4,undefined,h);
  } else {
    const count = i < 5 && j > -10 && j < 10 ? 10 : 5;
    for (const side of [0,1]) {
      const brick = rnd() < 0.24;
      for (let k = 0; k < count; k++) {
        const depth = 20+Math.floor(11*rnd()), h = 3.2*(3+Math.floor(rnd()*3))+0.7;
        block(x+114*k/count,side ? y+70-depth : y,114/count-0.6,depth,h,brick ? 'brick' : undefined);
      }
    }
  }
}

// Lower East Side: the riverside greenway, staggered slab towers and a denser inland skyline.
function coast(y) {
  const i = manhattan.findIndex((p) => p[1] >= y);
  const [x0,y0] = manhattan[i-1], [x1,y1] = manhattan[i];
  return x0+(x1-x0)*(y-y0)/(y1-y0);
}
const bank = manhattan.slice(1,-1);
area('park','East River Park',[...bank.map(([x,y])=>local(x,y)),...bank.map(([x,y])=>local(x-88,y)).reverse()]);
road('FDR Drive',22,...bank.map(([x,y])=>local(x-94,y)));
for (let j = -15; j < 14; j++) {
  const y = 122*j, right = Math.min(coast(y),coast(y+122))-116;
  road('Cross street',13,local(right,y),local(-3650,y));
  for (let x = right-105; x > -3650; x -= 142) {
    // Leave a clear corridor for the elevated approach.
    if (Math.abs(local(x+48,y+55)[1]-mid[1]) < 102) continue;
    const high = rnd() < 0.24, h = Math.floor(21+rnd()*(high ? 142 : 50));
    const slab = (dx,dy,w,d,...args) => solid(rect(x+dx,y+dy,w,d).map((p)=>local(...p)),...args);
    slab(4,12,34,88,h,high ? 'glass' : undefined);
    slab(46,24,53,36,Math.floor(20+60*rnd()),rnd()<0.28 ? 'brick' : undefined);
    if (high) slab(9,18,24,61,h+15,undefined,h);
  }
}

const part = (mode, pts, line = null, color = null) => ({ mode, line, color, path: pts.map(ll) });
const landing = [-115,690], clinic = [78,1610], studio = local(-1580,216);
const scene = {
  schema_version: '1.0', city_id: 'williamsburg-demo', generated_at: '2030-01-10T09:00:00-05:00', theme: 'day',
  camera: { center, zoom: 15.9, pitch: 65, bearing: 250 },
  buildings, surroundings: { style: 'scaled', opacity: 0.96, height_scale: 0.7, scale_note: 'Other buildings are drawn at 70% of their height.' },
  routes: [
    { id: 'harbor-wisp-clinic', building_id: 'harbor-wisp', destination_id: 'clinic', parts: [
      part('walk', [[148,368],[148,414],[78,414],[78,690],landing]),
      part('ferry', [landing,[-206,772],[-258,1100],[-302,1460],[-146,1610]],'NYC Ferry','#0879BC'),
      part('walk', [[-146,1610],clinic]),
    ] },
    { id: 'kiln-paper-studio', building_id: 'kiln-paper-lofts', destination_id: 'studio', parts: [
      part('walk', [[288,-184],[288,-230],[498,-230],[498,-414],bridge(925)]),
      part('subway', [bridge(925),bridge(442),bridge(-442),bridge(-974)],'J/M/Z','#AD5125'),
      part('walk', [bridge(-974),studio]),
    ] },
    { id: 'cobalt-weave-studio', building_id: 'cobalt-weave', destination_id: 'studio', parts: [
      part('bike', [[428,184],[428,138],[498,138],[498,-414],bridge(810,12),bridge(442,12),bridge(-442,12),bridge(-900,12),studio],null,'#783EB0'),
    ] },
  ],
  places: [
    ['studio','Lower East Side Studio','destination',studio], ['clinic','Greenpoint Clinic','destination',clinic],
    ['landing','North Williamsburg','stop',landing], ['refinery','Domino Sugar Refinery','landmark',[0,0]],
    ['park','Domino Park','landmark',[-81,145]], ['bridge','Williamsburg Bridge','landmark',bridge(98,-80)],
    ['river','East River','neighborhood',[-420,38]], ['brooklyn','Williamsburg','neighborhood',[550,312]],
    ['manhattan','Lower East Side','neighborhood',local(-1370,-315)],
  ].map(([id,name,kind,p]) => ({ id, name, kind, location: point(p) })),
  attributions: ['Illustrative geography · Fictional listings and journeys'],
};
const save = (name, data) => writeFileSync(new URL(`./data/${name}`, import.meta.url), data);
const collection = (list) => `{"type":"FeatureCollection","features":[\n${list.map((f) => JSON.stringify(f)).join(',\n')}\n]}\n`;
save('map-scene.json', JSON.stringify(scene, null, 1) + '\n'); save('surroundings.geojson', collection(around)); save('ground.geojson', collection(ground));
console.log(`${buildings.length} listed buildings, ${around.length} surrounding shapes, ${ground.length} ground shapes`);
