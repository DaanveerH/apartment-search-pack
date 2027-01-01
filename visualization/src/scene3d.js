// Keeps the renderer in step with the scene model, on whichever host draws the frames.
import { area, inRing, simplify } from './geo.js';
import { Mesh, wire, meshSurroundings, meshGround, prismsOf, FLAT } from './mesh.js';
import { calm } from './stage.js';

const STYLE = { walk: { dash: [3, 6], width: 3 }, bike: { dash: [14, 6], width: 3.4 }, bikeshare: { dash: [14, 6], width: 3.4 }, scooter: { dash: [14, 6], width: 3.4 } };

export class Scene3D {
  constructor(city, model) { this.city = city; this.model = model; this.keys = new Map(); this.now = new Map(); this.last = 0; this.first = true; this.stats = {}; }

  decks = [];
  placeHeights = new Map();

  setContext({ surroundings, ground }) {
    const { city, model } = this, { meshes, stats } = meshSurroundings(surroundings, model.frame, [...model.sites.values()].filter((s) => s.ring));
    for (const k of [...city.tiles.keys()]) if (!meshes.has(k)) city.dropTile(k);
    for (const [k, m] of meshes) city.setTile(k, m);
    this.decks = [];
    this.placeHeights.clear();
    for (const f of surroundings?.features || []) {
      const { route_deck, place_id, height_m } = f.properties || {};
      if (!Number.isFinite(height_m) || height_m <= 0) continue;
      if (route_deck === true) this.decks.push(...prismsOf(f.geometry, model.frame, height_m));
      if (place_id) this.placeHeights.set(place_id, Math.max(this.placeHeights.get(place_id) || 0, height_m));
    }
    this.stats = stats; city.setGround(meshGround(ground, model.frame));
  }
  /** Rebuild only buildings whose shape or height changed. Returns true when outlines moved. */
  sync() {
    const { city, model } = this; let moved = false;
    for (const id of [...this.keys.keys()]) if (!model.sites.has(id)) { city.dropSite(id); this.keys.delete(id); this.now.delete(id); moved = true; }
    for (const s of model.sites.values()) {
      const key = JSON.stringify([s.b.footprint, s.b.height_m]); if (this.keys.get(s.id) === key) continue;
      moved = true; this.keys.set(s.id, key); city.dropSite(s.id);
      if (!s.ring) continue;
      const mesh = new Mesh(...s.center), h = s.prisms[0].h;
      if (!s.prisms.every((p) => mesh.fits(p.rings, p.h))) { model.problems.push(`${s.id} is too large to draw`); continue; }
      for (const p of s.prisms) mesh.prism(p.rings, p.h, p.base, 0, null);
      const outline = s.prisms.map((p) => ({ ...p, rings: [simplify(p.rings[0], 3.5)] }));
      city.setSite(s.id, mesh.pack(), wire(s.prisms), wire(outline.length ? outline : [{ rings: [s.ring], h, base: 0 }]));
    }
    return moved;
  }
  /** Give every building its new target; tick() then lets it rise or sink. */
  refresh() {
    const { city, model } = this, a = model.around();
    city.selected = model.selected; Object.assign(city.around, { opacity: a.opacity, mute: a.mute, hidden: a.hidden });
    for (const s of model.sites.values()) {
      const e = model.emphasisOf(s.id), goal = e === 'muted' ? 0 : 1, was = this.now.get(s.id);
      // A sinking building keeps its colour until it has faded into the rest.
      this.now.set(s.id, { rise: was ? was.rise : goal, goal, emphasis: goal || !was ? e : was.emphasis, s });
    }
    this.scale = a.scale; if (this.first) { city.around.scale = a.scale; this.first = false; }
    this.routes(); this.tick(performance.now()); city.map?.triggerRepaint();
  }
  tick(now) {
    const { city } = this, dt = Math.min(64, now - this.last), step = calm() ? 1 : 1 - Math.exp(-dt / 130); let busy = false; this.last = now;
    const near = (v, goal) => { const n = v + (goal - v) * step; if (Math.abs(goal - n) < 0.004) return goal; busy = true; return n; };
    city.around.scale = near(city.around.scale, this.scale ?? 1);
    for (const [id, n] of this.now) {
      n.rise = near(n.rise, n.goal);
      const c = city.sites.get(id); if (c) c.look = { emphasis: n.emphasis, rise: n.rise, hollow: !n.s.b.confirmed, floors: n.s.floors.map(([a, b, k]) => [a, b, k * (n.emphasis === 'focus' ? 1 : 0.4)]) };
    }
    return busy;
  }
  /** Height on screen right now, in metres, while a building may still be moving. */
  heightOf(id) { const n = this.now.get(id); return n ? n.s.height * this.city.scaleAt(n.rise) : 0; }

  // Only explicitly marked surfaces can carry a route. Ordinary rooftops never lift a path.
  deckHeight(x, y) {
    if (this.city.around.hidden) return 0;
    let z = 0;
    for (const { rings, h } of this.decks) {
      if (h > z && inRing(x, y, rings[0]) && !rings.slice(1).some((ring) => inRing(x, y, ring))) z = h;
    }
    return z;
  }
  routes() {
    const { city, model } = this;
    for (const id of [...city.lines.keys()]) if (id.startsWith('path:')) city.dropLine(id);
    model.routes.forEach((r) => {
      const mine = !model.selected || r.building_id === model.selected;
      if (model.selected && !mine) return;
      r.parts.forEach((p, i) => {
        const pts = p.points.map(([x, y]) => [x, y, 1.2 + this.deckHeight(x, y)]);
        const elevated = pts.some((v) => v[2] > 1.2);
        city.setLine(`path:${r.id}:${i}`, { pts, style: { ...(STYLE[p.mode] || { width: 4.2 }), casing: true, color: p.color || 'route', elevated } });
      });
    });
  }
  /** The highlighted or muted building under a point on the screen. */
  hit(px, py) {
    const { city, model } = this; let best = null, near = Infinity;
    for (const s of model.sites.values()) {
      if (!s.ring || !model.drawn(s.id).visible) continue;
      const h = Math.max(FLAT, this.heightOf(s.id)), c = city.project(...s.center, h / 2); if (!c || c[2] > near) continue;
      for (const { rings } of s.prisms) {
        const pts = rings[0].flatMap(([x, y]) => [city.project(x, y, 0), city.project(x, y, h)]).filter(Boolean).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
        if (pts.length < 3) continue;
        const half = (list) => { const o = []; for (const p of list) { while (o.length > 1 && (o.at(-1)[0] - o.at(-2)[0]) * (p[1] - o.at(-2)[1]) - (o.at(-1)[1] - o.at(-2)[1]) * (p[0] - o.at(-2)[0]) <= 0) o.pop(); o.push(p); } o.pop(); return o; };
        const hull = [...half(pts), ...half([...pts].reverse())];
        if (Math.abs(area(hull)) > 1 && inRing(px, py, hull)) { best = s.id; near = c[2]; }
      }
    }
    return best;
  }
  /** Signs for labels.js, in rank order. */
  signs() {
    const { model } = this;
    return model.order().filter((id) => model.drawn(id).visible).map((id) => {
      const s = model.sites.get(id), d = model.drawn(id), scene = this;
      return {
        id, name: model.describe(id), text: s.b.label || s.b.name, badge: s.b.badge, emphasis: d.emphasis, listed: model.said(id) === 'interested',
        hollow: !s.b.confirmed, selected: id === model.selected, quiet: d.emphasis === 'muted', pin: d.pin,
        get at() { return [...s.center, scene.heightOf(id)]; }, // follows the roof as it rises
      };
    });
  }
  marks() {
    const { model } = this, lift = { destination: 12, landmark: 12, stop: 3, neighborhood: 6 }, weigh = { destination: 9, stop: 4, landmark: 3, neighborhood: 1 };
    const around = model.around(), scale = around.hidden ? 0 : around.scale;
    const lines = model.routes.filter((r) => !model.selected || r.building_id === model.selected).flatMap((r) => r.parts.flatMap((p, i) => {
      if (!p.line) return [];
      const m = p.points[Math.floor((p.points.length - 1) / 2)], n = p.points[Math.ceil((p.points.length - 1) / 2)];
      const x = (m[0] + n[0]) / 2, y = (m[1] + n[1]) / 2;
      return [{ id: `line:${r.id}:${i}`, kind: 'line', name: p.line, at: [x, y, 2 + scale * this.deckHeight(x, y)], weight: 6 }];
    }));
    const places = model.scene.places.map((p) => {
      const z = (lift[p.kind] ?? 3) + scale * (this.placeHeights.get(p.id) || 0);
      return { id: 'place:' + p.id, kind: p.kind, name: p.name, at: [...model.frame.toLocal(p.location.lng, p.location.lat), z], weight: weigh[p.kind] ?? 1 };
    });
    return [...places, ...lines];
  }
}
