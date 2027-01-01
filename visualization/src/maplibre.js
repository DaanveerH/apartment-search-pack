// The same model inside a MapLibre GL JS map that the host already has, for real street tiles underneath.
// MapLibre is not bundled: pass your own map, version 5 or later, with its style loaded.
import { SceneModel } from './model.js';
import { City } from './city.js';
import { Scene3D } from './scene3d.js';
import { Labels } from './labels.js';
import { focal } from './camera.js';
import { dress } from './palette.js';

/** Returns {model, update, select, refresh, destroy}. The page must load city-view.css. */
export function addToMap(map, scene, { surroundings = null, onSelect = null, below } = {}) {
  const model = new SceneModel(scene), city = new City(model.frame), solid = new Scene3D(city, model), context = { surroundings };
  city.theme = scene.theme;
  // The scale notice and the credits come with the layer, so a host cannot leave them out by accident.
  const root = document.createElement('div'), info = document.createElement('p'), credit = document.createElement('p');
  root.className = 'cv-layer'; info.className = 'cv-info'; info.setAttribute('role', 'note'); credit.className = 'cv-credit'; root.append(info, credit); map.getContainer().append(root);
  const refresh = () => {
    dress(root, city.theme); info.textContent = model.note(solid.stats) || ''; info.hidden = !info.textContent; credit.textContent = model.scene.attributions.join(' · ');
    solid.refresh(); labels.setSigns(solid.signs()); labels.setMarks(solid.marks()); map.triggerRepaint();
  };
  const pick = (id) => { if (model.select(id)) refresh(); onSelect?.(model.selected); };
  const labels = new Labels(root, { project: (...p) => city.project(...p), onPick: (g) => pick(g.id), onHover: (g) => { city.hovered = g?.id ?? null; map.triggerRepaint(); } });
  labels.avoid = () => (info.hidden ? [] : [info.getBoundingClientRect()]);
  city.onframe = () => {
    const D = focal(map.getCanvas().clientHeight, map.getVerticalFieldOfView?.()) / city.ppm;
    city.fog = [D * 1.15, D * 1.15 + 6500, 0.8]; city.edgeFade = [Math.max(700, D * 0.75), Math.max(2400, D * 1.75)];
    labels.layout(); if (solid.tick(performance.now())) map.triggerRepaint();
  };
  const click = (e) => pick(solid.hit(e.point.x, e.point.y)), layers = [city.shadowLayer, city.modelLayer, city.homesLayer];
  for (const l of layers) map.addLayer(l, l === city.homesLayer ? undefined : below);
  map.on('click', click); solid.sync(); solid.setContext(context); refresh();
  return {
    model, refresh, get stats() { return solid.stats; },
    update(next) { if (!model.near(next.camera.center)) throw new Error('Another city needs a new addToMap()'); model.load(next); city.theme = next.theme; if (solid.sync()) solid.setContext(context); refresh(); },
    select(id) { if (model.select(id)) refresh(); },
    destroy() { map.off('click', click); for (const l of layers) if (map.getLayer(l.id)) map.removeLayer(l.id); labels.destroy(); root.remove(); },
  };
}
