// Homes the person types in, or reads from a file they exported. Nothing is looked up online.
import { h, icon } from "./dom.js";
import { S, go, post, render } from "./state.js";
import { field, plural } from "./format.js";

const FIELDS = [["building.address", "Address", "text", true], ["building.name", "Building name", "text"], ["unit", "Unit", "text"], ["rent.gross", "Listed rent a month", "number"], ["size.bedrooms", "Bedrooms", "number"],
  ["size.area", "Size", "words"], ["rent.lease_months", "Lease length in months", "words"], ["available_from", "Free from", "date"], ["url", "Link to the listing", "url"]];
const A = { result: null, preview: null, asked: 0, trips: null };

async function typed(e) {
  e.preventDefault();
  const form = e.target;
  if (!form.reportValidity()) return;
  const home = Object.fromEntries([...new FormData(form)].filter(([, v]) => v.trim() !== ""));
  const reply = await post("/api/imports", { home });
  if (!reply) return;
  form.reset();
  const [id] = reply.result.added;
  A.result = { text: id ? "Home added. Its trips have not been measured." : "That home was already here, so its facts were updated.", skipped: reply.result.skipped };
  id ? go("homes", id) : render();
}
const skippedList = (items) => (items.length ? h("ul", { class: "plain hint" }, items.slice(0, 8).map((x, i) => h("li", { key: i }, x)), items.length > 8 ? h("li", { key: "rest" }, `and ${items.length - 8} more`) : null) : null);

// ---- a file of homes: choose it, see what it says, then add it ----------------

/** Ask what the file would do. Nothing is saved. A later question always wins over an earlier one. */
async function preview() {
  const p = A.preview, asked = ++A.asked;
  p.error = null;
  p.waiting = true;
  const reply = await post("/api/imports", { ...p.file, preview: true, ...(p.mapping ? { mapping: p.mapping } : {}) });
  if (A.preview !== p || asked !== A.asked) return;
  p.waiting = false;
  if (reply) p.found = reply.preview;
  else p.error = [S.error, ...S.problems].join(" ");
  render();
}
async function choose(e) {
  e.preventDefault();
  const form = e.target, picked = form.elements.file.files[0];
  if (!form.reportValidity()) return;
  A.result = null;
  A.preview = { file: { name: picked.name, text: await picked.text(), exported_at: form.elements.exported.value }, mapping: null, found: null, error: null, waiting: false };
  await preview();
  if (A.preview?.found) document.getElementById("preview-title")?.focus();
}
function remap(heading, value) {
  const p = A.preview;
  p.mapping = { ...Object.fromEntries(p.found.columns.map((c) => [c.heading, p.mapping && c.heading in p.mapping ? p.mapping[c.heading] : c.field])), [heading]: value || null };
  preview();
}
async function addFile() {
  const p = A.preview;
  const reply = await post("/api/imports", { ...p.file, ...(p.mapping ? { mapping: p.mapping } : {}) });
  if (!reply) { p.error = [S.error, ...S.problems].join(" "); return render(); }
  A.preview = null;
  A.result = { text: `${plural(reply.result.read, "home")} read, ${reply.result.added.length} new.`, skipped: reply.result.skipped };
  render();
  document.getElementById("add-result")?.focus();
}
const cancel = () => { A.preview = null; render(); document.getElementById("add-file")?.focus(); };

function previewPanel() {
  const p = A.preview, found = p.found, ready = found && !p.error && !p.waiting && !S.busy;
  const label = !found ? "Add homes" : found.new ? `Add ${plural(found.new, "home")}` : found.known ? `Update ${plural(found.known, "home")} already here` : "Nothing to add";
  return h("div", { class: "preview", key: "preview" },
    h("h4", { id: "preview-title", tabindex: "-1" }, `Check ${p.file.name}`),
    found ? [
      h("p", { key: "sum", role: "status" }, `${plural(found.read, "home")} read: ${found.new} new, ${found.known} already here. Nothing is saved yet.`),
      found.skipped.length ? h("div", { key: "skipped" }, h("p", { class: "hint" }, "Could not be read:"), skippedList(found.skipped)) : null,
      h("fieldset", { key: "columns", class: "columns" }, h("legend", {}, "What each column holds"), found.columns.map((c, i) => {
        const value = p.mapping && c.heading in p.mapping ? p.mapping[c.heading] : c.field;
        return h("div", { key: c.heading, class: "column" }, h("label", { for: `col-${i}` }, c.heading),
          h("select", { id: `col-${i}`, value: value ?? "", onchange: (e) => remap(c.heading, e.target.value) },
            h("option", { value: "" }, "Ignore this column"), found.fields.map((x) => h("option", { key: x, value: x }, field(x)))));
      })),
    ] : h("p", { key: "reading", class: "hint" }, p.error ? "" : "Reading the file."),
    p.error ? h("p", { key: "error", class: "error", role: "alert" }, icon("warn"), p.error) : null,
    h("div", { key: "buttons", class: "buttons" },
      h("button", { type: "button", class: "button primary", disabled: !ready || !(found.new || found.known), onclick: addFile }, label),
      h("button", { type: "button", class: "button", onclick: cancel }, "Choose another file")));
}

// ---- a file of trips ----------------------------------------------------------

async function tripFile(e) {
  e.preventDefault();
  const form = e.target, picked = form.elements.trips.files[0];
  if (!form.reportValidity()) return;
  const reply = await post("/api/trips", { name: picked.name, text: await picked.text() });
  if (reply) {
    form.reset();
    const r = reply.result;
    A.trips = { ok: true, text: `${plural(r.read, "trip")} read, ${r.added.length} saved.`, skipped: r.skipped };
  } else A.trips = { ok: false, text: S.error, skipped: S.problems };
  render();
}
const tripFiles = () => h("form", { key: "trips", onsubmit: tripFile, novalidate: true }, h("h4", {}, "Read a file of trips"),
  h("p", { class: "hint" }, "For trips you looked up yourself. A .csv or .json file with one trip to a row."),
  h("details", { class: "help" }, h("summary", {}, "Which columns a .csv needs"), h("dl", { class: "facts" }, [
    ["building", "The home's building, as it is written here"], ["destination", "The place you travel to, as named under Preferences"],
    ["legs", "Each part in order with its minutes last, such as walk 4 > subway 2 21 > walk 3"], ["waits", "Minutes of waiting"],
    ["slowest", "Door to door on a bad day. Leave empty if unknown"], ["slowest_basis", "observed_range, missed_connection, frequency or assumed_buffer. Needed with slowest"],
    ["evidence", "estimated, scheduled or measured"], ["looked_up_on", "The day you looked it up, as 2030-01-31"],
  ].map(([k, words]) => h("div", { key: k }, h("dt", {}, k), h("dd", {}, words))))),
  h("div", { class: "q" }, h("label", { for: "add-trips" }, "File of trips"), h("input", { id: "add-trips", name: "trips", type: "file", accept: ".csv,.json", required: true })),
  h("button", { type: "submit", class: "button", disabled: S.busy }, "Read trips"),
  A.trips ? h("div", { class: `notice${A.trips.ok ? "" : " warn"}`, role: "status" }, icon(A.trips.ok ? "info" : "warn"), h("div", {}, A.trips.text, skippedList(A.trips.skipped))) : null);

export function addHomes() {
  const can = S.data.can.import;
  return h("details", { class: "add", key: "add" }, h("summary", {}, "Add homes"),
    !can.ok ? h("p", { class: "notice" }, icon("warn"), can.why) : [
      A.result ? h("div", { class: "notice", key: "result", id: "add-result", tabindex: "-1", role: "status" }, icon("info"), h("div", {}, A.result.text, skippedList(A.result.skipped))) : null,
      h("form", { key: "typed", onsubmit: typed, novalidate: true }, h("h4", {}, "Type one in"), h("p", { class: "hint" }, "Leave out anything the listing does not say. If it gives a range, such as 12 to 18 months or about 650, write it that way."),
        h("div", { class: "grid tight" }, FIELDS.map(([name, label, type, required]) => h("div", { key: name, class: `q${["text", "url"].includes(type) && name !== "unit" ? " wide" : ""}` }, h("label", { for: `add-${name}` }, label, required ? null : h("span", { class: "hint" }, " optional")),
          h("input", { id: `add-${name}`, name, type: type === "words" ? "text" : type, required: required || null, min: type === "number" ? 0 : null, step: type === "number" ? "any" : null, pattern: type === "url" ? "https://.*" : null, title: type === "url" ? "An address starting with https://" : null })))),
        h("button", { type: "submit", class: "button", disabled: S.busy }, "Add home")),
      A.preview ? previewPanel() : h("form", { key: "file", onsubmit: choose, novalidate: true }, h("h4", {}, "Read a file you exported"), h("p", { class: "hint" }, "A .csv or .json file with one home to a row. It is read on this computer, and you see what it says before anything is added."),
        h("div", { class: "grid tight" }, h("div", { class: "q wide" }, h("label", { for: "add-file" }, "File"), h("input", { id: "add-file", name: "file", type: "file", accept: ".csv,.json", required: true })),
          h("div", { class: "q wide" }, h("label", { for: "add-exported" }, "Day it was exported"), h("input", { id: "add-exported", name: "exported", type: "date", required: true }))),
        h("button", { type: "submit", class: "button", disabled: S.busy }, "Check the file")),
      tripFiles()]);
}
