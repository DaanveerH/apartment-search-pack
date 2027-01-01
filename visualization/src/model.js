// What the map shows and what it must admit to, worked out without a browser.
// Rule: a highlighted building is drawn at its true height, never above it. Only the others
// shrink, and whenever they do note() says so with the number in use.
import { createFrame, area, centroid } from './geo.js';
import { prismsOf, FLAT } from './mesh.js';

export const FLOOR = 3.1; // metres per storey, used only to place a home inside a known height
export const EMPHASES = ['focus', 'interested', 'candidate', 'muted'];
const WORDS = { interested: 'Shortlisted', candidate: 'Candidate', muted: 'Set aside' };
const MODES = { walk: 'Walk', bike: 'Bike', bikeshare: 'Shared bike', scooter: 'Scooter', subway: 'Subway', rail: 'Train', tram: 'Tram', bus: 'Bus', ferry: 'Ferry', car: 'Car', rideshare: 'Ride share' };
const metres = (n) => `${n < 10 ? Math.round(n * 10) / 10 : Math.round(n)} m`;
const percent = (n) => `${n * 100 < 10 ? Math.round(n * 1000) / 10 : Math.round(n * 100)}%`;
const escaped = (t) => t.replace('.', '\\.'), has = (text, n) => new RegExp(`(^|[^\\d.,])${escaped(n)}`).test(text);
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;

export class SceneModel {
  constructor(scene) {
    this.trueHeights = false; this.spotlight = true; this.flat = false; // flat: shown as a plan, where no height is drawn
    this.selected = null; this.override = new Map();
    this.load(scene);
  }

  load(scene) {
    if (scene?.schema_version !== '1.0') throw new Error('Expected a map scene with schema_version 1.0');
    for (const k of ['buildings', 'routes', 'places', 'attributions']) if (!Array.isArray(scene[k])) throw new Error(`The map scene has no ${k} list`);
    if (!scene.camera?.center || !scene.surroundings) throw new Error('The map scene needs a camera and surroundings');
    const s = scene.surroundings;
    if (!(s.height_scale > 0 && s.height_scale <= 1)) throw new Error('surroundings.height_scale must be above 0 and at most 1');
    if (!(s.opacity >= 0 && s.opacity <= 1)) throw new Error('surroundings.opacity must be between 0 and 1');
    // Work the new scene out in full first, so a bad one leaves the current view untouched.
    const frame = this.near(scene.camera.center) ? this.frame : createFrame(scene.camera.center), sites = new Map(), problems = [];
    for (const b of scene.buildings) {
      if (sites.has(b.building_id)) { problems.push(`${b.building_id} appears twice; the first one is used`); continue; }
      if (!EMPHASES.includes(b.emphasis)) throw new Error(`${b.building_id} has an unknown emphasis`);
      const known = Number.isFinite(b.height_m) && b.height_m > 0;
      let prisms = b.footprint ? prismsOf(b.footprint, frame, known ? b.height_m : FLAT) : [];
      if (b.footprint && !prisms.length) problems.push(`${b.building_id} has an outline that cannot be drawn, so it is a pin`);
      const ring = prisms.map((p) => p.rings[0]).sort((x, y) => Math.abs(area(y)) - Math.abs(area(x)))[0] || null;
      const center = ring ? centroid(ring) : frame.toLocal(b.location.lng, b.location.lat);
      if (!center.every(Number.isFinite)) { problems.push(`${b.building_id} has no usable location`); continue; }
      // 'focus' says a building is selected, not whether it is shortlisted: keep the last answer, or leave it open.
      const rest = b.emphasis === 'focus' ? this.sites?.get(b.building_id)?.rest ?? null : b.emphasis;
      sites.set(b.building_id, { id: b.building_id, b, rest, prisms, ring, center, known, height: known && ring ? b.height_m : 0, floors: known && ring ? floorsOf(b) : [] });
    }
    const routes = scene.routes.map((r) => ({ ...r, parts: r.parts.map((p) => ({ ...p, points: p.path.map(([lng, lat]) => frame.toLocal(lng, lat)) })) }));
    const before = this.scene;
    Object.assign(this, { scene, frame, sites, routes, problems });
    for (const id of this.override.keys()) if (!sites.has(id)) this.override.delete(id);
    if (!before) this.selected = scene.buildings.find((b) => b.emphasis === 'focus' && sites.has(b.building_id))?.building_id ?? null;
    else if (this.selected && !sites.has(this.selected)) this.selected = null;
  }

  // Moving the camera a little must not rebuild the city around a new origin.
  near({ lat, lng }) { return !!this.frame && Number.isFinite(lat) && Number.isFinite(lng) && Math.hypot(...this.frame.toLocal(lng, lat)) < 20000; }

  select(id) {
    const next = id != null && this.sites.has(id) ? id : null, changed = next !== this.selected;
    this.selected = next; return changed;
  }
  /** Change one building without a new scene, for instance right after a shortlist click. null goes back to the scene. */
  setEmphasis(id, emphasis) {
    if (!this.sites.has(id)) return false;
    if (emphasis === null) return this.override.delete(id);
    if (!EMPHASES.includes(emphasis)) throw new Error('Unknown emphasis ' + emphasis);
    this.override.set(id, emphasis); return true;
  }
  /** How the building is drawn. In spotlight, a shortlist pushes mere candidates back with the rest. */
  emphasisOf(id) {
    if (id === this.selected) return 'focus';
    const e = this.restingEmphasis(id);
    return e === 'candidate' && this.spotlight && this.shortlisted() ? 'muted' : e;
  }
  shortlisted() { return [...this.sites.keys()].some((id) => this.restingEmphasis(id) === 'interested'); }
  /** What the building is drawn as when it is not selected. */
  restingEmphasis(id) { const s = this.sites.get(id); return this.said(id) ?? (s ? s.rest ?? 'candidate' : 'muted'); }
  /** What the scene or the host states about a building's place on the shortlist, or null while it only says 'focus'. */
  said(id) { const e = this.override.get(id) ?? this.sites.get(id)?.b.emphasis; return !e || e === 'focus' ? null : e; }

  /** How muted and surrounding buildings are drawn right now. */
  around() {
    const s = this.scene.surroundings;
    return { scale: this.trueHeights ? 1 : s.height_scale, opacity: s.opacity, mute: s.style === 'full' ? 0 : 0.45, hidden: s.style === 'hidden' || s.opacity === 0 };
  }
  drawn(id) {
    const s = this.sites.get(id), emphasis = this.emphasisOf(id), a = this.around(), muted = emphasis === 'muted', scale = muted ? a.scale : 1;
    return { emphasis, scale, trueHeight: s.known ? s.b.height_m : null, drawnHeight: s.height * scale, visible: !(muted && a.hidden), pin: !s.ring, flat: !!s.ring && !s.known };
  }

  /** The on-map notice about anything not drawn as it is. Null when every height is true. */
  note(stats = {}) {
    const a = this.around(), out = [], own = this.scene.surroundings.scale_note, muted = [...this.sites.keys()].some((id) => this.emphasisOf(id) === 'muted');
    if (a.hidden) { if (muted || stats.drawn) out.push('Other buildings are hidden.'); }
    else if (a.scale < 1 && (muted || stats.drawn)) {
      out.push('Highlighted buildings are at true height.');
      // The scene's own words are shown, but the number always comes from what is really drawn.
      const right = own && has(own, percent(a.scale));
      if (!right) out.push(`All others are drawn at ${percent(a.scale)} of their height.`);
      if (own && (right || !own.includes('%'))) out.push(own);
    }
    const flat = [...this.sites.keys()].filter((id) => this.drawn(id).flat).length + (a.hidden ? 0 : stats.unknownHeight || 0);
    if (flat) out.push(`${plural(flat, 'building has', 'buildings have')} no recorded height and ${flat === 1 ? 'is' : 'are'} drawn flat.`);
    if (stats.skipped) out.push(`${plural(stats.skipped, 'building')} could not be drawn.`);
    return out.length ? out.join(' ') : null;
  }

  heightText(id) {
    const { b } = this.sites.get(id), d = this.drawn(id);
    if (d.trueHeight == null) return d.pin ? 'Height and shape unknown, shown as a pin' : this.flat ? 'Height unknown' : 'Height unknown, drawn flat';
    const base = `${metres(d.trueHeight)} tall${b.height_basis === 'floors_estimate' ? ', estimated from its floors' : b.height_basis === 'unknown' ? ', source of height unknown' : ''}`;
    if (d.pin) return `${base}. Shape unknown, shown as a pin`;
    if (!d.visible) return `${base}. Hidden on the map`;
    return d.scale < 1 && !this.flat ? `${base}, drawn at ${percent(d.scale)}` : base;
  }
  /** One spoken line per building; the same words serve the map signs, the plan and the list. */
  describe(id) {
    const { b } = this.sites.get(id);
    return [b.name, b.label, this.status(id), b.badge && `marked ${b.badge}`, b.confirmed ? null : 'not confirmed', this.heightText(id)].filter(Boolean).join(', ');
  }
  status(id) {
    const word = WORDS[this.said(id)];
    return id === this.selected ? (word ? 'Selected, ' + word.toLowerCase() : 'Selected') : word ?? 'Shortlist status unknown';
  }
  homesText(id) {
    const s = this.sites.get(id);
    return s.b.homes.map((h) => {
      if (h.floor == null) return 'Floor unknown';
      const where = `${h.floor_estimated ? 'About floor' : 'Floor'} ${h.floor}`;
      return s.known && s.ring && !slab(h.floor, s.b.height_m) ? `${where}, does not fit this building's height, so not marked` : where;
    });
  }
  routesOf(id) { return this.routes.filter((r) => r.building_id === id); }
  routeText(r) {
    const to = this.scene.places.find((p) => p.id === r.destination_id)?.name || r.destination_id;
    return `${r.parts.map((p) => (!p.line ? MODES[p.mode] : p.line.toLowerCase().includes(MODES[p.mode].toLowerCase()) ? p.line : `${MODES[p.mode]} ${p.line}`)).join(', then ')} to ${to}`;
  }
  /** Highlighted buildings first, with the one a scene puts in focus among them, then by the scene's own order. */
  order() {
    const rank = (id) => EMPHASES.indexOf(this.said(id) ?? 'interested');
    return [...this.sites.keys()].sort((a, b) => rank(a) - rank(b));
  }
}

/** Where a floor sits, in true metres, or null when it cannot be inside the building. */
export function slab(floor, height) {
  if (!Number.isInteger(floor) || floor < 0) return null;
  const to = Math.max(1, floor) * FLOOR, from = to - FLOOR;
  return from + 1 > height ? null : [from, Math.min(to, height)];
}
function floorsOf(b) {
  const out = new Map();
  for (const h of b.homes) { const q = slab(h.floor, b.height_m); if (q) out.set(q[0], [...q, Math.max(out.get(q[0])?.[2] || 0, h.floor_estimated ? 0.4 : 0.95)]); }
  return [...out.values()].slice(0, 12);
}

/**
 * A copy of a scene whose emphasis follows a shortlist document, matched through each building's homes.
 * The rule is aptsearch/rules.py `emphasis`, for hosts that react to a click before the server answers.
 */
export function applyShortlist(scene, shortlist, { focus = null } = {}) {
  const entries = new Map(shortlist.entries.map((e) => [e.listing_id, e])), wanted = new Set(['interested', 'favorite', 'visiting']);
  return {
    ...scene,
    buildings: scene.buildings.map((b) => {
      const list = b.homes.map((h) => entries.get(h.listing_id)).filter(Boolean), open = list.some((e) => e.interest !== 'passed' && e.verdict !== 'miss');
      return { ...b, emphasis: b.building_id === focus ? 'focus' : list.some((e) => wanted.has(e.interest)) ? 'interested' : open ? 'candidate' : 'muted' };
    }),
  };
}
