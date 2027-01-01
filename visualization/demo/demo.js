import { mount, buildingList } from '../src/index.js';

const get = async (name) => (await fetch(`data/${name}`)).json(), ask = new URLSearchParams(location.search);
const [scene, surroundings, ground] = await Promise.all(['map-scene.json', 'surroundings.geojson', 'ground.geojson'].map(get));
if (ask.get('theme') === 'dusk') scene.theme = 'dusk';
const view = mount(document.getElementById('map'), scene, { surroundings, ground, mode: ask.get('mode') === 'plan' ? 'plan' : 'auto' });
buildingList(document.getElementById('list'), view, { title: 'Homes by building', onToggle: (id, wanted) => view.setEmphasis(id, wanted ? 'interested' : 'candidate') });
const refinery = document.getElementById('refinery'), bridge = document.getElementById('bridge'), dusk = document.getElementById('dusk');
const showViews = () => { refinery.hidden = bridge.hidden = view.mode !== '3d'; };
showViews();
view.on('change', showViews);
refinery.onclick = () => view.lookAt({
  center: { lat: 40.7147, lng: -73.9675 }, pitch: 61, bearing: 245,
  zoom: view.root.clientWidth < 600 ? 17.25 : 18,
});
bridge.onclick = () => view.lookAt({
  center: { lat: 40.71196, lng: -73.97294 }, pitch: 67, bearing: 348,
  zoom: view.root.clientWidth < 600 ? 15 : 16.1,
});
dusk.setAttribute('aria-pressed', String(scene.theme === 'dusk'));
dusk.onclick = () => {
  const night = view.root.dataset.theme !== 'dusk';
  view.setTheme(night ? 'dusk' : 'day');
  dusk.setAttribute('aria-pressed', String(night));
};
document.documentElement.dataset.ready = view.mode;
window.demo = view;
