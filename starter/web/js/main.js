import { h, icon, patch } from "./dom.js";
import { S, href, load, loadSetup, onDraw, render } from "./state.js";
import { longDay } from "./format.js";
import { homes } from "./homes.js";
import { preferences, unsaved } from "./preferences.js";
import { messages } from "./messages.js";
import { setup } from "./setup.js";
import { afterDraw } from "./map.js";

const PAGES = { homes: ["Homes", homes], preferences: ["Preferences", preferences], messages: ["Messages", messages], setup: ["Setup", setup] };
const main = document.getElementById("main"), top = document.getElementById("top");

function theme() {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dusk" ? "day" : "dusk";
  try { localStorage.setItem("starter-theme", root.dataset.theme); } catch { /* fine without */ }
  render();
}

function draw() {
  if (!S.data) return;
  const [page, id] = S.route, dusk = document.documentElement.dataset.theme === "dusk";
  patch(top, [
    h("div", { class: "bar", key: "bar" }, h("h1", {}, "Apartment search"),
      h("nav", { "aria-label": "Main" }, Object.entries(PAGES).map(([k, [name]]) => h("a", { key: k, href: href(k), "aria-current": k === page ? "page" : null }, name, k === "preferences" && unsaved() ? h("span", { class: "dot" }, h("span", { class: "sr" }, " (not saved)")) : null))),
      h("button", { type: "button", class: "icon-btn", onclick: theme, "aria-label": dusk ? "Use the light theme" : "Use the dark theme" }, icon(dusk ? "sun" : "moon"))),
    S.data.sample ? h("p", { class: "sample", key: "sample" }, h("b", {}, S.data.city.name), ` ${longDay(S.data.now)}. Every home, person, price and trip here is invented.`) : null]);
  patch(main, PAGES[page][1](id));
  afterDraw();
}

let last = "";
function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map((x) => { try { return decodeURIComponent(x); } catch { return x; } });
  S.route = PAGES[parts[0]] ? parts : ["homes"];
  S.problems = [];
  const [page, id] = S.route, changed = `${page}/${id ?? ""}` !== last;
  last = `${page}/${id ?? ""}`;
  document.title = `${PAGES[page][0]} | Apartment search`;
  if (page === "setup") { S.setup = null; loadSetup().then(render, () => {}); }
  render();
  if (!changed || !S.started) return;
  // Move the reader to what the link opened: a section, a home, or the page.
  const target = page === "preferences" && id ? document.getElementById(`title-${id}`) : page === "homes" && id ? document.getElementById("home-name") : null;
  (target ?? main).focus({ preventScroll: !!target && page === "homes" });
  if (page === "homes" && id) document.querySelector(".detail").scrollTo?.(0, 0);
  if (page !== "preferences") scrollTo(0, 0);
}

onDraw(draw);
addEventListener("hashchange", route);
addEventListener("beforeunload", (e) => { if (unsaved()) e.preventDefault(); });
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); main.focus(); });
try {
  await load();
  route();
  S.started = true;
} catch (e) {
  main.replaceChildren(Object.assign(document.createElement("p"), { className: "loading", textContent: e.message }));
}
