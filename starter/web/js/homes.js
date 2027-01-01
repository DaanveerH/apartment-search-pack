// The list of homes and the page about one of them.
import { h, icon, link } from "./dom.js";
import { S, entry, go, goals, href, listing, mark, person, post, put, render, say } from "./state.js";
import { FEATURE, INTEREST, VERDICT, area, beds, day, field, gate, gateNote, homeName, hood, inline, longDay, moment, money, plural, source } from "./format.js";
import { bestTrip, slow, tripSection } from "./trips.js";
import { mapPanel } from "./map.js";
import { addHomes } from "./add.js";
import { answered, settleSection } from "./settle.js";

const KEPT = ["interested", "favorite", "visiting"];
const interest = (l) => S.data.decisions[l.id]?.interest ?? "none";
const FILTERS = {
  look: ["Worth a look", (l) => interest(l) !== "passed" && entry(l.id)?.verdict !== "miss"],
  kept: ["Saved", (l) => KEPT.includes(interest(l))],
  all: ["All", () => true],
};
const ranked = () => S.data.shortlist
  ? [...S.data.shortlist.entries].sort((a, b) => a.rank - b.rank).map((e) => listing(e.listing_id)).filter(Boolean)
  : S.data.listings;

export function verdict(e) {
  if (!e) return null;
  const [mark, word] = VERDICT[e.verdict];
  const open = e.gates.filter((g) => g.result === null).map((g) => inline(gate(g.key)));
  const bad = e.gates.filter((g) => g.result === false).map((g) => inline(gate(g.key)));
  const why = e.verdict === "miss" ? bad : open;
  const sure = e.verdict === "fit" && S.data.provisional[e.listing_id] ? `${word}, provisionally` : word;
  return h("span", { class: `verdict ${e.verdict}` }, icon(mark), h("span", {}, h("b", {}, sure), why.length ? `: ${why.slice(0, 2).join(", ")}${why.length > 2 ? ` and ${why.length - 2} more` : ""}` : null));
}
const cost = (l) => entry(l.id)?.monthly_cost ?? null;
const feesNote = (l) => {
  const b = S.data.preferences.budget;
  if (l.rent.gross == null && l.rent.net_effective == null) return "Rent not published";
  if (cost(l) == null) return "listed rent";
  return `a month${b.include_required_fees ? (l.rent.required_fees == null ? ", fees unknown" : l.rent.required_fees ? " with fees" : ", no fees") : ""}`;
};

/** How long since this home was last seen. An old one says so in words and with a mark, not by colour. */
function seen(l) {
  const f = S.data.freshness?.[l.id];
  return f ? h("p", { class: `seen${f.stale ? " stale" : ""}` }, f.stale ? icon("warn") : null, h("span", {}, f.text, f.stale ? h("b", {}, ". May be gone") : null)) : null;
}

const METHOD = { documented_api: "from its published feed", user_export: "from a file you exported", manual_entry: "typed in by you", derived: "worked out from other facts" };
/** Where one shown fact came from, and when. */
function from(l, k) {
  const f = S.data.facts?.[l.id]?.[k];
  if (!f) return null;
  const how = /\byou\b/i.test(f.source) ? null : METHOD[f.method] ?? f.method?.replaceAll("_", " "); // "Files you exported" already says how
  return h("span", { class: "from" }, [f.source, how, f.observed_at && day(f.observed_at)].filter(Boolean).join(", "),
    f.url ? [" ", link(f.url, {}, "See it", h("span", { class: "sr" }, `: ${field(k).toLowerCase()} (opens a website in a new tab)`))] : null);
}

function row(l, chosen) {
  const e = entry(l.id), m = interest(l), price = cost(l) ?? l.rent.gross;
  return h("li", { key: l.id, class: `row${chosen ? " chosen" : ""}${e?.verdict === "miss" || m === "passed" ? " out" : ""}` },
    h("div", { class: "row-top" },
      h("h3", {}, h("a", { href: href("homes", l.id), "aria-current": chosen ? "true" : null }, homeName(l))),
      h("span", { class: "price" }, price == null ? "" : money(price))),
    h("p", { class: "row-sub" }, h("span", {}, [hood(l.building.neighborhood_id), beds(l.size.bedrooms), answered(l, "size.area") ? `${answered(l, "size.area").says} (your answer)` : area(l.size.area)].filter(Boolean).join(", ")), h("span", {}, feesNote(l))),
    h("p", { class: "row-trips" }, goals().map((g) => {
      const t = bestTrip(l, g);
      return h("span", { key: g.id }, h("span", { class: "hint" }, `${person(g.person_id)} `), t ? [h("b", {}, `${t.option.door_to_door.typical} min`), h("span", { class: "hint" }, `, ${slow(t.option)}`)] : h("span", { class: "hint" }, "not measured"));
    })),
    h("p", { class: "row-foot" }, verdict(e), e?.over_limits ? h("span", { class: "tag over" }, icon("warn"), "Over your limit") : null, m !== "none" ? h("span", { class: "tag" }, INTEREST[m]) : null),
    seen(l));
}

function changesList() {
  if (!S.data.changes.length) return null;
  return h("details", { class: "changes", key: "changes" }, h("summary", {}, `What changed (${S.data.changes.length})`),
    h("ul", {}, S.data.changes.map((c) => h("li", { key: c.id }, h("span", { class: "hint" }, `${day(c.at)} `), c.listing_id && listing(c.listing_id) ? h("a", { href: href("homes", c.listing_id) }, c.text) : c.text))));
}

export function homes(id) {
  const all = ranked(), chosen = id ? listing(id) : null;
  const shown = all.filter((l) => FILTERS[S.filter][1](l) || l === chosen), saved = Object.keys(S.data.provisional).length;
  return h("div", { class: `homes${chosen ? " has-home" : ""}`, key: "homes" },
    h("section", { class: "list", "aria-label": "Homes", key: "list" },
      h("div", { class: "list-head" },
        h("h2", {}, "Homes"),
        h("fieldset", { class: "segments" }, h("legend", { class: "sr" }, "Show"), Object.entries(FILTERS).map(([k, [name, test]]) => h("label", { key: k, class: S.filter === k ? "on" : null },
          h("input", { type: "radio", class: "sr", name: "filter", checked: S.filter === k, onchange: () => { S.filter = k; render(); } }), `${name} `, h("span", { class: "n" }, all.filter(test).length))))),
      S.data.shortlist ? null : h("p", { class: "notice", key: "norank" }, icon("warn"), `These homes are not ranked. ${S.data.can.shortlist.why}`),
      saved ? h("p", { class: "notice", key: "saved" }, icon("info"), `${saved === all.length ? "Every home here is" : `${saved} of ${plural(all.length, "home")} are`} known only from files you saved. Treat the results as provisional until you check the listings.`) : null,
      shown.length ? h("ol", { class: "rows", key: "rows" }, shown.map((l) => row(l, l === chosen)))
        : h("p", { class: "empty", key: "none" }, S.filter === "kept" ? "Homes you mark as interested, favorite or visiting appear here." : all.length ? "Nothing passes your limits right now. Look under All to see what ruled each home out." : "No homes yet. Add some below."),
      changesList(), addHomes()),
    mapPanel(chosen),
    chosen ? detail(chosen) : h("section", { class: "detail blank", key: "blank" }, h("p", {}, id ? "That home is no longer in this search." : "Choose a home to see how it measures up, how each trip works and what still needs asking.")));
}

// ---- one home ----------------------------------------------------------------

const facts = (l) => [
  ["rent.gross", money(l.rent.gross)], ["rent.net_effective", money(l.rent.net_effective)], ["rent.concession", l.rent.concession], ["rent.required_fees", l.rent.required_fees === 0 ? "None" : money(l.rent.required_fees)],
  ["rent.lease_months", l.rent.lease_months && plural(l.rent.lease_months, "month")], ["rent.lease_note", l.rent.lease_note], ["available_from", l.available_from && (l.available_from === "now" ? "Now" : longDay(l.available_from))],
  ["size.bedrooms", beds(l.size.bedrooms)], ["size.bathrooms", l.size.bathrooms], ["size.area", area(l.size.area)], ["size.area_note", l.size.area_note], ["floor", l.floor === 0 ? "Ground" : l.floor],
  ...Object.entries(FEATURE).map(([k, [, words]]) => [`features.${k}`, l.features[k] && (words[l.features[k]] + (l.feature_details?.[k] ? ` (${l.feature_details[k]})` : ""))]),
];

function gates(e) {
  const line = (g, mark) => h("li", { key: g.key }, icon(mark), h("span", {}, h("b", {}, gate(g.key)), ` ${gateNote(g)}`, g.answered_by ? h("span", { class: "tag mine" }, "Your answer") : null));
  const met = e.gates.filter((g) => g.result === true);
  const groups = [[false, "x", "no", "Does not meet"], [null, "ask", "ask", "Still to find out"]];
  return [groups.map(([result, mark, tone, title]) => {
    const some = e.gates.filter((g) => g.result === result);
    return some.length ? h("div", { key: title, class: `gates ${tone}` }, h("h4", {}, title), h("ul", {}, some.map((g) => line(g, mark)))) : null;
  }), met.length ? h("details", { key: "met", class: "gates good" }, h("summary", {}, `Meets ${met.length === e.gates.length ? "all " : ""}${plural(met.length, "limit")}`), h("ul", {}, met.map((g) => line(g, "check")))) : null];
}

const markRow = (l) => h("fieldset", { class: "marks" }, h("legend", {}, "Your mark"), h("div", { class: "segments" }, Object.entries(INTEREST).map(([k, name]) =>
  h("label", { key: k, class: interest(l) === k ? "on" : null }, h("input", { type: "radio", class: "sr", name: "mark", checked: interest(l) === k,
    onchange: () => mark(l.id, { interest: k }, k === "none" ? "Mark removed." : `${homeName(l)} marked ${name.toLowerCase()}.`) }), k === "none" ? "None" : name))));

async function startDraft(l, kind, follows) {
  const reply = await post("/api/drafts", { listing_id: l.id, kind, ...(follows ? { follows } : {}) }, "Draft ready to review. Nothing was sent.");
  if (reply) go("messages", reply.draft.id);
}

function messages(l) {
  const on = S.data.preferences.contact.drafts_enabled, mine = S.data.drafts.filter((d) => d.listing_id === l.id);
  if (!S.data.can.draft.ok) return h("p", { class: "notice" }, icon("warn"), S.data.can.draft.why);
  if (!on) return h("div", {}, h("p", {}, "Drafts are off. Turn them on to get a message that asks about whatever is still unknown. You review it and send it yourself."),
    h("a", { class: "button", href: href("preferences", "contact") }, "Turn on drafts"));
  return h("div", {}, mine.length ? h("ul", { class: "plain" }, mine.map((d) => h("li", { key: d.id }, h("a", { href: href("messages", d.id) }, d.subject || "Message"), h("span", { class: "hint" }, ` ${d.status === "sent_by_user" ? "you sent this" : d.status}`)))) : null,
    h("div", { class: "buttons" }, h("button", { type: "button", class: "button primary", disabled: S.busy, onclick: () => startDraft(l, "inquiry") }, "Draft a question"),
      h("button", { type: "button", class: "button", disabled: S.busy, onclick: () => startDraft(l, "tour_request") }, "Draft a tour request")),
    h("p", { class: "hint" }, "Nothing is ever sent from here."));
}

function detail(l) {
  const e = entry(l.id), price = cost(l) ?? l.rent.gross, noteKey = `note:${l.id}`, saved = S.data.decisions[l.id]?.note ?? "", note = S.edits[noteKey] ?? saved;
  const beside = S.data.listings.filter((x) => x.building.id === l.building.id && x !== l);
  const known = facts(l).filter(([k, v]) => v != null && !answered(l, k)), unknown = facts(l).filter(([k, v]) => v == null && !answered(l, k) && !k.endsWith("_note") && !(k === "rent.lease_months" && l.rent.lease_note) && !(k === "size.area" && l.size.area_note));
  return h("article", { class: "detail", key: l.id, "aria-labelledby": "home-name" },
    h("a", { class: "back", href: href("homes") }, icon("left"), "All homes"),
    h("header", {}, h("div", {}, h("h2", { id: "home-name", tabindex: "-1" }, homeName(l)), h("p", { class: "hint" }, [l.building.address, hood(l.building.neighborhood_id)].filter(Boolean).join(", ")), seen(l)),
      h("p", { class: "big" }, price == null ? null : h("b", {}, money(price)), h("span", { class: "hint" }, feesNote(l)))),
    S.data.provisional[l.id] ? h("p", { key: "provisional", class: "notice" }, icon("info"), S.data.provisional[l.id].text) : null,
    e?.over_limits ? h("div", { key: "over", class: "notice warn" }, icon("warn"), h("div", {}, h("b", {}, "Over your limit. "), "It stays in the list because you mark these homes instead of ruling them out.",
      h("ul", { class: "plain" }, e.over_limits.map((x) => h("li", { key: x.key }, h("b", {}, gate(x.key)), ` ${gateNote(x)}`))), h("a", { href: href("preferences", "budget") }, "Change this"))) : null,
    l.flags.map((f, i) => h("p", { key: `f${i}`, class: `notice ${f.level}` }, icon(f.level === "warn" ? "warn" : "info"), f.text)),
    l.conflicts.map((c, i) => h("p", { key: `c${i}`, class: "notice warn" }, icon("warn"), h("span", {}, h("b", {}, `Sources disagree on ${field(c.field).toLowerCase()}. `), c.note))),
    beside.length ? h("p", { key: "beside", class: "hint" }, "Also in this building: ", beside.map((x, i) => [i ? ", " : "", h("a", { key: x.id, href: href("homes", x.id) }, x.unit || "unit not known")])) : null,
    markRow(l),
    e ? h("section", { key: "fit" }, h("h3", {}, "Against your limits"), gates(e)) : null,
    h("section", { key: "trips" }, h("h3", {}, "Trips"), tripSection(l)),
    h("section", { key: "msg" }, h("h3", {}, "Ask about it"), messages(l)),
    h("section", { key: "note" }, h("h3", {}, h("label", { for: "note" }, "Your note")), h("textarea", { id: "note", rows: 3, maxlength: 2000, value: note, oninput: (ev) => { S.edits[noteKey] = ev.target.value; render(); } }),
      note !== saved ? h("button", { type: "button", class: "button", disabled: S.busy, onclick: async () => { if (await mark(l.id, { note }, "Note saved.")) { delete S.edits[noteKey]; render(); } } }, "Save note") : null),
    h("section", { key: "facts" }, h("h3", {}, "What is known"),
      h("dl", { class: "facts" }, known.map(([k, v]) => h("div", { key: k }, h("dt", {}, field(k)), h("dd", {}, v, from(l, k))))),
      unknown.length ? h("p", { class: "hint" }, `Nobody has said: ${unknown.map(([k]) => field(k).toLowerCase()).join(", ")}.`) : null),
    h("section", { key: "settle" }, h("h3", {}, "Lease length and size"), settleSection(l)),
    e ? h("details", { key: "score" }, h("summary", {}, `Score ${e.score} of 100`), h("ul", { class: "score" }, e.score_parts.map((p) => h("li", { key: p.key }, h("span", {}, p.label), h("span", { class: "num" }, `${Math.round(p.points)} of ${Math.round(p.max)}`),
      h("span", { class: "bar", "aria-hidden": "true" }, h("i", { style: { width: `${p.max ? Math.max(0, p.points / p.max) * 100 : 0}%` } })), h("span", { class: "hint" }, p.note))))) : null,
    h("details", { key: "src" }, h("summary", {}, `Where this comes from (${l.observations.length})`),
      h("ul", { class: "plain" }, l.observations.map((o) => h("li", { key: o.id }, h("b", {}, source(o.source_id)), h("span", { class: "hint" }, ` read ${moment(o.observed_at)}, ${plural(Object.keys(o.claims).length, "fact")}`), o.note ? h("span", { class: "hint" }, `. ${o.note}`) : null))),
      l.price_history.length > 1 ? h("p", { class: "hint" }, `Listed rent over time: ${l.price_history.map((p) => `${money(p.gross)} on ${day(p.at)}`).join(", ")}.`) : null,
      h("p", { class: "hint" }, `First seen here ${longDay(l.first_seen_at)}. It may have been on the market earlier.`),
      l.links.map((x) => link(x.url, { key: x.url, class: "out-link" }, x.label, icon("out"), h("span", { class: "sr" }, " (opens a website in a new tab)")))));
}
