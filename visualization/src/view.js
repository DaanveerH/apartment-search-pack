// mount() puts a map scene into an element: in 3D where the browser can, as a flat plan where it cannot.
import { SceneModel } from './model.js';
import { City } from './city.js';
import { Scene3D } from './scene3d.js';
import { Stage } from './stage.js';
import { Labels } from './labels.js';
import { Plan } from './plan.js';
import { frameOn } from './camera.js';
import { THEMES, dress } from './palette.js';
import { readCity } from './tiles.js';

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const SHEET = new URL('./city-view.css', import.meta.url).href;

/**
 * mount(element, scene, options) -> view
 *
 * scene         a map-scene document (contracts/map-scene.schema.json)
 * surroundings  GeoJSON polygons of the other buildings, properties {height_m, base_m, building_id, material, place_id, route_deck}
 * ground        GeoJSON shapes with properties.kind: water, park, pier (polygons) or road (lines, width_m)
 * tiles         {zoom, load(z, x, y)}: a promise of the bytes of a vector tile, or null. The host does the fetching
 * mode          'auto' or 'plan'
 * spotlight     true: once something is shortlisted, candidates shrink and fade with the rest
 * onSelect(id|null), onHover(id|null)   called for what the user does, never for calls made here
 */
export function mount(container, scene, { surroundings = null, ground = null, tiles = null, mode = 'auto', spotlight = true, onSelect = null, onHover = null } = {}) {
  const model = new SceneModel(scene), given = { surroundings, ground }, context = { ...given };
  model.spotlight = spotlight;
  let sheet = [...document.querySelectorAll('link[rel="stylesheet"]')].find((l) => l.href === SHEET);
  if (!sheet) document.head.append((sheet = Object.assign(el('link'), { rel: 'stylesheet', href: SHEET })));
  const root = el('div', 'cv'), stageBox = el('div', 'cv-stage'), bar = el('div', 'cv-bar'), info = el('div', 'cv-info'), note = el('p', 'cv-note'), credit = el('p', 'cv-credit');
  const key = el('ul', 'cv-key');
  for (const [k, t] of [['focus', 'Selected'], ['interested', 'Shortlisted'], ['candidate', 'Candidate'], ['muted', 'Others']]) key.append(el('li', 'cv-' + k, t));
  note.setAttribute('role', 'note'); info.append(note, key); root.append(stageBox, bar, info, credit); container.append(root);

  const events = new Map(), emit = (e, d) => { for (const cb of events.get(e) || []) { try { cb(d); } catch (err) { console.error(err); } } };
  const on = (e, cb) => { if (!events.has(e)) events.set(e, new Set()); const all = events.get(e).add(cb); if (settled.has(e)) queueMicrotask(() => { if (!dead && all.has(cb)) cb(settled.get(e)); }); return () => all.delete(cb); };
  const settled = new Map(); // 'ready' and 'error' also reach listeners that arrive late
  if (onSelect) on('select', onSelect); if (onHover) on('hover', onHover);

  let theme = scene.theme, city = null, solid = null, stage = null, labels = null, plan = null, reason = null, flat = false, dead = false, hovered = null, wait = 0;

  // Until the style sheet is in and the element has a size, any framing is a guess: remember it and do it again then.
  let framing = null, sized = false;
  const hasSize = () => stage.canvas.clientWidth > 0 && stage.canvas.clientHeight > 0 && getComputedStyle(stage.canvas).position === 'absolute';
  const frame = (cam, ms) => { framing = cam; stage.fly(cam(), ms); };
  const settle = () => { if (dead || !stage || sized || !hasSize()) return; sized = true; stage.size = null; if (framing) stage.fly(framing(), 0); stage.triggerRepaint(); };
  sheet.addEventListener('load', settle);

  const button = (text, name, fn) => { const b = el('button', 'cv-btn', text); b.type = 'button'; if (name) { b.setAttribute('aria-label', name); b.title = name; } b.addEventListener('click', fn); bar.append(b); return b; };
  const heights = button('True heights', null, () => view.setTrueHeights(!model.trueHeights));
  const spot = button('Spotlight shortlist', null, () => view.setSpotlight(!model.spotlight));
  const above = button('From above', null, () => view.topDown(!flat));
  const only3d = [above, button('+', 'Zoom in', () => zoom(1.4)), button('−', 'Zoom out', () => zoom(1 / 1.4)), button('↺', 'Turn left', () => turn(-30)), button('↻', 'Turn right', () => turn(30)), button('Reset', 'Reset view', () => view.reset())];
  const swap = button('Flat map', null, () => { plan ? start3d() : startPlan(null); refresh(); });
  const zoom = (f) => stage?.fly({ ppm: stage.cam.ppm * f }, 250), turn = (d) => stage?.fly({ bearing: stage.cam.bearing + d }, 350);

  const cameraAt = (c) => { const [x, y] = model.frame.toLocal(c.center.lng, c.center.lat); return { x, y, ppm: model.frame.ppmFor(c.zoom), pitch: flat ? 0 : c.pitch, bearing: flat ? 0 : c.bearing }; };
  const home = () => cameraAt(model.scene.camera);
  // A scene's camera is meant for a wide map; a tall one opens on the highlighted buildings.
  const opening = () => { const [W, H] = stage.box(); return W < H ? around() : home(); };
  // The camera that shows every highlighted building, whatever the shape of the element.
  const around = () => {
    const [W, H] = stage.box(), c = home(), ids = [...model.sites.keys()], lit = ids.filter((id) => model.emphasisOf(id) !== 'muted'), pts = (lit.length ? lit : ids).flatMap((id) => { const s = model.sites.get(id); return [[...s.center, 0], [...s.center, s.height]]; });
    return pts.length ? frameOn(pts, { W, H, bearing: c.bearing, pitch: c.pitch, minD: 520, inset: W < H ? [0.26, 0.14, 0.3, 0.14] : [0.24, 0.12, 0.16, 0.12] }) : c;
  };
  const hovering = (id) => { if (hovered === id) return false; hovered = id; if (city) { city.hovered = id; for (const l of labels.signs.values()) l.hot = l.g.id === id; stage.canvas.classList.toggle('cv-over', !!id); stage.triggerRepaint(); } plan?.hover(id); return true; };
  const point = (id) => { if (hovering(id)) emit('hover', id); };
  const pick = (id) => { if (model.select(id)) { refresh(); if (model.selected) flyTo(model.selected); } emit('select', model.selected); };

  const stop = () => { clearTimeout(wait); labels?.destroy(); stage?.destroy(); plan?.destroy(); city = solid = stage = labels = plan = null; hovered = null; };
  function start3d() {
    stop(); model.flat = false; reason = null; flat = false;
    try {
      city = new City(model.frame); city.theme = theme; solid = new Scene3D(city, model);
      stage = new Stage(stageBox, city, { cam: home(), tick: (now) => solid.tick(now), onTouch: () => { framing = null; } });
      sized = hasSize(); stage.onresize = settle;
      const { canvas } = stage;
      canvas.tabIndex = 0; canvas.setAttribute('role', 'application'); canvas.setAttribute('aria-label', '3D map. Arrow keys move it, Shift with arrow keys turns and tilts it, plus and minus zoom. Buildings follow as buttons.');
      stage.onclick = (x, y) => pick(solid.hit(x, y)); stage.onhover = (x, y) => point(x == null ? null : solid.hit(x, y));
      labels = new Labels(stageBox, { project: (...p) => city?.project(...p), onPick: (g) => pick(g.id), onHover: (g) => point(g ? g.id : null) });
      labels.avoid = () => [info, ...bar.children].filter((n) => !n.hidden).map((n) => n.getBoundingClientRect());
      city.onframe = () => labels?.layout();
      // A graphics context that does not come back within a few seconds counts as no 3D.
      stage.on('webglcontextlost', () => { wait = setTimeout(() => { startPlan('The 3D map stopped working.'); refresh(); }, 4000); });
      stage.on('webglcontextrestored', () => clearTimeout(wait));
      solid.sync(); solid.setContext(context);
      frame(opening, 0);
    } catch (e) { console.warn('3D map:', e.message); startPlan('This browser cannot draw the 3D map.'); }
  }
  // Tiles around the starting view, added to whatever shapes the host already gave.
  async function loadTiles() {
    const z = tiles.zoom || 14, n = 2 ** z, { lat, lng } = model.scene.camera.center, tx = Math.floor(((lng + 180) / 360) * n), ty = Math.floor(((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * n), from = model.frame, jobs = [];
    for (let x = tx - 1; x <= tx + 1; x++) for (let y = ty - 1; y <= ty + 1; y++) if (y >= 0 && y < n) jobs.push([(x + n) % n, y]);
    const got = await Promise.all(jobs.map(async ([x, y]) => { try { const b = await tiles.load(z, x, y); return b ? readCity(new Uint8Array(b), { z, x, y }) : null; } catch (e) { console.warn('Map tile:', e.message); return false; } }));
    if (dead || model.frame !== from) return;
    const add = (k) => ({ type: 'FeatureCollection', features: [...got.filter(Boolean).flatMap((g) => g[k].features), ...(given[k]?.features || [])] });
    Object.assign(context, { surroundings: add('surroundings'), ground: add('ground') });
    solid ? solid.setContext(context) : plan.setContext(context); refresh();
    if (got.includes(false)) tell('error', { message: 'Some map tiles could not load. The buildings on your list are still shown.' });
  }
  const tell = (e, d) => { settled.set(e, d); emit(e, d); };
  function startPlan(why) { stop(); model.flat = true; reason = why; if (why) tell('error', { message: why }); plan = new Plan(stageBox, model, { ...context, onPick: pick, onHover: point }); }

  function refresh() {
    if (dead) return;
    dress(root, theme); if (city) city.theme = theme;
    if (solid) {
      solid.refresh(); labels.setSigns(solid.signs()); labels.setMarks(solid.marks());
      for (const l of labels.signs.values()) l.hot = l.g.id === hovered;
      stage.triggerRepaint();
    } else plan.refresh();
    const said = plan ? ['Flat map: heights are written, not drawn.'] : [model.note(solid.stats)]; if (reason) said.unshift(reason);
    note.textContent = said.filter(Boolean).join(' '); note.hidden = !note.textContent;
    const a = model.around(); heights.hidden = !!plan || a.hidden || model.scene.surroundings.height_scale === 1; heights.setAttribute('aria-pressed', String(model.trueHeights));
    spot.hidden = !!plan || !model.shortlisted(); spot.setAttribute('aria-pressed', String(model.spotlight));
    for (const b of only3d) b.hidden = !!plan; above.setAttribute('aria-pressed', String(flat));
    swap.textContent = plan ? '3D map' : 'Flat map'; swap.hidden = !!reason;
    credit.textContent = model.scene.attributions.join(' · ');
    const used = new Set([...model.sites.keys()].map((id) => model.emphasisOf(id))); [...key.children].forEach((li, i) => { li.hidden = !used.has(['focus', 'interested', 'candidate', 'muted'][i]); });
    emit('change', { selected: model.selected, mode: view.mode });
  }
  function flyTo(id) {
    if (!stage) return;
    frame(() => closeUp(id), 1300);
  }
  function closeUp(id) {
    const s = model.sites.get(id); if (!s) return opening();
    const [W, H] = stage.box(), [x, y] = s.center, r = 45 + (s.ring ? Math.max(...s.ring.map((p) => Math.hypot(p[0] - x, p[1] - y))) : 20);
    return frameOn([[x - r, y, 0], [x + r, y, 0], [x, y - r, 0], [x, y + r, 0], [x, y, s.height]], { W, H, bearing: flat ? 0 : stage.cam.bearing, pitch: flat ? 0 : Math.max(50, stage.cam.pitch), minD: 520, inset: [0.24, 0.16, 0.24, 0.16] });
  }

  const view = {
    model, on, pick, root,
    get mode() { return plan ? 'plan' : '3d'; },
    /** False once the browser has turned out not to draw 3D. The plan is then shown. */
    get available() { return !reason; },
    get problems() { return [...model.problems]; },
    /** A new scene. The camera and the selection stay as they are. A scene that cannot be read throws and changes nothing. */
    update(next, more = {}) {
      const { frame, scene: old } = model, around = 'surroundings' in more || 'ground' in more;
      model.load(next); Object.assign(given, more); Object.assign(context, more); if (next.theme !== old.theme) theme = next.theme;
      if (model.frame !== frame) { Object.assign(context, given); plan ? startPlan(reason) : start3d(); if (tiles) loadTiles(); } // another city: begin again
      else if (solid) { const moved = solid.sync(); if (moved || around) solid.setContext(context); }
      else plan.setContext(context);
      refresh();
    },
    select(id, { fly = true } = {}) { if (!model.select(id)) return; refresh(); if (fly && model.selected) flyTo(model.selected); },
    hover: (id) => { hovering(id != null && model.sites.has(id) ? id : null); },
    /** Raise or mute one building at once; null returns it to what the scene says. */
    setEmphasis(id, emphasis) { if (model.setEmphasis(id, emphasis)) refresh(); },
    setTrueHeights(yes) { model.trueHeights = !!yes; refresh(); },
    setSpotlight(yes) { model.spotlight = !!yes; refresh(); },
    setTheme(t) { if (THEMES[t]) { theme = t; refresh(); } },
    topDown(yes) { flat = !!yes; const { pitch, bearing } = home(); stage?.fly({ pitch, bearing }, 900); above.setAttribute('aria-pressed', String(flat)); },
    /** Show every highlighted building at once. */
    fit() { if (stage) frame(around, 1000); },
    /** Visit a camera preset without changing the scene, selection or reset position. */
    lookAt(camera) {
      if (!stage) return;
      flat = false;
      frame(() => cameraAt(camera), 1000);
      above.setAttribute('aria-pressed', 'false');
    },
    reset() { flat = false; if (stage) frame(opening, 1000); above.setAttribute('aria-pressed', 'false'); },
    destroy() { if (dead) return; dead = true; sheet.removeEventListener('load', settle); stop(); events.clear(); root.remove(); },
  };
  mode === 'plan' ? startPlan(null) : start3d();
  refresh(); if (tiles) loadTiles();
  tell('ready', { mode: view.mode });
  return view;
}

/** The entry point described in docs/architecture.md. The same view, with setScene() for update(). */
export async function createMap(container, { scene, ...options }) {
  const view = mount(container, scene, options);
  return Object.assign(view, { setScene: view.update });
}
