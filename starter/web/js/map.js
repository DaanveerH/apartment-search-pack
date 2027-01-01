// The 3D view. It draws the scene the server builds and reports clicks; the list works the same with or without it.
import { h, icon } from "./dom.js";
import { S, entry, go, loadScene, loadShapes, render } from "./state.js";

const MODULE = "/visualization/src/index.js", SHEET = "/visualization/src/city-view.css";
const M = { view: null, box: null, drawn: null, want: null, module: null, shapes: null, busy: false, error: null, open: false };
const theme = () => (document.documentElement.dataset.theme === "dusk" ? "dusk" : "day");

export function mapPanel(chosen) {
  const can = S.data.can.map.ok && S.data.can.scene.ok;
  M.want = can ? { building: chosen?.building.location ? chosen.building.id : null } : null;
  if (!can) return null;
  return h("section", { class: `stage${M.open ? " open" : ""}`, "aria-label": "Map", key: "stage" },
    h("button", { type: "button", class: "button map-toggle", "aria-expanded": String(M.open), onclick: () => { M.open = !M.open; render(); } }, icon("map"), M.open ? "Hide map" : "Show map"),
    M.error ? h("p", { class: "notice warn", key: "error" }, icon("warn"), M.error) : null,
    chosen && !chosen.building.location ? h("p", { class: "notice", key: "off" }, icon("info"), "This home is not on the map, because its exact address is not known.") : null,
    h("div", { id: "map", key: "map", raw: true }));
}

/** The home a click on a building should open: the best ranked one still in play, otherwise the best ranked. */
function homeIn(building) {
  const inside = S.data.listings.filter((l) => l.building.id === building).sort((a, b) => (entry(a.id)?.rank ?? 1e9) - (entry(b.id)?.rank ?? 1e9));
  return inside.find((l) => S.data.decisions[l.id]?.interest !== "passed") ?? inside[0];
}
function picked(building) {
  if (building && S.route[1] && S.data.listings.find((l) => l.id === S.route[1])?.building.id === building) return;
  const home = building && homeIn(building);
  home ? go("homes", home.id) : go("homes");
}
function close() { M.view?.destroy(); M.view = M.box = M.drawn = null; }

/** The map measures itself when it starts, so its styles have to be there first. */
const styled = () => new Promise((done, fail) => document.head.append(Object.assign(document.createElement("link"), { rel: "stylesheet", href: SHEET, onload: done, onerror: () => fail(new Error("The map's styles are missing.")) })));

/** After each redraw: start the map when its box appears, refresh it when something it shows has changed. */
export async function afterDraw() {
  const box = document.getElementById("map");
  if (M.box && M.box !== box) close();
  if (!box || !M.want || M.busy || M.error) return;
  if (!box.clientWidth) return; // hidden on a small screen until asked for
  const key = { data: S.data, theme: theme(), building: M.want.building };
  if (M.drawn && Object.keys(key).every((k) => M.drawn[k] === key[k])) return;
  M.busy = true;
  try {
    if (!M.module) [M.module] = await Promise.all([import(MODULE), styled()]);
    M.shapes ??= await loadShapes();
    const scene = await loadScene(key.building, key.theme);
    if (!box.isConnected) return;
    if (!M.view) { M.box = box; M.view = M.module.mount(box, scene, { ...M.shapes, onSelect: picked }); } else M.view.update(scene);
    M.view.setTheme(key.theme);
    if (!M.drawn || M.drawn.building !== key.building) { M.view.select(key.building); if (!key.building) M.view.fit(); }
    M.drawn = key;
  } catch (e) {
    console.error(e);
    close();
    M.error = "The map could not start. The list and everything else still work.";
  } finally {
    M.busy = false;
    render(); // catches a change made while the scene was loading
  }
}
