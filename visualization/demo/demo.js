import { mount, buildingList } from '../src/index.js';

const get = async (name) => (await fetch(`data/${name}`)).json(), ask = new URLSearchParams(location.search);
const [scene, surroundings, ground] = await Promise.all(['map-scene.json', 'surroundings.geojson', 'ground.geojson'].map(get));
if (ask.get('theme') === 'dusk') scene.theme = 'dusk';
const view = mount(document.getElementById('map'), scene, { surroundings, ground, mode: ask.get('mode') === 'plan' ? 'plan' : 'auto' });
buildingList(document.getElementById('list'), view, { title: 'Homes by building', onToggle: (id, wanted) => view.setEmphasis(id, wanted ? 'interested' : 'candidate') });
document.documentElement.dataset.ready = view.mode;
window.demo = view;
