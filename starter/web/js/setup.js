// What works on this computer and what a real search still needs. The same report as `start.py --check`.
import { h, icon } from "./dom.js";
import { S, post, render } from "./state.js";

const LEVEL = { barebones: ["The sample city", "Runs now, with nothing to install.", "Something is missing."], full: ["Your own search", "Everything is in place.", "Needs a city, homes and travel data. The setup guide in starter/README.md goes through each step."] };
export function setup() {
  const r = S.setup;
  return h("div", { class: "page setup", key: "setup" },
    h("header", {}, h("h2", {}, "Setup"), h("p", { class: "lede" }, "This app runs only on this computer. It makes no network requests and has no account.")),
    !r ? h("p", { class: "loading" }, "Checking") : Object.entries(LEVEL).map(([k, [title, yes, no]]) => h("section", { key: k }, h("h3", {}, title),
      h("p", {}, r.ready[k] ? yes : no),
      h("ul", { class: "checks" }, r.checks.filter((c) => c.needed_for === k).map((c) => h("li", { key: c.id, class: c.ok ? "good" : "ask" }, icon(c.ok ? "check" : "info"), h("span", {}, h("span", { class: "sr" }, c.ok ? "Ready: " : "Missing: "), c.message, c.fix ? h("span", { class: "hint block" }, c.fix) : null)))))),
    S.data.sample ? h("section", { key: "reset" }, h("h3", {}, "Start the sample over"), h("p", {}, "This removes your marks, notes, drafts and answers from the sample city."),
      h("button", { type: "button", class: "button", disabled: S.busy, onclick: async () => { if (await post("/api/sample/reset", { confirm: true }, "The sample is back to how it came.")) { S.form = null; S.edits = {}; render(); } } }, "Reset the sample")) : null);
}
