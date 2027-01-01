// The person's own answer for a fact sources leave open. It sits beside what they said and never replaces it.
import { h, icon } from "./dom.js";
import { S, post, render } from "./state.js";
import { field, inline, longDay } from "./format.js";

const FIELDS = { "rent.lease_months": ["Lease length in months", "12"], "size.area": ["Size", "640"] };
const HOW = { asked: "I asked the building or agent", in_writing: "I have it in writing", seen: "I checked it myself" };
const WHY = { disputed: "Sources disagree.", unclear: "A source gave no single number.", stale: "What was said is over a week old.", other_rent: "It was quoted with a different rent.", derived: "It was worked out, not stated.", unknown: "Nobody has said." };
const F = { error: null, at: null };

const about = (l) => S.data.disputes?.[l.id] ?? {};
/** The answer that currently holds for this field, if there is one. */
export const answered = (l, path) => { const a = about(l)[path]?.answer; return a?.active ? a : null; };

async function use(e, l, path) {
  e.preventDefault();
  const form = e.target, given = Object.fromEntries(new FormData(form)), at = `${l.id}|${path}`;
  const missing = !given.value.trim() ? ["value", "Give your answer as one number."] : !given.basis ? ["basis", "Say how you know. If you are not sure, leave this open."] : !given.learned_on ? ["learned_on", "Give the day you learned it."] : null;
  if (missing) { F.error = missing[1]; F.at = at; render(); form.elements[missing[0]].focus(); return; }
  const reply = await post("/api/resolutions", { listing_id: l.id, field: path, value: given.value, basis: given.basis, learned_on: given.learned_on, note: given.note.trim() || null }, "Your answer is used for this home. What sources said is kept.");
  F.error = reply ? null : S.error; F.at = at;
  if (reply) { form.reset(); form.closest("details").open = false; }
  render();
}
const drop = async (l, path) => { if (await post("/api/resolutions/remove", { listing_id: l.id, field: path }, "Your answer was removed. This goes by what sources say again.")) { F.error = null; render(); } };

function form(l, path, a) {
  const id = path.replace(".", "-"), [label, example] = FIELDS[path], today = S.data.now.slice(0, 10);
  return h("details", { class: "trip-add", key: `form:${path}` }, h("summary", {}, a ? "Change my answer" : `Settle the ${inline(field(path))} yourself`),
    h("form", { onsubmit: (e) => use(e, l, path), novalidate: true },
      h("p", { class: "hint" }, "Only when you are sure. A guess or a range stays a question. This affects this home only, and you can take it back."),
      h("div", { class: "grid tight" },
        h("div", { class: "q" }, h("label", { for: `settle-${id}` }, label), h("input", { id: `settle-${id}`, name: "value", type: "text", inputmode: "decimal", placeholder: example, autocomplete: "off" })),
        h("div", { class: "q" }, h("label", { for: `settle-${id}-on` }, "Day you learned it"), h("input", { id: `settle-${id}-on`, name: "learned_on", type: "date", max: today, value: today })),
        h("div", { class: "q wide" }, h("label", { for: `settle-${id}-how` }, "How you know"), h("select", { id: `settle-${id}-how`, name: "basis" }, h("option", { value: "" }, "Choose one"), Object.entries(HOW).map(([k, v]) => h("option", { key: k, value: k }, v)))),
        h("div", { class: "q wide" }, h("label", { for: `settle-${id}-note` }, "Note ", h("span", { class: "hint" }, "optional")), h("input", { id: `settle-${id}-note`, name: "note", type: "text", maxlength: 300, autocomplete: "off" }))),
      F.error && F.at === `${l.id}|${path}` ? h("p", { key: "error", class: "error", role: "alert" }, icon("warn"), F.error) : null,
      h("button", { type: "submit", class: "button", disabled: S.busy }, "Use my answer")));
}

export function settleSection(l) {
  return Object.entries(about(l)).map(([path, d]) => {
    const a = d.answer, said = d.said.length ? h("ul", { key: "said", class: "plain hint" }, d.said.map((x, i) => h("li", { key: i }, `${x.source} said ${x.text} on ${longDay(x.observed_at)}`))) : null;
    return h("div", { class: `settle${a ? a.active ? " mine" : " open" : ""}`, key: path, "data-field": path }, h("h4", {}, field(path), a?.active ? h("span", { class: "tag mine" }, "Your answer") : null),
      a ? h("p", { key: "answer", class: a.active ? null : "notice warn" }, a.active ? null : icon("ask"), a.active ? [h("b", { key: "v" }, a.says), `, ${HOW[a.basis].replace(/^I /, "you ").replace("myself", "yourself")}, ${longDay(a.learned_on)}.`] : `${a.text.replace(/\b\d{4}-\d\d-\d\d\b/g, (x) => longDay(x))}. It is a question again.`) : null,
      a?.note ? h("p", { key: "note", class: "hint" }, `Your note: ${a.note}`) : null,
      !a && d.problem ? h("p", { key: "why", class: "hint" }, WHY[d.problem]) : null,
      said,
      a ? h("button", { key: "drop", type: "button", class: "text", disabled: S.busy, onclick: () => drop(l, path) }, "Remove my answer", h("span", { class: "sr" }, ` for ${inline(field(path))}`)) : null,
      form(l, path, a));
  });
}
