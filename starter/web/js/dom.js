// A very small virtual DOM. Views describe what they want; patch() changes only what differs,
// so focus, scroll position and half-typed input survive every live update.
// All text goes through text nodes, so listing copy can never become markup.

const SVG_NS = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "path", "rect", "circle", "line", "g", "polyline", "text"]);
const PROPERTIES = new Set(["value", "checked", "indeterminate", "disabled", "open", "selected"]);
const SAFE_HREF = /^https:/i;

export function h(tag, props, ...children) {
  const flat = [];
  const push = (c) => {
    if (Array.isArray(c)) c.forEach(push);
    else if (c !== null && c !== undefined && c !== false && c !== true) flat.push(typeof c === "object" ? c : String(c));
  };
  children.forEach(push);
  return { tag, props: props || {}, key: props?.key, children: flat };
}

/** Only https pages and places inside this app may become links. */
export function safeHref(url) {
  if (typeof url !== "string") return null;
  const u = url.trim();
  if (u.startsWith("#/")) return u;
  if (!SAFE_HREF.test(u)) return null;
  try { return new URL(u).href; } catch { return null; }
}

function create(v, svg) {
  if (typeof v === "string") return document.createTextNode(v);
  const isSvg = svg || v.tag === "svg";
  const el = isSvg && SVG_TAGS.has(v.tag) ? document.createElementNS(SVG_NS, v.tag) : document.createElement(v.tag);
  el._v = { tag: v.tag, props: {}, children: [], key: v.key };
  update(el, v, isSvg);
  return el;
}

function dispatch(event) { this._on?.[event.type]?.(event); }

function setProp(el, name, value, old) {
  if (name === "key" || name === "raw") return;
  if (name.startsWith("on")) {
    const type = name.slice(2);
    el._on ||= {};
    if (!old && value) el.addEventListener(type, dispatch);
    if (old && !value) el.removeEventListener(type, dispatch);
    el._on[type] = value;
    return;
  }
  if (value === old && name !== "checked" && name !== "value") return;
  if (name === "href") value = safeHref(value);
  if (name === "style") {
    for (const k in old || {}) if (!(k in (value || {}))) el.style.removeProperty(k);
    for (const k in value || {}) el.style.setProperty(k, value[k]);
    return;
  }
  if (PROPERTIES.has(name) && name in el) {
    if (name === "value") {
      // Leave a field alone while it is being typed in, unless the app itself changed the value.
      if (el.value !== String(value ?? "") && (value !== old || el !== document.activeElement)) el.value = value ?? "";
    } else if (el[name] !== !!value) el[name] = !!value;
    return;
  }
  if (value === null || value === undefined || value === false) el.removeAttribute(name);
  else el.setAttribute(name, value === true ? "" : String(value));
}

function update(el, v, svg) {
  const old = el._v;
  const late = [];
  for (const name in old.props) if (!(name in v.props)) setProp(el, name, undefined, old.props[name]);
  for (const name in v.props) {
    if (name === "value") late.push(name); // a <select> needs its options first
    else setProp(el, name, v.props[name], old.props[name]);
  }
  if (!v.props.raw) patch(el, v.children, svg); // a raw element belongs to someone else, such as the map
  for (const name of late) setProp(el, name, v.props[name], old.props[name]);
  el._v = v;
}

const sameKind = (node, v) =>
  typeof v === "string" ? node.nodeType === 3 : node._v && node._v.tag === v.tag && node._v.key === v.key;

/** Make `parent`'s children match the described ones. */
export function patch(parent, children, svg = false) {
  const list = [].concat(children).filter((c) => c !== null && c !== undefined && c !== false);
  const keyed = new Map();
  for (const n of parent.childNodes) if (n._v?.key !== undefined) keyed.set(n._v.key, n);
  let cursor = parent.firstChild;
  for (const v of list) {
    let node = null;
    if (typeof v === "object" && v.key !== undefined) {
      const found = keyed.get(v.key);
      if (found && sameKind(found, v)) { node = found; keyed.delete(v.key); }
    } else {
      // Skip past keyed nodes that belong elsewhere; reuse the next plain node of the same kind.
      if (cursor && sameKind(cursor, v)) node = cursor;
    }
    if (!node) {
      node = create(v, svg);
      parent.insertBefore(node, cursor);
      continue;
    }
    if (node === cursor) cursor = cursor.nextSibling;
    else if (cursor && !keepOrder(parent, node, cursor, list)) parent.insertBefore(node, cursor);
    else if (!cursor) parent.appendChild(node);
    else { while (cursor !== node) { const next = cursor.nextSibling; cursor.remove(); cursor = next; } cursor = node.nextSibling; }
    if (typeof v === "string") { if (node.data !== v) node.data = v; }
    else update(node, v, svg || v.tag === "svg");
  }
  while (cursor) { const next = cursor.nextSibling; cursor.remove(); cursor = next; }
}

/** True when everything between cursor and node is going away, so node need not move (moving drops focus). */
function keepOrder(parent, node, cursor, list) {
  const wanted = new Set(list.map((c) => c.key).filter((k) => k !== undefined));
  for (let n = cursor; n && n !== node; n = n.nextSibling) {
    if (n._v?.key === undefined || wanted.has(n._v.key)) return false;
  }
  return true;
}

// Icons: one stroke weight, drawn on a 16 grid.
const ICONS = {
  check: "M3 8.5 6.5 12 13 4.5",
  x: "M4 4l8 8M12 4l-8 8",
  ask: "M5.6 6a2.4 2.4 0 1 1 3.6 2.1c-.8.5-1.2.9-1.2 1.8M8 12.4v.2",
  dot: "M8 6.500a1.500 1.500 0 1 0 0 3 1.500 1.500 0 0 0 0-3",
  star: "M8 2.2l1.8 3.7 4 .6-2.9 2.8.7 4L8 11.4l-3.6 1.9.7-4L2.200 6.500l4-.6z",
  save: "M4 2.500h8v11L8 10.500 4 13.500z",
  boat: "M2 9.500h12l-1.800 3.500H3.800zM5 9.500V6h6v3.500M8 6V3",
  warn: "M8 2.500 14.200 13.300H1.800zM8 6.700v3M8 11.400v.2",
  refresh: "M13.300 8a5.300 5.300 0 1 1-1.600-3.800M13.400 2v3h-3",
  left: "M10 3 5 8l5 5",
  right: "M6 3l5 5-5 5",
  down: "M3 6l5 5 5-5",
  up: "M3 10l5-5 5 5",
  out: "M6 3H3v10h10v-3M9 3h4v4M13 3 7.500 8.500",
  sun: "M8 5.200a2.800 2.800 0 1 0 0 5.600 2.800 2.800 0 0 0 0-5.600M8 1.200v1.600M8 13.200v1.600M1.200 8h1.600M13.200 8h1.600M3.200 3.200l1.100 1.100M11.700 11.700l1.100 1.100M12.800 3.200l-1.100 1.100M4.300 11.700l-1.100 1.100",
  moon: "M13 9.600A5.500 5.500 0 0 1 6.400 3a5.500 5.500 0 1 0 6.600 6.600z",
  eye: "M1.500 8S4 3.800 8 3.800 14.500 8 14.500 8 12 12.200 8 12.200 1.500 8 1.500 8zM8 6.200a1.800 1.800 0 1 0 0 3.600 1.800 1.800 0 0 0 0-3.600",
  plus: "M8 3v10M3 8h10",
  walk: "M9.300 2.200a1.100 1.100 0 1 0 0 2.200 1.100 1.100 0 0 0 0-2.200M5 8l1.500-2.200L8.700 5.600 10 8l2 .8M8.500 5.800 7.600 9.200l2 1.800.600 3M7.500 9.300 6.800 11.600 5 14",
  bike: "M4 8.300a2.700 2.700 0 1 0 0 5.400 2.700 2.700 0 0 0 0-5.400M12 8.300a2.700 2.700 0 1 0 0 5.400 2.700 2.700 0 0 0 0-5.400M4 11l2.300-5h4L12 11M6.300 6 8.200 11l2.100-5M5.200 4.500h2.100M10.300 6 9.800 3.800h1.700",
  train: "M4.500 2h7A1.500 1.500 0 0 1 13 3.500v6a1.500 1.500 0 0 1-1.500 1.500h-7A1.500 1.500 0 0 1 3 9.500v-6A1.500 1.500 0 0 1 4.500 2zM3 7h10M5.500 9.200v.1M10.500 9.200v.1M5 11l-1.500 3M11 11l1.500 3",
  layers: "M8 2 14 5.300 8 8.600 2 5.300zM2.500 8.200 8 11.200l5.500-3M2.500 10.900 8 13.900l5.500-3",
  info: "M8 1.800a6.200 6.200 0 1 0 0 12.400A6.200 6.200 0 0 0 8 1.800M8 7.300v3.700M8 4.900v.1",
  heart: "M8 13.500S2 10 2 6a3.100 3.100 0 0 1 6-1.200A3.100 3.100 0 0 1 14 6c0 4-6 7.500-6 7.500z",
  undo: "M5.500 3 2.500 6l3 3M2.800 6H10a3.500 3.500 0 0 1 0 7H6",
  map: "M2 4l4-1.500 4 1.500 4-1.500v9.500L10 13.500 6 12l-4 1.500zM6 2.500V12M10 4v9.500",
};
export const icon = (name, cls = "") =>
  h("svg", { class: `icon ${cls}`, viewBox: "0 0 16 16", "aria-hidden": "true", focusable: "false" },
    h("path", { d: ICONS[name] }));

export const link = (url, props, ...children) => {
  const href = safeHref(url);
  if (!href) return null;
  const web = /^https?:/i.test(href);
  return h("a", { ...props, href, ...(web ? { target: "_blank", rel: "noopener noreferrer" } : {}) }, ...children);
};
