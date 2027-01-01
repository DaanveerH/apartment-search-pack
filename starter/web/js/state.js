// What the page knows, and the only place that talks to the local server.
export const S = { data: null, setup: null, route: [], filter: "look", busy: false, error: null, problems: [], edits: {}, trip: {}, tripForms: {}, form: null };
let draw = () => {};
export const onDraw = (fn) => { draw = fn; };
export const render = () => draw();

async function call(path, body, method = "POST") {
  let reply;
  try {
    reply = await fetch(path, body ? { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  } catch {
    throw Object.assign(new Error("The app has stopped. Start it again, then reload this page."), { problems: [] });
  }
  const doc = await reply.json();
  if (!reply.ok) throw Object.assign(new Error(doc.error), { problems: doc.problems || [] });
  return doc;
}
export const load = async () => { S.data = await call("/api/state"); };
export const loadSetup = async () => { S.setup = await call("/api/setup"); };
export const loadScene = (selected, theme) => call(`/api/scene?${new URLSearchParams({ ...(selected ? { building: selected } : {}), theme })}`);

export const loadShapes = () => call("/api/shapes");

let clear;
export function say(text) {
  const box = document.getElementById("status");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(clear);
  clear = setTimeout(() => { box.classList.remove("on"); box.textContent = ""; }, 5000);
}

/** Send a change, show the result, and say what happened. Returns the reply, or null when it was refused. */
async function change(method, path, body, done) {
  S.busy = true; S.error = null; S.problems = []; render();
  try {
    const reply = await call(path, body, method);
    if (reply.state) S.data = reply.state; // a preview changes nothing, so it has none
    if (done) say(done);
    return reply;
  } catch (e) {
    S.error = e.message;
    S.problems = e.problems;
    say(e.message);
    return null;
  } finally { S.busy = false; render(); }
}
export const put = (path, body, done) => change("PUT", path, body, done);
export const post = (path, body, done) => change("POST", path, body, done);
export const mark = (id, body, done) => put(`/api/decisions/${encodeURIComponent(id)}`, body, done);

export const listing = (id) => S.data.listings.find((l) => l.id === id);
export const entry = (id) => S.data.shortlist?.entries.find((e) => e.listing_id === id);
export const person = (id) => S.data.preferences.people.find((p) => p.id === id)?.label ?? "Someone";
export const goals = () => S.data.preferences.destinations;
export const go = (...parts) => { location.hash = `#/${parts.map(encodeURIComponent).join("/")}`; };
export const href = (...parts) => `#/${parts.map(encodeURIComponent).join("/")}`;
