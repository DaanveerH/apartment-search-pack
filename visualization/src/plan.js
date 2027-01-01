// The same scene as a flat, north-up plan in SVG. Used when there is no WebGL 2, or on request.
// Heights cannot be seen here, so every highlighted building carries its height as text.
import { materialOf, MATERIALS } from './palette.js';
import { prismsOf } from './mesh.js';

const NS = 'http://www.w3.org/2000/svg';
const make = (tag, attrs = {}, ...kids) => { const el = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v); el.append(...kids); return el; };
const path = (rings) => rings.map((r) => 'M' + r.map(([x, y]) => `${x.toFixed(1)} ${(-y).toFixed(1)}`).join('L') + 'Z').join('');
const DASH = { walk: '1 9', bike: '14 8', bikeshare: '14 8', scooter: '14 8' };

export class Plan {
  constructor(root, model, { surroundings, ground, onPick, onHover }) {
    Object.assign(this, { model, onPick, onHover });
    this.svg = make('svg', { class: 'cv-plan', role: 'group', 'aria-label': 'Flat map, north at the top' });
    this.under = make('g', { 'aria-hidden': 'true' }); this.lines = make('g', { 'aria-hidden': 'true' }); this.over = make('g'); this.names = make('g', { 'aria-hidden': 'true' });
    this.svg.append(this.under, this.over, this.lines, this.names); root.append(this.svg); this.setContext({ surroundings, ground });
  }
  setContext({ surroundings, ground }) {
    const { frame } = this.model; this.under.replaceChildren();
    for (const kind of ['water', 'park', 'pier', 'road']) for (const f of ground?.features || []) {
      if (f.properties?.kind !== kind) continue;
      const g = f.geometry, d = prismsOf(g, frame, 1).map((p) => path(p.rings)).join('');
      if (d) this.under.append(make('path', { d, class: 'cv-g-' + kind, 'fill-rule': 'evenodd' }));
      const lines = g?.type === 'LineString' ? [g.coordinates] : g?.type === 'MultiLineString' ? g.coordinates : [];
      for (const l of lines) this.under.append(make('polyline', { points: this.points(l.map(([a, b]) => frame.toLocal(a, b))), class: 'cv-g-line', 'stroke-width': f.properties.width_m || 8 }));
    }
    const a = this.model.around();
    if (a.hidden || !a.opacity) return;
    // One path per material. Nonzero winding keeps overlapping tiers solid and courtyards open.
    const paths = new Map(MATERIALS.map((key) => [key, []]));
    for (const f of surroundings?.features || []) {
      const batch = paths.get(materialOf(f.properties?.material));
      for (const p of prismsOf(f.geometry, frame, 1)) batch.push(path(p.rings));
    }
    const context = make('g', { opacity: a.opacity * 0.55 });
    for (const [key, shapes] of paths) if (shapes.length) {
      context.append(make('path', { fill: key === 'default' ? 'var(--cv-shade)' : `var(--cv-${key})`, d: shapes.join('') }));
    }
    this.under.append(context);
  }
  points(list) { return list.map(([x, y]) => `${x.toFixed(1)},${(-y).toFixed(1)}`).join(' '); }
  refresh() {
    const { model } = this, on = document.activeElement?.dataset?.site;
    const pts = [...model.sites.values()].flatMap((s) => s.ring || [s.center]).concat(model.scene.places.filter((p) => p.kind === 'destination').map((p) => model.frame.toLocal(p.location.lng, p.location.lat)));
    const xs = pts.length ? pts.map((p) => p[0]) : [-400, 400], ys = pts.length ? pts.map((p) => -p[1]) : [-400, 400];
    const m = 90, x0 = Math.min(...xs) - m, y0 = Math.min(...ys) - m, w = Math.max(...xs) + m - x0, h = Math.max(...ys) + m - y0, u = Math.max(w, h) / 60;
    this.svg.setAttribute('viewBox', `${x0} ${y0} ${w} ${h}`);
    this.lines.replaceChildren(...model.routes.flatMap((r) => r.parts.map((p) => make('polyline', { points: this.points(p.points), class: 'cv-route', stroke: p.color, 'stroke-width': u * 0.32, 'stroke-dasharray': DASH[p.mode], opacity: !model.selected || r.building_id === model.selected ? 1 : 0.25 }))));
    this.over.replaceChildren(...model.order().filter((id) => model.drawn(id).visible).reverse().map((id) => {
      const s = model.sites.get(id), d = model.drawn(id), sel = id === model.selected, [x, y] = s.center;
      const shape = s.ring ? make('path', { d: s.prisms.map((p) => path(p.rings)).join(''), 'fill-rule': 'evenodd' }) : make('circle', { cx: x, cy: -y, r: u * 0.7 });
      const g = make('g', { class: `cv-lot cv-${d.emphasis}${s.b.confirmed ? '' : ' cv-hollow'}`, role: 'button', tabindex: 0, 'data-site': id, 'aria-pressed': sel, 'aria-label': model.describe(id) }, shape);
      g.addEventListener('click', () => this.onPick(id)); g.addEventListener('pointerenter', () => this.onHover(id)); g.addEventListener('pointerleave', () => this.onHover(null));
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.onPick(id); } });
      return g;
    }));
    const text = (x, y, size, cls, words) => make('text', { x, y, 'font-size': size, class: cls, 'text-anchor': 'middle' }, words);
    this.names.replaceChildren(
      ...model.scene.places.map((p) => { const [x, y] = model.frame.toLocal(p.location.lng, p.location.lat); return make('g', {}, ...(p.kind === 'neighborhood' ? [] : [make('circle', { cx: x, cy: -y, r: u * 0.35, class: 'cv-spot' })]), text(x, -y - u * 0.6, u * 1.1, 'cv-place', p.name)); }),
      ...model.order().filter((id) => model.emphasisOf(id) !== 'muted').map((id) => { const s = model.sites.get(id), d = model.drawn(id), top = Math.max(...(s.ring || [s.center]).map((p) => p[1])); return text(s.center[0], -top - u * 0.5, u * 1.25, 'cv-lot-name', `${s.b.name}${d.trueHeight ? ` ${Math.round(d.trueHeight)} m` : ''}`); }));
    if (on) this.over.querySelector(`[data-site="${CSS.escape(on)}"]`)?.focus();
  }
  hover(id) { for (const g of this.over.children) g.classList.toggle('cv-hot', g.dataset.site === id); }
  destroy() { this.svg.remove(); }
}
