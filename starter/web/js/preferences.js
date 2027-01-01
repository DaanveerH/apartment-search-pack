// The preference interview as a form. The questions come from the interview script, so nothing here is specific to one city.
import { h, icon } from "./dom.js";
import { S, put, render } from "./state.js";
import { FEATURE, area, list, plural } from "./format.js";

const at = (doc, path) => path.split(".").reduce((d, k) => d?.[k], doc);
function set(doc, path, value) {
  const steps = path.split("."), last = steps.pop();
  steps.reduce((d, k) => d[k], doc)[last] = value;
}
const empty = (v) => v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length);
const form = () => {
  if (!S.form) {
    S.form = { doc: structuredClone(S.data.preferences), errors: {}, touched: new Set() };
    const doc = S.form.doc; // an older search that does not say means the gentler choice, so show that one as picked
    doc.budget.over_limit ??= "flag";
    doc.lease_months.strength ??= "prefer";
    doc.min_area_strength ??= "prefer";
  }
  return S.form;
};
export const unsaved = () => !!S.form?.touched.size;

/** Every question with the item it belongs to. `id` doubles as the field's address in assumptions and its element id. */
function* questions(doc) {
  for (const section of S.data.interview.sections) {
    if (section.repeat_for === "wants") continue;
    const items = section.repeat_for ? doc[section.repeat_for] : [null];
    for (const item of items) for (const q of section.questions) yield { q, section, target: item ?? doc, id: `${item ? `${section.repeat_for}.${item.id}.` : ""}${q.writes}` };
  }
}

function change(id, target, path, value) {
  const f = form();
  set(target, path, value);
  f.touched.add(id);
  delete f.errors[id];
  delete f.errors[{ "lease_months.strength": "lease_months.min", "lease_months.max": "lease_months.min", "lease_months.min": "lease_months.max", min_area_strength: "min_area" }[id]]; // one message covers both answers
  render();
}

// ---- inputs --------------------------------------------------------------------

const WIDE = new Set(["text", "place", "multi_choice", "choice", "boolean"]);
function choices(q) {
  if (q.writes === "person_id") return form().doc.people.map((p) => ({ value: p.id, label: p.label }));
  if (q.writes === "allowed_modes") return q.choices.filter((c) => S.data.city.travel_modes.includes(c.value));
  return q.choices;
}
const places = () => [...S.data.city.landmarks, ...S.data.city.neighborhoods];
/** The script leaves these optional because an assistant can fill them in. On a form the person can see, they need an answer. */
const NEEDED = new Set(["label", "person_id"]);
const required = (q) => q.required || NEEDED.has(q.writes);
const kind = (q) => (q.writes === "person_id" ? "choice" : q.answer);
const same = (a, b) => a && b && a.lat === b.lat && a.lng === b.lng;

function input(q, id, value, put_) {
  const common = { id, "aria-describedby": [q.help && `${id}-help`, form().errors[id] && `${id}-error`].filter(Boolean).join(" ") || null, "aria-invalid": form().errors[id] ? "true" : null, required: required(q) || null };
  const number = (v) => (v.trim() === "" ? null : Number(v));
  if (q.answer === "money" || q.answer === "integer") return h("input", { ...common, type: "number", min: 0, step: q.answer === "integer" ? 1 : "any", inputmode: "numeric", value: value ?? "", oninput: (e) => put_(number(e.target.value)) });
  if (q.answer === "date") return h("input", { ...common, type: "date", value: value ?? "", oninput: (e) => put_(e.target.value || null) });
  if (q.answer === "clock") return h("input", { ...common, type: "time", value: value ?? "", oninput: (e) => put_(e.target.value.slice(0, 5) || null) });
  if (q.answer === "place") {
    const known = places().findIndex((p) => same(p.location, value));
    return h("div", { class: "place" },
      h("select", { ...common, value: known >= 0 ? String(known) : value ? "own" : "", onchange: (e) => put_(/^\d+$/.test(e.target.value) ? { ...places()[+e.target.value].location } : value ? { ...value } : { ...S.data.city.center }) },
        h("option", { value: "", disabled: true }, "Choose a place"), places().map((p, i) => h("option", { key: i, value: String(i) }, p.name)), h("option", { value: "own" }, "Exact coordinates")),
      value && known < 0 ? ["lat", "lng"].map((k) => h("label", { key: k, class: "mini" }, k === "lat" ? "Latitude" : "Longitude", h("input", { type: "number", step: "any", value: value[k] ?? "", oninput: (e) => put_({ ...value, [k]: number(e.target.value) }) }))) : null);
  }
  return h("input", { ...common, type: "text", maxlength: 120, value: value ?? "", oninput: (e) => put_(e.target.value || null) });
}

function question({ q, id, target }) {
  const value = at(target, q.writes), error = form().errors[id], put_ = (v) => change(id, target, q.writes, v);
  const extra = [q.help ? h("p", { key: "h", class: "hint", id: `${id}-help` }, q.help) : null, error ? h("p", { key: "e", class: "error", id: `${id}-error` }, icon("warn"), error) : null];
  const optional = required(q) ? null : h("span", { class: "hint" }, " optional");
  if (["choice", "boolean", "multi_choice"].includes(kind(q))) {
    const many = q.answer === "multi_choice", options = q.answer === "boolean" ? [{ value: true, label: "Yes" }, { value: false, label: "No" }] : choices(q);
    return h("fieldset", { key: id, id, tabindex: "-1", class: "q wide", "aria-describedby": [q.help && `${id}-help`, error && `${id}-error`].filter(Boolean).join(" ") || null }, h("legend", {}, q.prompt), extra,
      h("div", { class: "chips" }, options.map((c) => {
        const on = many ? (value ?? []).includes(c.value) : value === c.value;
        return h("label", { key: String(c.value), class: `chip${on ? " on" : ""}` }, h("input", { class: "sr", type: many ? "checkbox" : "radio", name: id, checked: on,
          onchange: () => put_(many ? (on ? value.filter((v) => v !== c.value) : [...(value ?? []), c.value]) : c.value) }), on ? icon("check") : null, c.label);
      })));
  }
  return h("div", { key: id, class: `q${WIDE.has(q.answer) ? " wide" : ""}` }, h("label", { for: id }, q.prompt, optional), extra, input(q, id, value, put_));
}

// ---- the parts that repeat --------------------------------------------------------

const newId = (base, items) => { const taken = new Set(items.map((x) => x.id)); let n = items.length + 1; while (taken.has(`${base}-${n}`)) n += 1; return `${base}-${n}`; };
const BLANK = {
  people: (doc) => ({ id: newId("person", doc.people), label: "" }),
  destinations: (doc) => ({ id: newId("place", doc.destinations), label: "", person_id: doc.people[0].id, location: null, arrive_by: null, days: ["mon", "tue", "wed", "thu", "fri"], strength: "must", max_typical_minutes: null,
    max_worst_case_minutes: null, allowed_modes: ["walk"], allow_mixed: false, max_transfers: null, max_walk_minutes: null }),
};
const NOUN = { people: "person", destinations: "place" };

function repeated(section) {
  const f = form(), key = section.repeat_for, items = f.doc[key];
  const remove = (item) => {
    f.doc[key] = items.filter((x) => x !== item);
    if (key === "people") f.doc.destinations = f.doc.destinations.filter((g) => g.person_id !== item.id);
    f.touched.add(key); render();
  };
  return [items.map((item) => h("div", { class: "item", key: item.id },
    h("div", { class: "item-head" }, h("h4", {}, item.label || `New ${NOUN[key]}`),
      key === "people" && items.length === 1 ? null : h("button", { type: "button", class: "text", onclick: () => remove(item) }, "Remove", h("span", { class: "sr" }, ` ${item.label || `new ${NOUN[key]}`}`))),
    h("div", { class: "grid" }, section.questions.map((q) => question({ q, target: item, id: `${key}.${item.id}.${q.writes}` }))))),
  h("button", { key: "add", type: "button", class: "button", onclick: () => { items.push(BLANK[key](f.doc)); f.touched.add(key); render(); } }, icon("plus"), `Add a ${NOUN[key]}`)];
}

/** One row per feature reads better than asking "what matters?" ten times. It writes the same `wants` list. */
const USUAL = { outdoor: ["private"], laundry: ["in_unit"], view: ["yes"], elevator: ["yes"], step_free: ["yes"], pets: ["allowed", "limited"], furnished: ["yes"], cooling: ["central", "unit"], dishwasher: ["yes"], parking: ["included", "available"] };
function wants() {
  const f = form(), doc = f.doc;
  const edit = (feature, next) => { doc.wants = [...doc.wants.filter((w) => w.feature !== feature), ...(next ? [next] : [])]; f.touched.add("wants"); render(); };
  return h("div", { class: "wants" }, Object.entries(FEATURE).map(([k, [name, words]]) => {
    const w = doc.wants.find((x) => x.feature === k), yesNo = Object.keys(words).length === 2;
    return h("fieldset", { key: k, class: "want" }, h("legend", {}, name),
      h("div", { class: "segments" }, [[null, "Any"], ["prefer", "Nice"], ["must", "Must"]].map(([s, label]) => h("label", { key: label, class: (w?.strength ?? null) === s ? "on" : null },
        h("input", { type: "radio", class: "sr", name: `want-${k}`, checked: (w?.strength ?? null) === s, onchange: () => edit(k, s && { feature: k, accept: w?.accept ?? USUAL[k], strength: s }) }), label))),
      w && !yesNo ? h("div", { class: "chips small" }, h("span", { class: "hint" }, "Counts:"), Object.entries(words).filter(([v]) => !["none", "not_allowed"].includes(v) || w.accept.includes(v)).map(([v, label]) => {
        const on = w.accept.includes(v);
        return h("label", { key: v, class: `chip${on ? " on" : ""}` }, h("input", { type: "checkbox", class: "sr", checked: on, disabled: on && w.accept.length === 1,
          onchange: () => edit(k, { ...w, accept: on ? w.accept.filter((x) => x !== v) : [...w.accept, v] }) }), on ? icon("check") : null, label);
      })) : null);
  }));
}

// ---- saving ----------------------------------------------------------------------

function check(doc) {
  const errors = {};
  for (const { q, id, target } of questions(doc)) {
    const v = at(target, q.writes);
    if (required(q) && empty(v)) errors[id] = "This needs an answer.";
    else if (typeof v === "number" && (v < 0 || !Number.isFinite(v))) errors[id] = "Use a number that is zero or more.";
    else if (q.answer === "integer" && v != null && !Number.isInteger(v)) errors[id] = "Use a whole number.";
    else if (q.answer === "place" && v && [v.lat, v.lng].some((x) => typeof x !== "number")) errors[id] = "Give both numbers.";
  }
  const order = (low, high, id, text) => { if (low != null && high != null && low > high && !errors[id]) errors[id] = text; };
  order(doc.budget.comfort_max, doc.budget.hard_max, "budget.comfort_max", "This is above the most you would pay.");
  order(doc.move_in.earliest, doc.move_in.latest, "move_in.latest", "This is before the earliest date.");
  order(doc.bedrooms.min, doc.bedrooms.max, "bedrooms.max", "This is below the fewest bedrooms.");
  for (const k of ["min", "max"]) if (doc.lease_months[k] === 0) errors[`lease_months.${k}`] = "Use one month or more, or leave it empty.";
  order(doc.lease_months.min, doc.lease_months.max, "lease_months.max", "This is below the shortest lease.");
  if (doc.lease_months.strength === "must" && doc.lease_months.min == null && doc.lease_months.max == null) errors["lease_months.min"] ??= "Give a shortest or a longest lease to make it firm.";
  if (doc.min_area_strength === "must" && !doc.min_area) errors.min_area ??= "Give a size to make it firm.";
  for (const g of doc.destinations) order(g.max_typical_minutes, g.max_worst_case_minutes, `destinations.${g.id}.max_worst_case_minutes`, "A bad day cannot be shorter than a normal one.");
  const liked = new Set([...doc.areas.prefer, ...doc.areas.only]);
  for (const k of ["avoid", "exclude"]) if (doc.areas[k].some((x) => liked.has(x))) errors[`areas.${k}`] = "An area cannot be both wanted and unwanted.";
  return errors;
}

/** Skipped answers are recorded in words, so nobody mistakes a blank for a decision. */
function assumptions(f) {
  const asked = new Map([...questions(f.doc)].map((x) => [x.id, x]));
  const kept = f.doc.assumptions.filter((a) => !f.touched.has(a.field) && !(asked.has(a.field) && empty(at(asked.get(a.field).target, asked.get(a.field).q.writes))));
  const skipped = [...asked.values()].filter(({ q, target }) => q.if_skipped && empty(at(target, q.writes))).map(({ q, id }) => ({ field: id, note: q.if_skipped }));
  return [...kept, ...skipped];
}

async function save(e) {
  e.preventDefault();
  const f = form();
  f.errors = check(f.doc);
  const first = Object.keys(f.errors)[0];
  if (first) { render(); document.getElementById(first)?.focus(); return; }
  f.doc.bedrooms.min ??= 0; // leaving it out means a studio is fine
  if (await put("/api/preferences", { ...f.doc, assumptions: assumptions(f) }, "Saved. Every home was measured again.")) { S.form = null; render(); }
}

export function preferences() {
  const f = form(), wrong = Object.keys(f.errors).length;
  const sections = S.data.interview.sections;
  return h("div", { class: "page prefs", key: "prefs" },
    h("header", {}, h("h2", {}, "What are you looking for?"), h("p", { class: "lede" }, "Firm limits rule a home out. Homes over your rent limits are only marked, and lease length and size only move the score, unless you choose otherwise. Everything else moves the score. These answers stay on this computer.")),
    h("nav", { class: "jump", "aria-label": "Sections" }, sections.map((s) => h("a", { key: s.id, href: `#/preferences/${s.id}` }, s.title))),
    h("form", { novalidate: true, onsubmit: save },
      sections.map((s) => h("section", { key: s.id, id: `section-${s.id}`, "aria-labelledby": `title-${s.id}` }, h("h3", { id: `title-${s.id}`, tabindex: "-1" }, s.title),
        s.repeat_for === "wants" ? wants() : s.repeat_for ? repeated(s) : h("div", { class: "grid" }, s.questions.map((q) => question({ q, target: f.doc, id: q.writes }))))),
      f.doc.assumptions.length ? h("section", { key: "assumed" }, h("h3", {}, "Assumed for you"), h("ul", { class: "plain" }, f.doc.assumptions.map((a) => h("li", { key: a.field }, icon("info"), " ", a.note)))) : null,
      S.problems.length ? h("div", { class: "notice warn", role: "alert", key: "problems" }, icon("warn"), h("ul", { class: "plain" }, S.problems.slice(0, 5).map((p) => h("li", { key: p }, p)))) : null,
      h("div", { class: "save-bar" }, h("button", { type: "submit", class: "button primary", disabled: S.busy || !unsaved() }, "Save answers"),
        unsaved() ? h("button", { type: "button", class: "button", onclick: () => { S.form = null; S.problems = []; render(); } }, "Undo changes") : null,
        h("span", { class: wrong ? "error" : "hint" }, wrong ? `${plural(wrong, "answer")} to fix` : unsaved() ? "Not saved yet" : "All saved"))));
}
