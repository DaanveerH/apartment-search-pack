// Uses the app as a person would, in a real browser: node starter/tests/browser.mjs [--shots FOLDER]
// Optional. Needs Chrome and an existing playwright-core; PLAYWRIGHT_CORE and AXE_CORE may point at package folders.
// Without them this says so and stops with code 2. Nothing is installed or downloaded, and requests to other hosts fail the run.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const starter = fileURLToPath(new URL("..", import.meta.url)), need = createRequire(import.meta.url);
const find = (path) => { try { return need(path); } catch { return null; } };
const playwright = find(process.env.PLAYWRIGHT_CORE || "playwright-core");
if (!playwright) { console.log("Skipped: playwright-core was not found. Set PLAYWRIGHT_CORE to a copy."); process.exit(2); }
let axe = null;
try { axe = need.resolve(process.env.AXE_CORE ? join(process.env.AXE_CORE, "axe.min.js") : "axe-core/axe.min.js"); } catch { console.log("axe-core was not found, so accessibility scans are skipped."); }
const shots = process.argv.includes("--shots") ? process.argv[process.argv.indexOf("--shots") + 1] : null;
if (shots) await mkdir(shots, { recursive: true });

await mkdir(join(starter, ".tmp"), { recursive: true });
/** Every check gets its own app and its own copy of the sample, so checks cannot affect each other and can run side by side. */
async function startApp() {
  const workspace = await mkdtemp(join(starter, ".tmp", "browser-"));
  const app = spawn("python3", ["-B", join(starter, "start.py"), "--no-open", "--port", "0", "--workspace", workspace], { stdio: ["ignore", "pipe", "inherit"] });
  const base = await new Promise((done, fail) => { app.stdout.on("data", (d) => { const m = String(d).match(/http:\/\/127\.0\.0\.1:\d+\//); if (m) done(m[0]); }); app.on("exit", (c) => fail(new Error(`The app stopped with code ${c}`))); });
  return { base, stop: async () => { const gone = new Promise((r) => app.once("exit", r)); app.kill("SIGINT"); await gone; await rm(workspace, { recursive: true, force: true }); } };
}

const browser = await playwright.chromium.launch({ channel: "chrome", headless: true });
const SIDE_BY_SIDE = 3, queue = [];
let failed = 0;
const check = (name, options, run) => queue.push(() => drive(name, options, run));
async function drive(name, options, run) {
  const { base, stop } = await startApp();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce", baseURL: base, ...options }), page = await context.newPage(), noise = [];
  page.setDefaultTimeout(10000);
  page.on("console", (m) => { if (m.type() === "error" && !/status of 4/.test(m.text())) noise.push(m.text()); });
  page.on("pageerror", (e) => noise.push(String(e)));
  page.on("request", (r) => { if (!r.url().startsWith(base) && !/^(data|blob):/.test(r.url())) noise.push(`outside request: ${r.url()}`); });
  try {
    await run(page);
    assert.deepEqual(noise, []);
    console.log(`ok    ${name}`);
  } catch (e) { failed += 1; console.log(`FAIL  ${name}\n      ${String(e.message).split("\n").slice(0, 12).join("\n      ")}`); if (shots) await page.screenshot({ path: join(shots, `failure-${failed}.png`) }); }
  await context.close();
  await stop();
}
const open = async (page, hash = "") => { await page.goto(`/${hash}`); await page.waitForSelector("#top nav"); };
const shot = async (page, name, more) => { if (shots) await page.screenshot({ path: join(shots, `${name}.png`), ...more }); };
/** The map has drawn its labels and stopped moving. */
async function mapReady(page) {
  await page.locator("#map .cv-sign:visible").first().waitFor();
  await page.evaluate(() => new Promise((done) => { let last = "", same = 0; const look = () => { const now = [...document.querySelectorAll("#map .cv-sign")].map((x) => x.style.transform).join(); same = now === last ? same + 1 : 0; last = now; same > 8 ? done() : requestAnimationFrame(look); }; look(); }));
}
async function accessible(page, where) {
  if (!axe) return;
  if (!(await page.evaluate(() => !!window.axe))) await page.evaluate(await readFile(axe, "utf8"));
  const found = await page.evaluate(() => window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }));
  assert.deepEqual(found.violations.map((v) => `${where}: ${v.id} (${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join("; ")})`), []);
}
const fits = async (page, where) => assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${where} scrolls sideways`);

check("the list, a home and its trips", {}, async (page) => {
  await open(page);
  assert.ok(await page.getByText("Every home, person, price and trip here is invented").isVisible());
  await mapReady(page);
  await shot(page, "homes");
  await page.getByRole("link", { name: "Riverbend Tower 12C" }).first().click();
  await page.waitForFunction(() => document.activeElement?.id === "home-name");
  const way = page.locator(".way-row").first();
  await way.click();
  assert.equal(await way.getAttribute("aria-expanded"), "true");
  await mapReady(page);
  await shot(page, "home");
  await accessible(page, "home");
});
check("a mark and a note stay after a reload", {}, async (page) => {
  await open(page, "#/homes/berry-court%3A3f");
  await page.locator(".marks").getByText("Interested", { exact: true }).click();
  await page.getByText("marked interested").waitFor();
  await page.getByLabel("Your note").fill("Ask about the elevator");
  await page.getByRole("button", { name: "Save note" }).click();
  await page.getByText("Note saved").waitFor();
  await page.reload();
  assert.equal(await page.getByLabel("Your note").inputValue(), "Ask about the elevator");
  await page.locator(".list .segments").getByText("Saved").click();
  assert.equal(await page.locator(".row").count(), 1);
});
check("answers: a mistake is explained, a fix is saved, homes are judged again", {}, async (page) => {
  await open(page, "#/preferences");
  await shot(page, "preferences", { fullPage: true });
  await accessible(page, "preferences");
  await page.getByLabel("What would feel comfortable").fill("9000");
  await page.getByRole("button", { name: "Save answers" }).click();
  await page.getByText("This is above the most you would pay").waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.id), "budget.comfort_max");
  await page.getByLabel("What would feel comfortable").fill("2500");
  await page.getByRole("button", { name: "Add a place" }).click();
  await page.getByRole("button", { name: "Remove New place" }).click();
  await page.getByRole("button", { name: "Save answers" }).click();
  await page.getByText("Every home was measured again").waitFor();
  assert.equal(await page.getByRole("button", { name: "Save answers" }).isDisabled(), true);
});
check("drafts are off, then reviewed, copied and marked as sent by hand", { permissions: ["clipboard-read", "clipboard-write"] }, async (page) => {
  await open(page, "#/homes/berry-court%3A3f");
  await page.getByRole("link", { name: "Turn on drafts" }).click();
  await page.locator("fieldset", { hasText: "messages" }).last().getByText("Yes").click();
  await page.getByRole("button", { name: "Save answers" }).click();
  await page.getByText("Every home was measured again").waitFor();
  await open(page, "#/homes/berry-court%3A3f");
  await page.getByRole("button", { name: "Draft a question" }).click();
  await page.getByLabel("Message").waitFor();
  await page.getByLabel("Message").fill(`${await page.getByLabel("Message").inputValue()}\nRobin`);
  await shot(page, "message");
  await accessible(page, "message");
  await page.getByRole("button", { name: "Copy message" }).click();
  await page.getByText("Copied.").waitFor();
  assert.match(await page.evaluate(() => navigator.clipboard.readText()), /pets[\s\S]*Robin$/i);
  await page.getByRole("button", { name: "I sent it myself" }).click();
  await page.getByRole("button", { name: "Draft a follow-up" }).waitFor();
});
check("adding a home by hand", {}, async (page) => {
  await open(page);
  await page.getByText("Add homes").click();
  await page.locator("#add-building\\.address").fill("7 Test Lane");
  await page.locator("#add-rent\\.gross").fill("2800");
  await accessible(page, "adding");
  await page.getByRole("button", { name: "Add home" }).click();
  await page.getByRole("heading", { name: /7 Test Lane/ }).last().waitFor();
  assert.ok(await page.locator(".detail").getByText("This trip has not been measured").first().isVisible());
});
const sam = (page) => page.locator(".detail .trip", { has: page.getByRole("heading", { name: /^Sam to/ }) });
async function openTripForm(page, trip = sam(page)) {
  await trip.locator(".trip-add > summary").click();
  return trip.locator(".trip-add");
}
check("a trip you looked up changes the verdict, and can be removed", {}, async (page) => {
  await open(page, "#/homes/southside-mews%3A2");
  const verdict = page.locator(".row.chosen .verdict");
  assert.match(await verdict.innerText(), /Ruled out/);
  const form = await openTripForm(page);
  await form.getByLabel("Way to travel").selectOption("walk");
  await form.getByLabel("Minutes", { exact: true }).fill("12");
  await form.getByRole("button", { name: "Add another part" }).click();
  await form.getByLabel("Minutes", { exact: true }).nth(1).fill("5");
  await form.getByRole("button", { name: "Remove part 2" }).click();
  await form.getByLabel(/Minutes of waiting/).fill("2");
  await form.getByText("Door to door: 14 min").waitFor();
  await form.getByText("recorded as unknown").waitFor();

  await form.getByLabel(/Slowest door to door/).fill("9");
  await form.getByLabel("How you know the slowest").selectOption("observed_range");
  await form.getByRole("button", { name: "Add this trip" }).click();
  await form.getByRole("alert").getByText("cannot be shorter than the usual 14 minutes").waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.dataset.field), "worst");
  await form.getByLabel(/Slowest door to door/).fill("18");
  await form.getByLabel("How you know the slowest").selectOption("");
  await form.getByRole("button", { name: "Add this trip" }).click();
  await form.getByRole("alert").getByText("how you know the slowest time").waitFor();
  await form.getByLabel("How you know the slowest").selectOption("observed_range");
  await mapReady(page);
  await shot(page, "trip-form");
  await accessible(page, "trip form");
  await form.getByRole("button", { name: "Add this trip" }).click();
  await page.getByText("Trip added.").waitFor();
  const own = sam(page).locator(".way", { hasText: "You entered this" });
  await own.getByText("Looked up today").waitFor();
  assert.doesNotMatch(await verdict.innerText(), /Ruled out/);
  await own.locator(".way-row").click();
  await own.getByText("Walk from home to Northside Design Lab, 12 min").waitFor();
  await shot(page, "trip-added");
  await own.getByRole("button", { name: /^Remove/ }).click();
  await page.getByText("Trip removed.").waitFor();
  assert.equal(await sam(page).getByText("You entered this").count(), 0);
  assert.match(await verdict.innerText(), /Ruled out/);
});
check("a trip entered by keyboard, for a home with no place on the map, in the dark, and looked up again", { colorScheme: "dark" }, async (page) => {
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  const add = page.locator("details.add form").first();
  await add.getByLabel("Address").fill("7 Test Lane");
  await add.getByRole("button", { name: "Add home" }).click();
  await page.getByText("because the exact address is not known").first().waitFor();
  for (const [minutes, uses] of [["11", 1], ["16", 1]]) {
    const form = await openTripForm(page);
    await form.getByLabel("Way to travel").focus();
    await page.keyboard.type("Walk");
    await page.keyboard.press("Tab");
    while (await page.evaluate(() => document.activeElement.type !== "number")) await page.keyboard.press("Tab");
    await page.keyboard.type(minutes);
    await accessible(page, "dark trip form");
    await page.keyboard.press("Enter");
    const own = sam(page).locator(".way", { hasText: "You entered this" });
    await own.locator(".way-time", { hasText: `${minutes} min` }).waitFor();
    assert.equal(await own.count(), uses);
    assert.match(await own.innerText(), /slowest unknown/);
  }
});
check("an import is previewed, a column is remapped, and each fact keeps its source and age", {}, async (page) => {
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  await page.getByLabel("File", { exact: true }).setInputFiles({ name: "mine.csv", mimeType: "text/csv", buffer: Buffer.from("address,unit,Monthly ask,url\n9 Sample Row,4,2450,https://example.com/9-sample-row\n") });
  await page.getByLabel("Day it was exported").fill("2026-09-01");
  await page.getByRole("button", { name: "Check the file" }).click();
  await page.getByText("1 home read: 1 new, 0 already here").waitFor();
  const column = page.getByLabel("Monthly ask");
  assert.equal(await column.inputValue(), "");
  await column.selectOption({ label: "Listed rent" });
  await page.getByRole("button", { name: "Add 1 home" }).and(page.locator(":enabled")).waitFor();
  assert.equal(await column.inputValue(), "rent.gross");
  assert.equal(await page.locator(".row", { hasText: "9 Sample Row" }).count(), 0, "a preview saves nothing");
  await column.scrollIntoViewIfNeeded();
  await shot(page, "preview");
  await accessible(page, "preview");
  await page.getByRole("button", { name: "Add 1 home" }).click();
  await page.getByText("1 home read, 1 new.").waitFor();
  const row = page.locator(".row", { hasText: "9 Sample Row" });
  assert.match(await row.innerText(), /\$2,450[\s\S]*Last seen \d+ days ago\. May be gone/);
  await row.getByRole("link").click();
  await page.locator(".detail .seen.stale").waitFor();
  const rent = page.locator(".facts > div", { hasText: "Listed rent" });
  assert.match(await rent.locator(".from").innerText(), /Files you exported, Sep 1/);
  assert.equal(await rent.getByRole("link", { name: /See it ?: listed rent/ }).getAttribute("href"), "https://example.com/9-sample-row");
  await rent.scrollIntoViewIfNeeded();
  await shot(page, "provenance");
  await accessible(page, "provenance");
});
check("homes over the rent limit are marked or ruled out, as chosen, and saved files are provisional", {}, async (page) => {
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  await page.getByLabel("File", { exact: true }).setInputFiles({ name: "saved.csv", mimeType: "text/csv", buffer: Buffer.from("address,unit,rent,beds\n9 Test Lane,2B,9100,1\n") });
  await page.getByLabel("Day it was exported").fill("2027-01-02");
  await page.getByRole("button", { name: "Check the file" }).click();
  await page.getByRole("button", { name: "Add 1 home" }).and(page.locator(":enabled")).click();
  await page.getByText("5 of 12 homes are known only from files you saved").waitFor();
  await page.locator(".segments label", { hasText: "All" }).click();
  const row = page.locator(".row", { hasText: "9 Test Lane" });
  assert.match(await row.innerText(), /Ruled out/); // the sample chose to rule them out
  const choose = async (label) => {
    await open(page, "#/preferences/budget");
    await page.getByText(label, { exact: true }).click();
    await accessible(page, "limit choice");
    await page.getByRole("button", { name: "Save answers" }).click();
    await page.getByText("All saved").waitFor();
    await open(page, "#/homes");
  };
  await choose("Keep them, marked as over");
  assert.doesNotMatch(await row.innerText(), /Ruled out/);
  assert.match(await row.innerText(), /Over your limit/);
  await row.getByRole("link").click();
  await page.getByText("It stays in the list because you mark these homes").waitFor();
  await page.getByText("Provisional: only in a file you saved, 3 days old.").waitFor();
  const [note, map] = await Promise.all([page.locator(".stage > .notice").boundingBox(), page.locator("#map").boundingBox()]);
  assert.ok(note.y + note.height <= map.y + 1, "the note about the map covers the map");
  await shot(page, "over-limit");
  await accessible(page, "over the limit");
  await choose("Rule them out");
  await page.locator(".segments label", { hasText: "All" }).click();
  assert.match(await row.innerText(), /Ruled out/);
});
check("a firm lease and size need a number, rule out only on a clear one, and ask about the rest", {}, async (page) => {
  const prefs = async (fill) => {
    await open(page, "#/preferences");
    await fill();
    await page.getByRole("button", { name: "Save answers" }).click();
  };
  const lease = page.locator('[id="lease_months.strength"]'), size = page.locator("#min_area_strength");
  await open(page, "#/preferences");
  assert.ok(await lease.getByLabel("No, it only moves the score").isChecked() && await size.getByLabel("No, it only moves the score").isChecked(), "nothing is firm until chosen");
  await prefs(async () => {
    await page.locator("#min_area").fill("");
    await size.getByText("Yes, rule out smaller homes").click();
  });
  await page.getByText("Give a size to make it firm.").waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.id), "min_area");
  await size.getByText("No, it only moves the score").click();
  assert.equal(await page.getByText("Give a size to make it firm.").count(), 0, "changing your mind clears the message");
  await size.getByText("Yes, rule out smaller homes").click();
  await page.locator('[id="lease_months.min"]').fill("0");
  await page.getByRole("button", { name: "Save answers" }).click();
  await page.getByText("Use one month or more").waitFor();
  await page.locator('[id="lease_months.min"]').fill("12");
  await accessible(page, "firm size without a number");
  await page.locator("#min_area").fill("600");
  await lease.getByText("Yes, rule out other lengths").click();
  await page.getByRole("button", { name: "Save answers" }).click();
  await page.getByText("All saved").waitFor();
  await open(page, "#/homes");
  await page.getByText("Add homes", { exact: true }).click();
  const add = page.locator("details.add form").first();
  await add.getByLabel("Address").fill("7 Test Lane");
  await add.getByLabel(/^Size/).fill("about 650");
  await add.getByLabel(/^Lease length in months/).fill("6");
  await add.getByRole("button", { name: "Add home" }).click();
  const detail = page.locator(".detail");
  await detail.getByText("6 month lease, from Added by hand on").waitFor();
  assert.match(await page.locator(".row.chosen").innerText(), /Ruled out: lease length/);
  await detail.getByText("Not one clear number: “about 650”").waitFor();
  await detail.getByText("Size, as written").waitFor();
  await shot(page, "firm");
  await accessible(page, "firm criteria");
});
check("a fact sources leave open can be settled, is marked as yours, and can be taken back", {}, async (page) => {
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  const add = page.locator("details.add form").first();
  await add.getByLabel("Address").fill("7 Test Lane");
  await add.getByLabel(/^Size/).fill("about 600");
  await add.getByRole("button", { name: "Add home" }).click();
  const size = page.locator('.settle[data-field="size.area"]');
  await size.getByText("A source gave no single number.").waitFor();
  await size.getByText("Added by hand said “about 600”").waitFor();
  await size.getByText("Settle the size yourself").click();
  const use = size.getByRole("button", { name: "Use my answer" });
  await size.getByLabel("Size").fill("about 640");
  await use.click();
  await size.getByRole("alert").getByText("Say how you know").waitFor();
  await size.getByLabel("How you know").selectOption("asked");
  await use.click();
  await size.getByRole("alert").getByText("not one clear number").waitFor();
  assert.equal(await size.getByLabel("Size").inputValue(), "about 640", "a refused answer is not lost");
  await accessible(page, "settling a fact");
  await size.getByLabel("Size").fill("640");
  await use.click();
  await size.getByText("640 sq ft").waitFor();
  assert.match(await size.innerText(), /Your answer/);
  assert.match(await page.locator(".row.chosen").innerText(), /640 sq ft \(your answer\)/);
  await size.getByText("Added by hand said “about 600”").waitFor();
  await size.scrollIntoViewIfNeeded();
  await shot(page, "settled");
  await accessible(page, "a settled fact");
  await page.reload();
  await size.getByRole("button", { name: /^Remove my answer/ }).click();
  await size.getByText("A source gave no single number.").waitFor();
  assert.doesNotMatch(await page.locator(".row.chosen").innerText(), /your answer/);
});
check("a file of trips says what it could not read", {}, async (page) => {
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  await page.getByText("Which columns a .csv needs").click();
  await page.getByLabel("File of trips").setInputFiles({ name: "trips.csv", mimeType: "text/csv", buffer: Buffer.from("building,destination,legs,looked_up_on\nSouthside Mews,Northside Design Lab,walk 14,2026-09-01\nNowhere,Northside Design Lab,walk 3,2026-12-01\n") });
  await page.getByRole("button", { name: "Read trips" }).click();
  await page.getByText("1 trip read, 1 saved.").waitFor();
  await page.getByText(/Row \d: no home in this search/).waitFor();
  await accessible(page, "trip file");
  await open(page, "#/homes/southside-mews%3A2");
  await page.locator(".way-own.stale", { hasText: "May be out of date" }).waitFor();
});
check("setup says what is missing", {}, async (page) => {
  await open(page, "#/setup");
  await page.getByText("No pack for a real city yet").waitFor();
  await shot(page, "setup", { fullPage: true });
  await accessible(page, "setup");
});
check("dark theme", { colorScheme: "dark" }, async (page) => {
  await open(page, "#/homes/southside-mews%3A2");
  await mapReady(page);
  await shot(page, "dark");
  await accessible(page, "dark home");
  await open(page, "#/preferences");
  await accessible(page, "dark preferences");
});
check("a small phone", { viewport: { width: 375, height: 740 }, hasTouch: true, isMobile: true }, async (page) => {
  await open(page);
  await fits(page, "the list");
  await shot(page, "phone-list");
  await page.getByRole("link", { name: "Riverbend Tower 5A" }).click();
  await page.getByRole("link", { name: "All homes" }).waitFor();
  await fits(page, "a home");
  await shot(page, "phone-home");
  const form = await openTripForm(page);
  await fits(page, "the trip form");
  await form.scrollIntoViewIfNeeded();
  await shot(page, "phone-trip-form");
  await accessible(page, "phone trip form");
  await open(page);
  await page.getByText("Add homes", { exact: true }).click();
  await page.getByLabel("File", { exact: true }).setInputFiles({ name: "p.csv", mimeType: "text/csv", buffer: Buffer.from("address,A rather long column heading from a spreadsheet\n3 Sample Row,2450\n") });
  await page.getByLabel("Day it was exported").fill("2026-12-01");
  await page.getByRole("button", { name: "Check the file" }).click();
  await page.getByText("1 home read").waitFor();
  await page.getByText("Which columns a .csv needs").click();
  await fits(page, "the import preview");
  await page.locator(".preview").scrollIntoViewIfNeeded();
  await shot(page, "phone-preview");
  await accessible(page, "phone preview");
  await open(page, "#/preferences"); await fits(page, "preferences"); await shot(page, "phone-preferences");
  await open(page, "#/messages"); await fits(page, "messages");
  await accessible(page, "phone");
});
check("keyboard only", {}, async (page) => {
  await open(page);
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement.className), "skip");
  await page.locator(".row a").first().focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.activeElement?.id === "home-name");
});
check("the list still works when the map cannot start", {}, async (page) => {
  await page.route("**/visualization/src/index.js", (r) => r.fulfill({ contentType: "text/javascript", body: "export const mount = () => { throw new Error('no map'); };" }));
  page.removeAllListeners("console");
  await open(page);
  await page.getByText("The map could not start").waitFor();
  assert.ok((await page.locator(".row").count()) > 5);
});

await Promise.all(Array.from({ length: SIDE_BY_SIDE }, async () => { while (queue.length) await queue.shift()(); }));
await browser.close();
console.log(failed ? `${failed} failed` : "All passed");
process.exit(failed ? 1 : 0);
