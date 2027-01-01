// Drives the demo in a real browser: node tests/browser.mjs [--shots folder]
// Needs playwright-core and Chrome. Neither is a dependency; without them this says so and stops with code 2.
// PLAYWRIGHT_CORE and AXE_CORE may point at existing copies (a package folder).
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url)), need = createRequire(import.meta.url), find = (env, name) => { try { return need(process.env[env] || name); } catch { return null; } };
const playwright = find('PLAYWRIGHT_CORE', 'playwright-core'); if (!playwright) { console.log('Skipped: playwright-core was not found. Set PLAYWRIGHT_CORE to a copy.'); process.exit(2); }
let axe = null; try { axe = need.resolve(process.env.AXE_CORE ? join(process.env.AXE_CORE, 'axe.min.js') : 'axe-core/axe.min.js'); } catch { console.log('axe-core was not found, so the accessibility scan is skipped.'); }
const shots = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null; if (shots) await mkdir(shots, { recursive: true });

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.geojson': 'application/json' };
const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)).replace(/^[/\\]+/, '');
  if (path === 'favicon.ico') { res.writeHead(204).end(); return; }
  if (path.startsWith('..')) { res.writeHead(403).end(); return; }
  try { const body = await readFile(join(root, path)); res.writeHead(200, { 'content-type': TYPES[extname(path)] || 'application/octet-stream' }).end(body); } catch { res.writeHead(404).end(); }
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}/demo/index.html`;
const browser = await playwright.chromium.launch({ channel: 'chrome', headless: true });
let failed = 0;
const queue = [], check = (name, options, run) => queue.push(() => drive(name, options, run));
const drive = async (name, options, run) => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce', ...options.context }), page = await context.newPage(), noise = [];
  page.setDefaultTimeout(15000);
  page.on('console', (m) => { if (m.type() === 'error') noise.push(m.text()); }); page.on('pageerror', (e) => noise.push(String(e)));
  page.on('request', (r) => { if (!r.url().startsWith(base.slice(0, base.indexOf('/demo'))) && !r.url().startsWith('data:')) noise.push('left the machine: ' + r.url()); });
  try {
    if (options.init) await page.addInitScript(options.init);
    await page.goto(base + (options.query || '')); await page.waitForFunction(() => document.documentElement.dataset.ready); await page.waitForTimeout(400);
    const said = await run(page); assert.deepEqual(noise, []); console.log((said === 'skip' ? 'skip ' : 'ok   ') + name);
  } catch (e) { failed++; console.log(`FAIL ${name}\n     ${String(e.message).split('\n').slice(0, 12).join('\n     ')}\n     ${noise.join('\n     ')}`); }
  await context.close();
};
const shot = (page, name) => shots && page.screenshot({ path: join(shots, name + '.png') });
const height = (page, id) => page.evaluate((k) => { const c = window.demo.model.drawn(k); return c.drawnHeight; }, id);
const scan = async (page) => { if (!axe) return 'skip'; await page.addScriptTag({ path: axe }).catch(() => {}); const bad = await page.evaluate(async () => (await window.axe.run()).violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)); assert.deepEqual(bad, []); };
const noCsp = { context: { bypassCSP: true } }; // only so the scan can be injected; every other check runs under the page's strict policy
const NO_GL = () => { const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (kind, ...rest) { return /webgl/.test(kind) ? null : get.call(this, kind, ...rest); }; };

check('draws in 3D under a strict policy, with the scale notice and credit', {}, async (page) => {
  assert.equal(await page.evaluate(() => window.demo.mode), '3d');
  assert.match(await page.textContent('.cv-note'), /true height.*70%/); assert.equal(await page.textContent('.cv-credit'), 'Illustrative geography · Fictional listings and journeys');
  const colours = await page.evaluate(() => new Promise((done) => { window.demo.setTheme('day'); requestAnimationFrame(() => { const c = document.createElement('canvas'); c.width = 160; c.height = 100; const g = c.getContext('2d'); g.drawImage(document.querySelector('.cv-canvas'), 0, 0, 160, 100); done(new Set(new Uint32Array(g.getImageData(0, 0, 160, 100).data.buffer)).size); }); }));
  assert.ok(colours > 200, `only ${colours} colours drawn`); await shot(page, 'shortlist-day');
});
check('adding to the shortlist raises a building to its true height, removing lowers it', {}, async (page) => {
  assert.ok(Math.abs((await height(page, 'folio-house')) - 51.8) < 0.01);
  await page.getByRole('button', { name: 'Shortlist Folio House' }).click(); assert.equal(await height(page, 'folio-house'), 74);
  await shot(page, 'added'); await page.getByRole('button', { name: 'Shortlist Folio House' }).click(); assert.ok((await height(page, 'folio-house')) < 52);
});
check('true heights and spotlight can be switched, and the notice follows', {}, async (page) => {
  await page.getByRole('button', { name: 'True heights' }).click(); assert.doesNotMatch(await page.textContent('.cv-note'), /70%/); assert.equal(await height(page, 'glint-spire'), 118); await shot(page, 'true-heights');
  await page.getByRole('button', { name: 'True heights' }).click(); await page.getByRole('button', { name: 'Spotlight shortlist' }).click(); assert.equal(await height(page, 'folio-house'), 74);
});
check('a click on a building selects it; a click on open water clears it', {}, async (page) => {
  const at = await page.evaluate(() => { const v = window.demo, r = v.root.getBoundingClientRect(), b = v.root.querySelector('[data-site="harbor-wisp"]').getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height + 45, r.x]; });
  await page.mouse.click(at[0], at[1]); assert.equal(await page.evaluate(() => window.demo.model.selected), 'harbor-wisp'); await page.waitForTimeout(300); await shot(page, 'selected-day');
  await page.mouse.click(20, 470); assert.equal(await page.evaluate(() => window.demo.model.selected), null);
  await page.locator('.cv-row[data-site="harbor-wisp"]').click(); assert.match(await page.textContent('#list'), /Route: Walk, then NYC Ferry, then Walk to Greenpoint Clinic/);
});
check('works from the keyboard and keeps focus on the chosen sign', {}, async (page) => {
  await page.locator('.cv-canvas').focus(); const x = await page.evaluate(() => window.demo.root.querySelector('[data-site="harbor-wisp"]').style.transform);
  await page.keyboard.press('ArrowRight'); await page.waitForTimeout(100); assert.notEqual(await page.evaluate(() => window.demo.root.querySelector('[data-site="harbor-wisp"]').style.transform), x);
  await page.locator('.cv-sign[data-site="kiln-paper-lofts"]').focus(); await page.keyboard.press('Enter');
  assert.deepEqual(await page.evaluate(() => [window.demo.model.selected, document.activeElement.dataset.site]), ['kiln-paper-lofts', 'kiln-paper-lofts']);
  assert.match(await page.textContent('.cv-list [role="status"]'), /Kiln Paper Lofts/);
});
check('no WebGL 2: the flat plan takes over and still selects', { init: NO_GL }, async (page) => {
  assert.deepEqual(await page.evaluate(() => [window.demo.mode, window.demo.available]), ['plan', false]); assert.match(await page.textContent('.cv-note'), /cannot draw the 3D map/);
  await page.locator('.cv-lot[data-site="sketchbook-row"]').focus(); await page.keyboard.press('Enter'); assert.equal(await page.evaluate(() => window.demo.model.selected), 'sketchbook-row'); await shot(page, 'plan');
});
check('a lost graphics context comes back', {}, async (page) => {
  const seen = await page.evaluate(async () => { const c = document.querySelector('.cv-canvas'), x = c.getContext('webgl2').getExtension('WEBGL_lose_context'), wait = (ms) => new Promise((r) => setTimeout(r, ms)); x.loseContext(); await wait(200); x.restoreContext(); await wait(500); window.demo.setTheme('day'); await new Promise((r) => requestAnimationFrame(r)); const o = document.createElement('canvas'); o.width = 160; o.height = 100; const g = o.getContext('2d'); g.drawImage(c, 0, 0, 160, 100); return [window.demo.mode, new Set(new Uint32Array(g.getImageData(0, 0, 160, 100).data.buffer)).size]; });
  assert.equal(seen[0], '3d'); assert.ok(seen[1] > 200, `only ${seen[1]} colours after recovery`);
});
check('a bad scene is refused and the old one stays', {}, async (page) => {
  assert.deepEqual(await page.evaluate(() => { const v = window.demo, n = v.model.sites.size; try { v.update({ schema_version: '9' }); } catch (e) { return [e.message, v.model.sites.size === n]; } }), ['Expected a map scene with schema_version 1.0', true]);
});
check('text in a scene is never treated as markup', {}, async (page) => {
  await page.evaluate(() => { const v = window.demo, s = structuredClone(v.model.scene), x = '<img src=x onerror=alert(1)>'; Object.assign(s.buildings[0], { name: x, label: x, badge: x }); s.places[0].name = x; s.attributions = [x]; v.update(s); });
  assert.equal(await page.locator('img').count(), 0);
});
check('the landmark views and dusk switch preserve the shortlist', { query: '?theme=dusk' }, async (page) => {
  const theme = () => page.locator('.cv').getAttribute('data-theme');
  assert.equal(await theme(), 'dusk');
  await shot(page, 'shortlist-dusk');
  const tower = page.locator('.cv-sign[data-site="harbor-wisp"]');
  await tower.waitFor({ state: 'visible' });
  await page.locator('#refinery').click();
  await tower.waitFor({ state: 'hidden' });
  await shot(page, 'refinery-dusk');
  await page.locator('#dusk').click();
  assert.equal(await theme(), 'day');
  await shot(page, 'refinery-day');
  await page.locator('#bridge').click();
  await shot(page, 'bridge');
  await page.getByRole('button', { name: 'Reset view' }).click();
  await tower.waitFor({ state: 'visible' });
  assert.equal(await height(page, 'harbor-wisp'), 96);
});
check('phone width', { context: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 } }, async (page) => {
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const over = await page.evaluate(() => { const r = (n) => n.getBoundingClientRect(), panels = [...document.querySelectorAll('.cv-btn:not([hidden]), .cv-info')].map(r); return [...document.querySelectorAll('.cv-sign:not(.cv-dot), .cv-mark')].filter((n) => n.style.display !== 'none').filter((n) => { const a = r(n); return panels.some((b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top); }).map((n) => n.textContent); }); assert.deepEqual(over, []);
  await shot(page, 'phone'); });
check('destroy leaves nothing behind', {}, async (page) => { await page.evaluate(() => window.demo.destroy()); assert.equal(await page.locator('#map *').count(), 0); });
check('accessibility scan, 3D', noCsp, scan);
check('accessibility scan, dusk', { ...noCsp, query: '?theme=dusk' }, scan);
check('accessibility scan, plan', { ...noCsp, query: '?mode=plan' }, scan);
check('with motion on, a building rises step by step', { context: { reducedMotion: 'no-preference' } }, async (page) => {
  const ys = await page.evaluate(() => new Promise((done) => {
    const v = window.demo, sign = v.root.querySelector('.cv-sign[data-site="folio-house"]'), y = () => { const b = sign.getBoundingClientRect(); return b.y + b.height; }, seen = [], t0 = performance.now(); v.hover('folio-house');
    v.setEmphasis('folio-house', 'interested'); const step = () => { seen.push(Math.round(y())); performance.now() - t0 < 1200 ? requestAnimationFrame(step) : done(seen); }; requestAnimationFrame(step);
  }));
  const steps = new Set(ys); assert.ok(steps.size > 5, `only ${steps.size} positions seen`); assert.ok(ys.at(-1) < ys[2] - 10, `went from ${ys[2]} to ${ys.at(-1)}`);
});
check('tiles from the host are added, and a failed one is reported', {}, async (page) => {
  const got = await page.evaluate(async () => {
    const { mount } = await import('../src/index.js'), scene = window.demo.model.scene; window.demo.destroy();
    // One layer named water holding one square, in the vector tile format.
    const tile = new Uint8Array([26, 27, 10, 5, 119, 97, 116, 101, 114, 18, 14, 24, 3, 34, 10, 9, 0, 0, 26, 128, 2, 0, 0, 128, 2, 255, 40, 128, 32]); tile[1] = tile.length - 2;
    const asked = [], errors = [], v = mount(document.getElementById('map'), scene, { tiles: { zoom: 14, load: async (z, x, y) => { asked.push([z, x, y].join('/')); if (asked.length === 2) throw new Error('offline'); return asked.length === 1 ? null : tile.buffer; } } });
    window.demo = v; v.on('error', (e) => errors.push(e.message)); await new Promise((r) => setTimeout(r, 500)); return [new Set(asked).size, errors, v.mode];
  });
  assert.equal(got[0], 9); assert.match(got[1][0], /Some map tiles could not load/); assert.equal(got[2], '3d');
});
check('a graphics context that never returns ends in the flat plan', {}, async (page) => {
  await page.evaluate(() => { document.querySelector('.cv-canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext(); });
  await page.waitForFunction(() => window.demo.mode === 'plan'); assert.equal(await page.evaluate(() => window.demo.available), false); assert.match(await page.textContent('.cv-note'), /stopped working/);
});
check('framing asked for before the style sheet or a size arrives is done again', {}, async (page) => {
  await page.route('**/city-view.css', async (r) => { await new Promise((ok) => setTimeout(ok, 500)); await r.continue(); });
  const got = await page.evaluate(async () => {
    const { mount } = await import('../src/index.js'), scene = window.demo.model.scene, wait = (ms) => new Promise((r) => setTimeout(r, ms)), out = {}, box = document.getElementById('map');
    const signs = (v) => ['harbor-wisp', 'kiln-paper-lofts', 'cobalt-weave'].map((id) => v.root.querySelector(`.cv-sign[data-site="${id}"]`).style.transform);
    const near = (a, b) => a.every((t, i) => { const [p, q] = [t, b[i]].map((x) => x.match(/-?[\d.]+/g).map(Number)); return Math.hypot(p[0] - q[0], p[1] - q[1]) < 2; });
    const run = async (before, after) => { const v = mount(box, scene, {}); before?.(v); await after?.(); await wait(900); const early = signs(v); v.fit(); await wait(200); const late = signs(v); v.destroy(); return near(early, late); };
    window.demo.destroy();
    for (const l of document.querySelectorAll('link[href$="city-view.css"]')) l.remove(); out.sheet = await run((v) => v.fit());
    box.style.display = 'none'; out.hidden = await run((v) => v.fit(), async () => { await wait(100); box.style.display = ''; });
    out.control = await run(null); // the scene's own camera differs from fit, so the comparison means something
    return out;
  });
  assert.deepEqual(got, { sheet: true, hidden: true, control: false });
});
check('looking from above survives a hidden start, and a destroyed view stays silent', {}, async (page) => {
  const got = await page.evaluate(async () => {
    const { mount } = await import('../src/index.js'), scene = structuredClone(window.demo.model.scene), box = document.getElementById('map'), wait = (ms) => new Promise((r) => setTimeout(r, ms)), out = {};
    window.demo.destroy(); scene.camera.pitch = 60; box.style.display = 'none';
    const spots = (v) => [...v.root.querySelectorAll('.cv-sign[data-site]')].map((n) => n.style.transform).join();
    const v = mount(box, scene, {}); v.topDown(true); await wait(100); box.style.display = ''; await wait(400); const early = spots(v); v.topDown(true); await wait(200); out.above = early === spots(v); v.topDown(false); await wait(200); out.control = early === spots(v); v.destroy();
    let calls = 0; const w = mount(box, scene, {}), off = w.on('ready', () => { calls++; }); w.destroy(); await wait(50); try { off(); out.off = true; } catch { out.off = false; } out.calls = calls;
    return out;
  });
  assert.deepEqual(got, { above: true, control: false, off: true, calls: 0 });
});
await Promise.all(Array.from({ length: 4 }, async () => { while (queue.length) await queue.shift()(); }));
await browser.close(); server.close();
process.exit(failed ? 1 : 0);
