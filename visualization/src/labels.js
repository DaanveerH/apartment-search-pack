// HTML signs that stand on 3D points: building signs on stems, and quiet place names.
// Scene text is always set as text, never as markup.
const SVG = 'http://www.w3.org/2000/svg';
const ICONS = { destination: 'M8 1.8a4.6 4.6 0 0 1 4.6 4.6C12.600 10 8 14.400 8 14.400S3.400 10 3.400 6.400A4.6 4.6 0 0 1 8 1.800zM8 4.800v3.200M6.400 6.400h3.200', landmark: 'M2.500 13.500h11M4 13.500V7M8 13.500V7M12 13.500V7M2.500 6.500 8 2.500l5.500 4z', stop: 'M4 2.500h8v8.500H4zM4 7.500h8M5.500 11 4 13.500M10.500 11l1.500 2.500' };
const CHECK = 'M3 8.500 6.500 12 13 4.500';
function icon(d) {
  const el = document.createElementNS(SVG, 'svg'), p = document.createElementNS(SVG, 'path');
  for (const [k, v] of Object.entries({ viewBox: '0 0 16 16', width: 14, height: 14, 'aria-hidden': 'true', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) el.setAttribute(k, v);
  p.setAttribute('d', d); el.append(p); return el;
}
// Drawn by the style sheet: the button's spoken name already says what it is marked with.
const badge = (text) => { const el = document.createElement('b'); el.className = 'cv-badge'; el.dataset.text = text; return el; };
const span = (text, tag = 'span') => { const el = document.createElement(tag); el.textContent = text; return el; };
const H = 26, GAP = 5;

export class Labels {
  constructor(root, { project, onPick, onHover }) {
    this.project = project; this.onPick = onPick; this.onHover = onHover;
    this.el = document.createElement('div'); this.el.className = 'cv-labels'; root.append(this.el);
    this.signs = new Map(); this.marks = new Map(); this.pad = { top: 0, right: 0, bottom: 0, left: 0 }; this.avoid = null;
    // Styles or fonts can arrive after the first layout and change how wide a sign is.
    this.watch = new ResizeObserver(() => this.layout());
  }
  destroy() { this.watch.disconnect(); this.el.remove(); }
  setSigns(groups) {
    const keep = new Set(groups.map((g) => g.id));
    for (const [id, l] of this.signs) if (!keep.has(id)) { this.watch.unobserve(l.btn); l.btn.remove(); l.stem.remove(); this.signs.delete(id); }
    groups.forEach((g, i) => {
      let l = this.signs.get(g.id);
      if (!l) {
        const btn = document.createElement('button'), stem = document.createElement('i');
        btn.type = 'button'; btn.dataset.site = g.id; stem.className = 'cv-stem'; this.watch.observe(btn);
        l = { btn, stem, slot: -1 }; this.signs.set(g.id, l);
        btn.addEventListener('click', (e) => { e.stopPropagation(); this.onPick(l.g); });
        btn.addEventListener('pointerenter', () => this.onHover(l.g)); btn.addEventListener('pointerleave', () => this.onHover(null));
        btn.addEventListener('focus', () => { l.focus = true; this.onHover(l.g); }); btn.addEventListener('blur', () => { l.focus = false; this.onHover(null); });
      }
      const key = JSON.stringify([g.badge, g.listed, g.text]);
      if (l.key !== key) { l.key = key; l.w = 0; l.btn.replaceChildren(...[g.badge && badge(g.badge), g.listed && icon(CHECK), span(g.text)].filter(Boolean)); }
      l.g = g; l.order = i;
      l.btn.setAttribute('aria-label', g.name); l.btn.setAttribute('aria-pressed', String(!!g.selected));
      l.look = `cv-sign cv-${g.emphasis}${g.hollow ? ' cv-hollow' : ''}${g.selected ? ' cv-selected' : ''}`;
    });
    // Tab order follows rank. Only move what is out of place: moving a focused button would drop its focus.
    let next = this.el.firstChild;
    for (const g of groups) for (const node of [this.signs.get(g.id).stem, this.signs.get(g.id).btn]) { if (node === next) next = next.nextSibling; else this.el.insertBefore(node, next); }
  }
  setMarks(list) {
    for (const m of this.marks.values()) m.el.remove();
    this.marks.clear();
    for (const m of list) {
      const el = document.createElement('div');
      el.className = `cv-mark cv-mark-${m.kind}`;
      if (ICONS[m.kind]) el.append(icon(ICONS[m.kind]));
      el.append(span(m.name));
      this.el.append(el); this.marks.set(m.id, { ...m, el, w: 0 });
    }
  }
  layout(again = false) {
    const box = this.el.getBoundingClientRect(), W = box.width, Ht = box.height, pad = this.pad;
    const placed = (this.avoid?.() || []).map((r) => ({ x0: r.left - box.left, x1: r.right - box.left, y0: r.top - box.top, y1: r.bottom - box.top })); // the host's own panels
    if (!W) return;
    const free = (r) => placed.every((p) => r.x1 + GAP <= p.x0 || r.x0 >= p.x1 + GAP || r.y1 + GAP <= p.y0 || r.y0 >= p.y1 + GAP);
    // Where somebody travels to gets its spot before the building signs, which then step around it.
    const order = [...this.marks.values()].sort((a, b) => b.weight - a.weight);
    for (const m of order.filter((x) => x.kind === 'destination')) this.mark(m, placed, free, W, Ht);
    const list = [...this.signs.values()].sort((a, b) => (b.g.selected - a.g.selected) || ((b.focus || b.hot) ? 1 : 0) - ((a.focus || a.hot) ? 1 : 0) || a.order - b.order);
    for (const l of list) if (!l.w) { l.btn.style.display = ''; l.btn.className = l.look; l.w = l.btn.offsetWidth; }
    list.forEach((l, i) => {
      const p = this.project(...l.g.at), { btn, stem } = l;
      const on = p && p[0] > -40 && p[0] < W + 40 && p[1] > -10 && p[1] < Ht + 60;
      if (!on) { btn.style.display = stem.style.display = 'none'; return; }
      btn.style.display = '';
      const clear = p[0] > pad.left && p[0] < W - pad.right && p[1] > pad.top && p[1] < Ht - pad.bottom + 20;
      const lifts = [18, 18 + H + GAP + 1, 18 + 2 * (H + GAP + 1)];
      const rect = (k) => { const x = Math.max(pad.left + l.w / 2 + 4, Math.min(W - pad.right - l.w / 2 - 4, p[0])); return { x0: x - l.w / 2, x1: x + l.w / 2, y0: p[1] - lifts[k] - H, y1: p[1] - lifts[k] }; };
      let slot = -1;
      if (clear && (!l.g.quiet || l.hot || l.focus)) for (const k of l.slot > 0 ? [l.slot, 0, 1, 2] : [0, 1, 2]) { const r = rect(k); if (free(r) && r.y0 > pad.top) { slot = k; placed.push(r); l.r = r; break; } }
      l.slot = slot;
      const cls = l.look + (slot < 0 ? ' cv-dot' : '') + (l.hot ? ' cv-hot' : '');
      if (btn.className !== cls) btn.className = cls;
      btn.style.zIndex = slot < 0 ? 1 : 200 - i;
      if (slot < 0) { btn.style.transform = `translate(${p[0] - 12}px,${p[1] - 12}px)`; stem.style.display = 'none'; }
      else {
        btn.style.transform = `translate(${l.r.x0.toFixed(1)}px,${l.r.y0.toFixed(1)}px)`;
        stem.style.display = ''; stem.className = `cv-stem cv-${l.g.emphasis}${l.g.pin ? ' cv-pin' : ''}`; stem.style.height = `${lifts[slot]}px`; stem.style.transform = `translate(${(p[0] - 0.5).toFixed(1)}px,${(p[1] - lifts[slot]).toFixed(1)}px)`;
      }
    });
    // Trust the page, not the remembered width: if any placed sign differs, place them all once more.
    let off = false;
    for (const l of list) if (l.slot >= 0) { const w = l.btn.offsetWidth; if (w && Math.abs(w - l.w) > 1) { l.w = w; off = true; } }
    if (off && !again) { this.layout(true); return; }
    for (const m of order.filter((x) => x.kind !== 'destination')) this.mark(m, placed, free, W, Ht);
  }
  mark(m, placed, free, W, Ht) {
    const { pad } = this, p = this.project(...m.at);
    m.el.style.display = '';
    if (!m.w) m.w = m.el.offsetWidth;
    const r = p && { x0: p[0] - m.w / 2, x1: p[0] + m.w / 2, y0: p[1] - 24, y1: p[1] };
    if (r && r.x0 > pad.left + 4 && r.x1 < W - pad.right - 4 && r.y0 > pad.top + 4 && r.y1 < Ht - pad.bottom - 4 && free(r)) { placed.push(r); m.el.style.transform = `translate(${r.x0.toFixed(1)}px,${r.y0.toFixed(1)}px)`; }
    else m.el.style.display = 'none';
  }
}
