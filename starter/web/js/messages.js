// Drafts to review. The person copies them out and sends them; this app has no way to.
import { h, icon } from "./dom.js";
import { S, go, href, listing, post, put, render, say } from "./state.js";
import { day, field, homeName, inline, list, longDay, source } from "./format.js";

const STATUS = { draft: "Draft", ready: "Reviewed", sent_by_user: "You sent this", discarded: "Discarded" };
const KIND = { inquiry: "Question", tour_request: "Tour request", follow_up: "Follow-up", decline: "Polite no" };
const save = (d, body, done) => put(`/api/drafts/${encodeURIComponent(d.id)}`, body, done);

export function messages(id) {
  const all = S.data.drafts, d = all.find((x) => x.id === id), on = S.data.preferences.contact.drafts_enabled;
  return h("div", { class: "page messages", key: "messages" },
    h("header", {}, h("h2", {}, "Messages"), h("p", { class: "lede" }, "Drafts for you to check, copy and send yourself. Nothing is sent from here.")),
    !S.data.can.draft.ok ? h("p", { class: "notice warn" }, icon("warn"), S.data.can.draft.why) : null,
    !on ? h("div", { class: "empty" }, h("p", {}, "Drafts are off."), h("a", { class: "button", href: href("preferences", "contact") }, "Turn on drafts")) : null,
    on && !all.length ? h("p", { class: "empty" }, "Open a home and choose Draft a question. It will ask about whatever nobody has said yet.") : null,
    all.length ? h("div", { class: "split" }, h("ul", { class: "mail-list" }, all.map((x) => h("li", { key: x.id }, h("a", { href: href("messages", x.id), "aria-current": x === d ? "true" : null },
      h("b", {}, listing(x.listing_id) ? homeName(listing(x.listing_id)) : "A home that is gone"), h("span", { class: "hint" }, `${KIND[x.kind]}, ${STATUS[x.status].toLowerCase()}`), S.data.due.includes(x.id) ? h("span", { class: "due" }, "Time to follow up") : null)))),
    d ? one(d) : h("p", { class: "empty" }, "Choose a message to review it.")) : null);
}

function one(d) {
  const l = listing(d.listing_id), sent = d.status === "sent_by_user", e = S.edits[d.id] ?? {}, subject = e.subject ?? d.subject ?? "", body = e.body ?? d.body, dirty = subject !== (d.subject ?? "") || body !== d.body;
  const moved = l && !sent ? d.facts_used.filter((f) => l.field_sources[f.field] !== f.observation_id) : [];
  const type = (k) => (ev) => { S.edits[d.id] = { ...S.edits[d.id], [k]: ev.target.value }; render(); };
  const keep = async () => { if (!dirty) return true; if (!(await save(d, { subject: subject.trim() || null, body }))) return false; delete S.edits[d.id]; return true; };
  const copy = async () => {
    if (!(await keep()) || (d.status === "draft" && !(await save(d, { status: "ready" })))) return;
    try { await navigator.clipboard.writeText(body); say("Copied. Paste it into your own email or the building's form."); } catch { document.getElementById("body").select(); say("Copying was blocked. The text is selected, so copy it by hand."); }
    render();
  };
  const status = async (s, done) => { if (await keep()) await save(d, { status: s }, done); };
  return h("article", { class: "mail", key: d.id },
    h("dl", { class: "facts" }, h("div", {}, h("dt", {}, "For"), h("dd", {}, l ? h("a", { href: href("homes", l.id) }, homeName(l)) : "This home is gone")),
      h("div", {}, h("dt", {}, "To"), h("dd", {}, d.to ? [[d.to.name, d.to.email, d.to.phone].filter(Boolean).join(", "), h("span", { class: "hint" }, " as published by the source")] : "No contact was published. Look on the listing page.")),
      h("div", {}, h("dt", {}, "Status"), h("dd", {}, STATUS[d.status], sent ? ` on ${longDay(d.marked_sent_at)}` : null, d.follow_up_on ? `. Follow up on ${longDay(d.follow_up_on)}` : null))),
    moved.length ? h("p", { class: "notice warn" }, icon("warn"), `Newer information has come in about ${moved.map((f) => inline(field(f.field))).join(", ")}. Write a new draft before you send this.`) : null,
    d.channel === "email" || d.subject ? h("div", { class: "q wide" }, h("label", { for: "subject" }, "Subject"), h("input", { id: "subject", type: "text", value: subject, readonly: sent || null, oninput: type("subject") })) : null,
    h("div", { class: "q wide" }, h("label", { for: "body" }, "Message"), h("textarea", { id: "body", rows: 14, value: body, readonly: sent || null, oninput: type("body") })),
    h("div", { class: "buttons" },
      h("button", { type: "button", class: "button primary", disabled: S.busy, onclick: copy }, "Copy message"),
      dirty ? h("button", { type: "button", class: "button", disabled: S.busy, onclick: async () => { if (await keep()) { say("Changes saved."); render(); } } }, "Save changes") : null,
      sent ? h("button", { type: "button", class: "button", disabled: S.busy, onclick: () => status("draft", "No longer marked as sent.") }, "I did not send it")
        : h("button", { type: "button", class: "button", disabled: S.busy, onclick: () => status("sent_by_user", "Marked as sent by you.") }, "I sent it myself"),
      sent && l ? h("button", { type: "button", class: "button", disabled: S.busy, onclick: async () => { const r = await post("/api/drafts", { listing_id: l.id, kind: "follow_up", follows: d.id }, "Follow-up ready to review. Nothing was sent."); if (r) go("messages", r.draft.id); } }, "Draft a follow-up") : null,
      !sent && d.status !== "discarded" ? h("button", { type: "button", class: "text", disabled: S.busy, onclick: () => status("discarded", "Draft discarded.") }, "Discard") : null,
      d.status === "discarded" ? h("button", { type: "button", class: "text", disabled: S.busy, onclick: () => status("draft", "Draft restored.") }, "Restore") : null),
    h("section", {}, h("h3", {}, "Check before you send"),
      d.asks.length ? h("p", {}, `It asks about ${list(d.asks.map((a) => inline(field(a))))}, which still ${d.asks.length === 1 ? "needs" : "need"} an answer.`) : null,
      d.facts_used.length ? [h("p", {}, "It states these facts:"), h("ul", { class: "plain" }, d.facts_used.map((f) => { const o = l?.observations.find((x) => x.id === f.observation_id); return h("li", { key: f.field }, icon("check"), ` ${field(f.field)}`, h("span", { class: "hint" }, o ? `, from ${source(o.source_id)} on ${day(o.observed_at)}` : ", source no longer listed")); }))] : h("p", { class: "hint" }, "It states no facts about the home.")));
}
