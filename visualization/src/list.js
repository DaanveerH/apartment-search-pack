// The scene as a list: every building, its true height and its routes, for keyboards, screen readers and small screens.
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

/** view comes from mount(). onToggle(id, wanted) adds a shortlist button per building. Returns {refresh, destroy}. */
export function buildingList(container, view, { title = 'Buildings', onToggle = null } = {}) {
  const box = el('section', 'cv-list'), head = el('h2', null, title), list = el('ul'), live = el('p', 'cv-hidden'), { model } = view;
  box.setAttribute('aria-label', title); live.setAttribute('role', 'status'); box.append(head, list, live); container.append(box);
  const rows = new Map();
  const row = (id) => {
    const li = el('li'), pick = el('button', 'cv-row'), name = el('strong'), tag = el('em'), label = el('span', 'cv-label'), height = el('span', 'cv-height'), more = el('ul', 'cv-more');
    pick.type = 'button'; pick.dataset.site = id; pick.append(name, label, tag, height); li.append(pick);
    pick.addEventListener('click', () => view.pick(model.selected === id ? null : id));
    pick.addEventListener('pointerenter', () => view.hover(id)); pick.addEventListener('pointerleave', () => view.hover(null));
    let star = null;
    if (onToggle) { star = el('button', 'cv-star'); star.type = 'button'; star.addEventListener('click', () => onToggle(id, star.getAttribute('aria-pressed') !== 'true')); li.append(star); }
    li.append(more); rows.set(id, { li, pick, name, tag, label, height, more, star }); return rows.get(id);
  };
  let said = model.selected;
  const refresh = () => {
    for (const [id, r] of rows) if (!model.sites.has(id)) { r.li.remove(); rows.delete(id); }
    const order = [...model.sites.keys()]; // the scene's own order, so nothing jumps while you click
    order.forEach((id, i) => {
      const r = rows.get(id) || row(id), { b } = model.sites.get(id), e = model.emphasisOf(id), sel = id === model.selected, wanted = model.restingEmphasis(id) === 'interested';
      if (list.children[i] !== r.li) list.insertBefore(r.li, list.children[i] || null);
      r.li.className = 'cv-item cv-' + e; r.pick.setAttribute('aria-pressed', String(sel));
      r.name.textContent = b.name; r.label.textContent = b.label || ''; r.height.textContent = model.heightText(id);
      r.tag.textContent = [model.status(id), b.confirmed ? null : 'not confirmed', b.badge && `marked ${b.badge}`].filter(Boolean).join(', ');
      if (r.star) { r.star.setAttribute('aria-pressed', String(wanted)); r.star.setAttribute('aria-label', `Shortlist ${b.name}`); r.star.textContent = 'Shortlist'; }
      r.more.hidden = !sel;
      r.more.replaceChildren(...(sel ? [...model.homesText(id).map((t) => 'Home: ' + t), ...model.routesOf(id).map((q) => 'Route: ' + model.routeText(q))].map((t) => el('li', null, t)) : []));
    });
    if (said !== model.selected) { said = model.selected; live.textContent = said ? model.describe(said) : 'Nothing selected'; }
  };
  refresh(); const off = view.on('change', refresh);
  return { refresh, destroy() { off(); box.remove(); } };
}
