// Every sensible way to each place, with the usual time, the slowest time and the person's own limits.
import { h, icon } from "./dom.js";
import { S, goals, person, post, render } from "./state.js";
import { MODE, clock, day, plural } from "./format.js";

export const tripsOf = (l) => S.data.commutes.filter((c) => c.building_id === l.building.id);
export const judged = (l, goal) => S.data.trips[l.building.id]?.[goal.id] ?? null;
export const nameOf = (o) => {
  const ridden = o.legs.filter((g) => g.mode !== "walk");
  return ridden.length ? ridden.map((g) => ["walk", "bike", "bikeshare", "ferry"].includes(g.mode) || !g.line ? MODE[g.mode] : `${MODE[g.mode]} ${g.line}`).join(" + ") : "Walk";
};
export const slow = (o) => (o.door_to_door.worst == null ? "slowest unknown" : `up to ${o.door_to_door.worst}`);

/** The trip a person would most likely take, for one line in the list. */
export function bestTrip(l, goal) {
  const verdict = judged(l, goal), option = tripsOf(l).find((c) => c.destination_id === goal.id)?.options.find((o) => o.id === verdict?.best);
  return option ? { option, answer: verdict.answer } : null;
}

/** Why a trip is not simply fine, in the order that matters. Uses the same limits the shared rules check. */
function reasons(o, goal, answer) {
  if (answer === true) return "Within your limits";
  const t = o.door_to_door, out = [], modes = [...new Set(o.legs.map((g) => g.mode))].filter((m) => m !== "walk");
  const refused = (modes.length ? modes : ["walk"]).filter((m) => !goal.allowed_modes.includes(m));
  if (refused.length) out.push(`uses ${refused.map((m) => MODE[m].toLowerCase()).join(" and ")}`);
  if (modes.length > 1 && !goal.allow_mixed) out.push("combines two ways");
  if (goal.max_typical_minutes != null && t.typical > goal.max_typical_minutes) out.push(`${t.typical - goal.max_typical_minutes} min over on a normal day`);
  if (goal.max_worst_case_minutes != null && t.worst != null && t.worst > goal.max_worst_case_minutes) out.push(`${t.worst - goal.max_worst_case_minutes} min over on a bad day`);
  if (goal.max_transfers != null && o.transfers > goal.max_transfers) out.push("too many changes");
  if (modes.length && goal.max_walk_minutes != null && o.walk_minutes > goal.max_walk_minutes) out.push(`${Math.round(o.walk_minutes)} min of walking`);
  if (answer === null) {
    if (t.worst == null && goal.max_worst_case_minutes != null) out.push("slowest time is not known");
    if (o.disruptions.length) out.push("delays announced");
  }
  const text = out.join(", ") || (answer === false ? "Outside your limits" : "Not settled");
  return text[0].toUpperCase() + text.slice(1);
}

const pct = (v, top) => `${Math.min(100, (v / top) * 100)}%`;
function range(o, goal, top) {
  const t = o.door_to_door, end = t.worst ?? t.typical;
  return h("span", { class: "range", "aria-hidden": "true" },
    h("i", { class: `span${t.worst == null ? " open" : ""}`, style: { left: pct(t.best ?? t.typical, top), width: t.worst == null ? pct(top - (t.best ?? t.typical), top) : pct(end - (t.best ?? t.typical), top) } }),
    h("i", { class: "usual", style: { left: pct(t.typical, top) } }),
    goal.max_typical_minutes != null ? h("i", { class: "limit", style: { left: pct(goal.max_typical_minutes, top) } }) : null,
    goal.max_worst_case_minutes != null ? h("i", { class: "limit bad", style: { left: pct(goal.max_worst_case_minutes, top) } }) : null);
}
const MARK = { true: ["check", "good"], false: ["x", "no"], null: ["ask", "ask"] };
const BASIS = { observed_range: "from the spread of past trips", missed_connection: "if you miss a connection", frequency: "if you just miss a departure", assumed_buffer: "with a margin we assumed", unknown: "not known" };
const EVIDENCE = { measured: "Measured trips", scheduled: "Timetable", estimated: "Estimate" };

const PLACEHOLDER = { Home: "home", Change: null };
/** A typed trip has no stop names, only "Home", "Change" and "Destination". Say what is known and leave out the rest. */
function legText(g, goal) {
  const from = g.from in PLACEHOLDER ? PLACEHOLDER[g.from] : g.from;
  const to = g.to in PLACEHOLDER ? PLACEHOLDER[g.to] : g.to === "Destination" ? goal.label : g.to;
  return `${from ? ` from ${from}` : ""}${to ? ` to ${to}` : ""}, ${g.minutes.typical} min`;
}

async function removeTrip(l, goal, o, from) {
  const section = from.closest(".trip");
  if (await post("/api/trips/remove", { building_id: l.building.id, destination_id: goal.id, option_id: o.id }, "Trip removed.")) section.querySelector("h4").focus();
}

/** When a trip the person entered was looked up, and the way to take it out again. City data has neither. */
function ownLine(l, goal, o) {
  const own = judged(l, goal)?.mine?.[o.id];
  if (!own) return null;
  return h("p", { class: `way-own${own.stale ? " stale" : ""}` },
    h("span", {}, own.stale ? icon("warn") : null, `You entered this. ${own.text}`, own.stale ? h("b", {}, ". May be out of date") : null),
    h("button", { type: "button", class: "text", disabled: S.busy, onclick: (e) => removeTrip(l, goal, o, e.currentTarget) }, "Remove", h("span", { class: "sr" }, ` the trip by ${nameOf(o)}`)));
}

function option(l, goal, o, top) {
  const answer = judged(l, goal)?.judged[o.id] ?? null, [mark, tone] = MARK[answer], key = `${l.id}|${goal.id}`, open = S.trip[key] === o.id;
  return h("li", { key: o.id, class: `way ${tone}` },
    h("button", { type: "button", class: "way-row", "aria-expanded": String(open), onclick: () => { S.trip = { ...S.trip, [key]: open ? null : o.id }; render(); } },
      h("span", { class: "way-name" }, nameOf(o)),
      h("span", { class: "way-time" }, h("b", {}, o.door_to_door.typical), " min, ", slow(o)),
      range(o, goal, top),
      h("span", { class: "way-why" }, icon(mark), reasons(o, goal, answer))),
    open ? h("div", { class: "way-more" },
      h("ol", {}, o.legs.map((g, i) => h("li", { key: i }, h("b", {}, `${MODE[g.mode]}${g.line && !["bikeshare", "ferry"].includes(g.mode) ? ` ${g.line}` : ""}`), legText(g, goal)))),
      h("p", { class: "hint" }, `${EVIDENCE[o.evidence]}. ${o.depart_at ? `Leave at ${clock(o.depart_at)}, arrive at ${clock(o.arrive_at)}. ` : ""}${plural(Math.round(o.walk_minutes), "minute")} of walking in total. Slowest time ${BASIS[o.worst_basis]}.`),
      o.disruptions.map((d) => h("p", { key: d.id, class: "notice" }, icon("warn"), `${d.text} From ${day(d.from)}${d.until ? ` until ${day(d.until)}` : ", with no end date"}.`))) : null,
    ownLine(l, goal, o));
}

/** Ways that work first, then open questions, then the ones that do not. More than two refusals fold away. */
function ways(l, goal, c, top) {
  const told = judged(l, goal)?.judged ?? {}, order = (o) => [true, null, false].indexOf(told[o.id] ?? null), key = `all:${l.id}|${goal.id}`;
  const all = [...c.options].sort((a, b) => order(a) - order(b) || a.door_to_door.typical - b.door_to_door.typical);
  const good = all.filter((o) => order(o) < 2).length, shown = S.trip[key] ? all : all.slice(0, Math.max(good, 2));
  return [h("ul", { class: "ways", key: "ways" }, shown.map((o) => option(l, goal, o, top))),
    all.length > shown.length || S.trip[key] ? h("button", { key: "more", type: "button", class: "text", onclick: () => { S.trip = { ...S.trip, [key]: !S.trip[key] }; render(); } }, S.trip[key] ? "Show fewer" : `Show ${plural(all.length - shown.length, "way")} outside your limits`) : null];
}

// ---- a trip the person looked up ----------------------------------------------

const NO_LINE = new Set(["walk", "bike", "scooter", "car", "rideshare"]);
const HOW = { observed_range: "I have seen it take that long", missed_connection: "What a missed connection costs", frequency: "What just missing a departure costs", assumed_buffer: "A margin I am allowing" };
const KIND = { estimated: "An estimate, such as a map's suggestion", scheduled: "A timetable", measured: "I made the trip and timed it" };
let legs = 0;
const newLeg = () => ({ id: ++legs, mode: S.data.city.travel_modes[0], line: "", minutes: "" });
const draft = (key) => (S.tripForms[key] ??= { legs: [newLeg()], waits: "", worst: "", basis: "", evidence: "estimated", on: S.data.now.slice(0, 10), error: null });
const given = (v) => String(v).trim() !== "";
const total = (f) => (f.legs.every((g) => given(g.minutes)) ? f.legs.reduce((n, g) => n + Number(g.minutes), Number(f.waits || 0)) : null);

/** The first thing to put right, as [field, sentence]. */
function wrong(f) {
  const leg = f.legs.findIndex((g) => !(Number(g.minutes) > 0));
  if (leg >= 0) return [`leg${f.legs[leg].id}-minutes`, `Give the minutes for part ${leg + 1}, as a number above zero.`];
  if (given(f.waits) && !(Number(f.waits) >= 0)) return ["waits", "Waiting cannot be less than zero."];
  if (given(f.worst) && Number(f.worst) < total(f)) return ["worst", `The slowest time cannot be shorter than the usual ${total(f)} minutes. Raise it, or leave it empty if you do not know.`];
  if (given(f.worst) && !f.basis) return ["basis", "Say how you know the slowest time, or leave the time empty."];
  if (!given(f.worst) && f.basis) return ["worst", "Give the slowest time, or set how you know it back to Not known."];
  if (!f.on) return ["on", "Give the day you looked this up."];
  return null;
}

async function saveTrip(e, l, goal, key) {
  e.preventDefault();
  const form = e.target, box = form.closest("details"), section = form.closest(".trip"), f = draft(key);
  const refuse = (field, text) => { f.error = { field, text }; render(); form.querySelector(`[data-field="${field}"]`)?.focus(); };
  const bad = wrong(f);
  if (bad) return refuse(...bad);
  f.error = null;
  const trip = {
    building_id: l.building.id, destination_id: goal.id, looked_up_on: f.on, evidence: f.evidence,
    legs: f.legs.map((g) => ({ mode: g.mode, ...(!NO_LINE.has(g.mode) && g.line.trim() ? { line: g.line.trim() } : {}), minutes: Number(g.minutes) })),
    ...(given(f.waits) ? { waits: Number(f.waits) } : {}),
    ...(given(f.worst) ? { worst_minutes: Number(f.worst), worst_basis: f.basis } : {}),
  };
  const reply = await post("/api/trips", { trip }, "Trip added.");
  if (!reply) return refuse(null, [S.error, ...S.problems].join(" "));
  const added = reply.result.added[0];
  if (!added) return refuse(null, reply.result.skipped.join(" ") || "That trip was not added.");
  delete S.tripForms[key];
  S.trip = { ...S.trip, [`all:${key}`]: true };
  box.open = false;
  render();
  section.querySelector("h4").focus();
}

function tripForm(l, goal) {
  const key = `${l.id}|${goal.id}`, f = draft(key), id = (name) => `t-${goal.id}-${name}`, sum = total(f);
  const set = (target, name) => (e) => { target[name] = e.target.value; f.error = null; render(); };
  const field = (name, label, control, props, more, wide) => h("div", { key: name, class: `q${wide ? " wide" : ""}` }, h("label", { for: id(name) }, label),
    h(control, { id: id(name), "data-field": name, "aria-invalid": f.error?.field === name ? "true" : null, "aria-describedby": f.error?.field === name ? id("error") : null, ...props }, more));
  const options = (words) => Object.entries(words).map(([v, text]) => h("option", { key: v, value: v }, text));
  const number = (target, name) => ({ type: "number", min: 0, step: "any", inputmode: "numeric", value: target[name], oninput: set(target, name) });
  return h("details", { class: "trip-add", key: `add:${key}` }, h("summary", {}, "Add a trip you looked up"),
    h("form", { onsubmit: (e) => saveTrip(e, l, goal, key), novalidate: true },
      h("p", { class: "hint" }, "Each part of the way, in order. Entering the same ways and line again replaces the earlier one."),
      f.legs.map((g, i) => h("fieldset", { key: g.id, class: "leg" }, h("legend", {}, `Part ${i + 1}`), h("div", { class: "leg-row" },
        field(`leg${g.id}-mode`, "Way to travel", "select", { value: g.mode, onchange: set(g, "mode") }, S.data.city.travel_modes.map((m) => h("option", { key: m, value: m }, MODE[m] ?? m))),
        NO_LINE.has(g.mode) ? null : field(`leg${g.id}-line`, ["Line ", h("span", { class: "hint", key: "o" }, "optional")], "input", { type: "text", maxlength: 40, value: g.line, oninput: set(g, "line") }),
        field(`leg${g.id}-minutes`, "Minutes", "input", number(g, "minutes")),
        f.legs.length > 1 ? h("button", { key: "x", type: "button", class: "icon-btn", "aria-label": `Remove part ${i + 1}`, onclick: (e) => { const form = e.currentTarget.closest("form"); f.legs.splice(i, 1); f.error = null; render(); form.querySelector(".add-leg").focus(); } }, icon("x")) : null))),
      h("button", { key: "more", type: "button", class: "text add-leg", onclick: (e) => { const form = e.currentTarget.closest("form"), g = newLeg(); f.legs.push(g); render(); form.querySelector(`[data-field="leg${g.id}-mode"]`).focus(); } }, "Add another part"),
      h("div", { key: "rest", class: "grid tight" },
        field("waits", ["Minutes of waiting ", h("span", { class: "hint", key: "o" }, "optional")], "input", number(f, "waits")),
        h("p", { key: "total", class: "q total", role: "status" }, sum == null ? "Door to door: fill in the minutes for each part." : h("span", {}, "Door to door: ", h("b", {}, `${sum} min`))),
        field("worst", ["Slowest door to door ", h("span", { class: "hint", key: "o" }, "optional")], "input", number(f, "worst")),
        field("basis", "How you know the slowest", "select", { value: f.basis, onchange: set(f, "basis") }, [h("option", { key: "", value: "" }, "Not known"), ...options(HOW)], true),
        h("p", { key: "unknown", class: "q wide hint" }, given(f.worst) ? "Minutes on a bad day, including walking and waiting." : "Left empty, the slowest time is recorded as unknown. It is never guessed."),
        field("evidence", "What this is based on", "select", { value: f.evidence, onchange: set(f, "evidence") }, options(KIND), true),
        field("on", "Day you looked it up", "input", { type: "date", max: S.data.now.slice(0, 10), value: f.on, oninput: set(f, "on") })),
      f.error ? h("p", { key: "error", class: "error", id: id("error"), role: "alert" }, icon("warn"), f.error.text) : null,
      h("button", { key: "save", type: "submit", class: "button", disabled: S.busy }, "Add this trip")));
}

export function tripSection(l) {
  if (!goals().length) return h("p", { class: "hint" }, "Add the places you travel to under Preferences.");
  const all = tripsOf(l);
  const top = Math.max(30, ...all.flatMap((c) => c.options.map((o) => o.door_to_door.worst ?? o.door_to_door.typical)), ...goals().flatMap((g) => [g.max_typical_minutes ?? 0, g.max_worst_case_minutes ?? 0])) * 1.04;
  return [
    goals().map((goal) => {
      const c = all.find((x) => x.destination_id === goal.id);
      const limits = [goal.max_typical_minutes != null && `${goal.max_typical_minutes} min normally`, goal.max_worst_case_minutes != null && `${goal.max_worst_case_minutes} on a bad day`, goal.max_walk_minutes != null && `${goal.max_walk_minutes} min of walking`].filter(Boolean);
      return h("section", { class: "trip", key: goal.id },
        h("h4", { tabindex: "-1" }, `${person(goal.person_id)} to ${goal.label}`, goal.arrive_by ? h("span", { class: "hint" }, ` by ${clock(goal.arrive_by)}`) : null),
        h("p", { class: "hint" }, limits.length ? `Your limits: ${limits.join(", ")}` : "You set no limits for this trip."),
        !c ? h("p", { class: "notice" }, icon("ask"), l.building.location ? "This trip has not been measured." : "This trip has not been measured, because the exact address is not known.")
          : !c.options.length ? h("p", { class: "notice" }, icon("ask"), "No route was found. That can mean the data has a gap.")
          : ways(l, goal, c, top),
        c && judged(l, goal)?.not_measured.length ? h("p", { class: "hint" }, `Not measured: ${judged(l, goal).not_measured.map((m) => (MODE[m] ?? m).toLowerCase()).join(", ")}.`) : null,
        tripForm(l, goal));
    }),
    all.length ? h("p", { class: "key hint", key: "key" }, h("i", { class: "k-span" }), "best to slowest ", h("i", { class: "k-usual" }), "usual ", h("i", { class: "k-limit" }), "your limits") : null,
    all[0]?.note ? h("p", { class: "hint", key: "note" }, all[0].note) : null,
  ];
}
