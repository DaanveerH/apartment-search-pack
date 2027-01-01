// All dimensions are in metres. Architecture faces +Z. The long axis of
// the works and the bridge is X.
import { bounds, box, cylinder, extrude, lathe, merge, sweep, transform } from "./part.js";
import { paint, projectUV } from "./paint.js";

const TAU = Math.PI * 2;
const signs = [-1, 1];
const defaults = {
  wall: "#a65942", trim: "#e7cfaa", stone: "#968a7e", roof: "#414c59",
  frame: "#302f36", glass: "#54839a", door: "#245653", light: "#ffce80",
  metal: "#3b505b", wood: "#996143", leaf: "#5e884b", bark: "#654337",
  water: "#3e8194", ground: "#c4baaa",
};

function randomSource(seed = 1) {
  let state = 2166136261;
  for (const char of String(seed)) state = Math.imul(state ^ char.charCodeAt(0), 16777619);
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

// The scene uses vertex alpha as an emission weight. An explicit RGBA
// palette can instead supply any alpha convention the host needs.
function color(value, alpha = 0) {
  if (typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value)) {
    return [1, 3, 5].map(i => parseInt(value.slice(i, i + 2), 16) / 255).concat(alpha);
  }
  if ((value?.length === 3 || value?.length === 4) && value.every(x => x >= 0 && x <= 1)) {
    return [value[0], value[1], value[2], value[3] ?? alpha];
  }
  throw new TypeError("Use #rrggbb or RGB(A) components from 0 to 1");
}

function palette(spec, overrides = {}) {
  const values = { ...defaults, ...overrides, ...spec.palette };
  if (spec.palette?.brick && !spec.palette.wall) values.wall = spec.palette.brick;
  return Object.fromEntries(Object.keys(defaults).map(key => [key, color(values[key], key === "light" ? 1 : 0)]));
}

function buildingPalette(spec, base) {
  const pick = values => values[Math.floor(randomSource(spec.seed)() * values.length)];
  if (spec.material === "glass") return palette(spec, { wall: "#4b677b", glass: "#80b3cb", trim: "#d2dce0" });
  if (spec.material === "steel") return palette(spec, { wall: "#647784", trim: "#a7b5b9" });
  if (spec.material === "brick") {
    return palette(spec, { wall: pick(["#a25840", "#995138", "#b06c4a", "#863f35", "#bd775c"]) });
  }
  if (spec.material) return palette(spec, { wall: pick(["#e0cba9", "#cfb99c", "#ae998c", "#cdc4b4"]) });
  return palette(spec, base);
}

function levels(spec, floors, floorHeight) {
  const n = count(spec.floors ?? spec.stories ?? floors);
  const h = spec.floorHeight ?? (spec.height == null ? floorHeight : spec.height / n);
  dimensions(h);
  return [n, h];
}

function dimensions(...values) {
  if (!values.every(x => Number.isFinite(x) && x > 0)) throw new RangeError("Expected positive dimensions");
}

function count(value) {
  if (!Number.isInteger(value) || value < 1) throw new RangeError("Expected a positive integer count");
  return value;
}

const detailed = spec => spec.detail !== 0 && spec.detail !== "low";
const shade = ([r, g, b, a], f) => [Math.min(1, r * f), Math.min(1, g * f), Math.min(1, b * f), a];
const circle = (r, n) => Array.from({ length: n }, (_, i) => [r * Math.cos(TAU * i / n), r * Math.sin(TAU * i / n)]);

// Batch the many small, one-sided panels of a facade. Four vertices per
// quad give hard edges, independent colors and continuous metre-scale UVs.
class Assembly {
  parts = [];
  positions = [];
  normals = [];
  uvs = [];
  colors = [];
  indices = [];

  quad(a, b, c, d, base, top = base) {
    const [x, y, z] = b.map((v, j) => v - a[j]);
    const [u, v, w] = d.map((n, j) => n - a[j]);
    const nx = y * w - z * v, ny = z * u - x * w, nz = x * v - y * u;
    const length = Math.hypot(nx, ny, nz);
    const index = this.positions.length / 3;
    for (const p of [a, b, c, d]) {
      this.positions.push(...p);
      this.normals.push(nx / length, ny / length, nz / length);
      if (Math.abs(ny) > length * 0.7) this.uvs.push(p[0], p[2]);
      else this.uvs.push(Math.abs(nx) > Math.abs(nz) ? p[2] : p[0], p[1]);
    }
    this.colors.push(...base, ...base, ...top, ...top);
    this.indices.push(index, index + 1, index + 2, index, index + 2, index + 3);
  }

  face(x, y, width, height, z, base, top = base) {
    const l = x - width / 2, r = x + width / 2;
    this.quad([l, y, z], [r, y, z], [r, y + height, z], [l, y + height, z], base, top);
  }

  // Changing the sign of the depth changes a projecting rim into a reveal.
  rim(x, y, width, height, back, front, tint) {
    const l = x - width / 2, r = x + width / 2, h = y + height;
    this.quad([l, y, back], [l, y, front], [l, h, front], [l, h, back], tint);
    this.quad([r, y, front], [r, y, back], [r, h, back], [r, h, front], tint);
    this.quad([l, h, front], [r, h, front], [r, h, back], [l, h, back], tint);
    this.quad([l, y, back], [r, y, back], [r, y, front], [l, y, front], tint);
  }

  panel(x, y, width, height, back, front, tint) {
    this.face(x, y, width, height, front, tint);
    this.rim(x, y, width, height, back, front, tint);
  }

  add(part, x = 0, y = 0, z = 0, tint, rotation = {}) {
    const p = transform(part, { ...rotation, translate: [x, y, z] });
    if (tint) for (let i = 0; i < p.colors.length; i += 4) p.colors.set(tint, i);
    this.parts.push(p);
  }

  solid(x, y, z, width, depth, height, tint) {
    this.add(box("slab", width, depth, height, { color: tint }), x, y, z);
  }

  rod(path, radius, tint, sides = 6) {
    this.parts.push(sweep("rod", path, circle(radius, sides), { color: tint }));
  }

  finish(name) {
    const pieces = this.parts.slice();
    if (this.indices.length) pieces.push(this);
    return merge(name, pieces);
  }
}

function parapet(a, w, d, y, h, t, tint) {
  for (const s of signs) {
    a.solid(0, y, s * (d - t) / 2, w, t, h, tint);
    a.solid(s * (w - t) / 2, y, 0, t, d - 2 * t, h, tint);
  }
}

function doorway(a, x, y, w, h, z, c) {
  a.face(x, y, w, h, z, c.door);
  a.face(x, y + h * 0.76, w * 0.88, h * 0.19, z * 0.9, c.glass, shade(c.glass, 1.45));
  a.panel(x, y + h * 0.71, w, h * 0.05, z, z * 0.48, c.frame);
  for (const s of signs) {
    a.panel(x + s * w * 0.55, y, 0.1 * w, h, 0, -z * 0.65, c.trim);
    for (const row of [0.09, 0.4]) {
      const px = x + s * w * 0.216, py = y + row * h;
      a.panel(px, py, w * 0.37, h * 0.24, z, z * 0.63, shade(c.door, 1.26));
      a.face(px, py + h * 0.02, w * 0.3, h * 0.2, z * 0.58, shade(c.door, 0.74));
    }
  }
  a.panel(x + w * 0.36, y + h * 0.32, w * 0.045, h * 0.08, z, z * 0.28, c.trim);
}

function glazing(a, x, y, w, h, z, c, glass, factory) {
  a.face(x, y, w, h, z, shade(glass, 0.68), shade(glass, 1.22));
  const bar = Math.min(w * 0.048, h * 0.038);
  const rail = y + h * (factory ? 0.68 : 0.48);
  a.face(x, rail, w, bar, z * 0.68, c.frame);
  for (const s of signs) {
    a.face(x + s * (w - bar) / 2, y, bar, h, z * 0.7, c.frame);
  }
  for (const offset of factory ? [-0.25, 0, 0.25] : [0]) {
    a.face(x + w * offset, y, bar * 0.72, h, z * 0.74, c.frame);
  }
  if (factory) a.face(x, y + h * 0.33, w, bar, z * 0.68, c.frame);
  a.face(x, y + h - bar, w, bar, z * 0.62, c.frame);
}

function fanlight(a, x, y, w, rise, m, c, glass) {
  const arc = Array.from({ length: 9 }, (_, i) => Math.PI * i / 8);
  const inner = arc.map(t => [w * 0.5 * Math.cos(t), -rise * Math.sin(t)]);
  const outer = arc.map(t => [(w * 0.5 + m * 0.38) * Math.cos(t), -(rise + m * 0.33) * Math.sin(t)]);
  const rotation = { rotateX: Math.PI / 2 };
  a.add(extrude("fanlight", inner, m * 0.08), x, y, 0, glass, rotation);
  a.add(extrude("voussoirs", outer.concat(inner.reverse()), m * 0.28), x, y, 0, shade(c.wall, 1.24), rotation);
  a.panel(x, y - m * 0.08, w + m * 0.22, m * 0.13, 0, m * 0.29, c.frame);
  a.panel(x, y + rise - m * 0.08, m * 0.49, m * 0.54, 0, m * 0.37, c.trim);
}

// Resolve the bay grid, doorway and lit rooms before choosing a detail level.
function elevation(w, floors, style, front, c, random, lit) {
  const house = style === "rowhouse", factory = style === "works";
  const spacing = factory ? 4.4 : house && front ? 2.25 : 3.05;
  const bays = Math.min(factory ? 12 : 32, Math.max(2, Math.round(w / spacing)));
  const entrance = !house ? Math.floor((bays - 1) / 2) : random() < 0.5 ? 0 : bays - 1;
  const panes = Array.from({ length: bays * floors }, () => {
    const litPane = random() < lit, brightness = 0.68 + random() * 0.54;
    return litPane ? c.light : shade(c.glass, brightness);
  });
  const bricks = Array.from({ length: bays }, () => shade(c.wall, 0.95 + random() * 0.09));
  return { house, factory, front, bays, entrance, panes, bricks };
}

// Leave the aperture out of the wall, then build its four returns, glass and trim.
function facade(w, floors, fh, e, c, { house, factory, front, bays, entrance, panes, bricks }) {
  const a = new Assembly(), pitch = w / bays;
  const m = Math.min(e, pitch * 0.15, fh * 0.1);
  for (let i = 0; i < bays; i++) {
    const x = pitch * (i + 0.5) - w / 2;
    const brick = bricks[i];
    for (let j = 0; j < floors; j++) {
      const y = j * fh, door = front && !j && i === entrance;
      const storefront = !j && !house;
      const width = pitch * (door ? 0.55 : storefront ? 0.71 : factory ? 0.66 : 0.52);
      const offset = fh * (door ? 0.062 : storefront ? 0.12 : 0.225);
      const arch = factory && j === floors - 1 && !door;
      const head = fh * (arch ? 0.71 : factory ? 0.89 : 0.82);
      const height = head - offset;
      const z = -m * (door ? 0.71 : 0.49);
      const pane = panes[j * bays + i];
      const wall = !house && j === 0 && !factory ? c.stone : brick;
      a.face(x, y, pitch, offset, 0, wall);
      a.face(x, y + head, pitch, fh - head, 0, wall);
      for (const s of signs) {
        a.face(x + s * (pitch + width) / 4, y + offset, (pitch - width) / 2, height, 0, wall);
      }
      a.rim(x, y + offset, width, height, 0, z, shade(wall, 0.6));
      if (door) {
        doorway(a, x, y + offset, width, height, z, c);
        a.panel(x, y, width * 1.28, offset * 0.52, 0, e * 0.98, c.stone);
        a.panel(x, y + offset * 0.52, width * 1.19, offset * 0.48, 0, e * 0.64, c.trim);
      } else {
        glazing(a, x, y + offset, width, height, z, c, pane, factory);
        a.panel(x, y + offset - m * 0.34, width + m * 0.8, m * 0.34, 0, m * 0.55, c.trim);
      }
      if (arch) {
        fanlight(a, x, y + head, width, fh * 0.17, m, c, pane);
      } else {
        const length = door ? width * 1.33 : width + m * 0.84;
        const tint = factory ? shade(c.wall, 1.22) : c.trim;
        a.panel(x, y + head, length, m * (door ? 0.62 : 0.43), 0, m * (door ? 0.94 : 0.36), tint);
        if (door || (front && house && j === 1)) {
          a.panel(x, y + head + m * (door ? 0.62 : 0.43), length + m * 0.45, m * 0.19, 0, m * 0.72, c.stone);
        }
      }
      if (j && (factory || (front && house))) {
        const fill = shade(wall, 0.75);
        a.panel(x, y - fh * 0.018, width * 0.95, fh * 0.15, 0, m * 0.16, shade(wall, 1.12));
        a.face(x, y + fh * 0.005, width * 0.83, fh * 0.1, m * 0.17, fill);
      }
    }
  }
  const h = floors * fh;
  for (let i = 0; i <= bays; i++) {
    const end = i === 0 || i === bays;
    if (house && !end) continue;
    const pw = Math.min(pitch * 0.16, m * (factory ? 1.45 : 0.86));
    const x = -w / 2 + pitch * i + (i === 0 ? pw / 2 : i === bays ? -pw / 2 : 0);
    const tint = house ? c.stone : shade(c.wall, 1.12);
    a.panel(x, 0, pw, h, 0, m * 0.38, tint);
    a.panel(x, h - m * 1.45, pw * 1.08, m * 0.68, m * 0.38, m * 0.63, c.trim);
    a.panel(x, 0, pw * 1.09, m * 1.52, m * 0.38, m * 0.67, c.stone);
  }
  if (!house && !factory && floors > 1) a.panel(0, fh - m * 0.41, w, m * 0.48, 0, m * 0.66, c.trim);
  if (front && house) {
    const teeth = Math.max(3, Math.floor(w / (1.22 * m)));
    for (let i = 0; i < teeth; i++) {
      a.panel((i + 0.5) * w / teeth - w / 2, h - 0.84 * m, 0.47 * m, 0.38 * m, 0, 0.49 * m, c.trim);
    }
  }
  return a.finish("facade");
}

// Far elevations use one wall behind colored panes. Curtain walls and
// tall blocks keep the mullions and continuous projecting floor bands.
function flatFacade(w, floors, fh, e, c, { house, front, bays: n, entrance, panes }, detail, glass) {
  const a = new Assembly();
  const pitch = w / n, z = e * 0.14;
  a.face(0, 0, w, floors * fh, 0, shade(c.wall, 0.84), c.wall);
  for (let j = 0; j < floors; j++) {
    const y = j * fh;
    const storefront = !j && !house;
    const dy = (glass || storefront ? 0.095 : 0.235) * fh;
    const height = (glass || storefront ? 0.78 : 0.58) * fh;
    for (let i = 0; i < n; i++) {
      const x = (i + 0.5) * pitch - w / 2;
      const width = (glass ? 0.942 : storefront ? 0.76 : 0.57) * pitch;
      const pane = panes[j * n + i];
      if (front && !j && i === entrance) {
        a.panel(x, 0, pitch * 0.65, fh * 0.79, 0, z, c.door);
        a.face(x, fh * 0.59, pitch * 0.57, fh * 0.16, 2 * z, c.glass);
        a.panel(x, fh * 0.79, pitch * 0.84, e * 0.38, 0, e * 0.91, c.trim);
      } else {
        a.face(x, y + dy, width, height, z, shade(pane, 0.61), shade(pane, 1.21));
        if (detail && front) a.face(x, y + dy, pitch * 0.02, height, z * 1.35, c.frame);
        if (detail && house) {
          a.face(x, y + dy + height * 0.47, width, fh * 0.017, z * 1.38, c.frame);
          a.panel(x, y + dy - e * 0.31, width + e * 0.56, e * 0.31, 0, e * 0.42, c.trim);
        }
      }
    }
    if (!house && detail && j > 0) {
      a.panel(0, y - 0.13 * e, w, 0.32 * e, 0, e * 0.53, glass ? c.metal : c.trim);
    }
  }
  if (detail && !house) {
    for (let i = 1; i < n; i++) {
      a.panel(i * pitch - w / 2, 0, pitch * (glass ? 0.042 : 0.083), fh * floors, 0, e * 0.34, glass ? c.trim : c.stone);
    }
  }
  return a.finish("elevation");
}

function masonry(spec, style, w, d, floors, fh, c, random) {
  const a = new Assembly();
  const h = fh * floors, e = Math.min(0.34, w * 0.045, d * 0.045, fh * 0.1);
  const width = w - 2 * e, depth = d - 2 * e;
  const detail = detailed(spec);
  const glass = spec.material === "glass";
  const curtain = style === "block" && (glass || floors > 9 || (w + d) * floors > 300);
  for (const [length, x, z, rotateY] of [
    [width, 0, depth / 2, 0], [width, 0, -depth / 2, Math.PI],
    [depth, width / 2, 0, Math.PI / 2], [depth, -width / 2, 0, -Math.PI / 2],
  ]) {
    const grid = elevation(length, floors, style, !rotateY, c, random, spec.lit ?? 0.12);
    const secondary = grid.house && !grid.front && w + d > 26;
    const face = !detail || curtain || secondary
      ? flatFacade(length, floors, fh, e, c, grid, detail, glass)
      : facade(length, floors, fh, e, c, grid);
    a.add(face, x, 0, z, undefined, { rotateY });
  }
  a.solid(0, 0, 0, width + e * 0.34, depth + e * 0.34, e * 0.45, c.stone);
  a.solid(0, h - e * 0.5, 0, w - e * 0.53, d - e * 0.53, e * 0.33, c.stone);
  a.solid(0, h - e * 0.17, 0, w, d, e * 0.36, c.trim);
  a.solid(0, h + e * 0.19, 0, w - e * 0.18, d - e * 0.18, e * 0.18, c.roof);
  return { a, e, roofY: h + e * 0.37 };
}

function flatRoof(a, w, d, y, e, c, tall) {
  const h = e * (tall ? 2.3 : 1.35);
  parapet(a, w - e, d - e, y, h, e * 0.62, c.wall);
  parapet(a, w - e * 0.69, d - e * 0.69, y + h, e * 0.29, e * 0.94, c.trim);
}

function gable(a, w, d, y, e, c) {
  const x = w / 2, rise = Math.min(w * 0.34, e * 8);
  const rotation = { rotateX: Math.PI / 2 };
  const end = [[-x, 0], [0, -rise], [x, 0]];
  a.add(extrude("end walls", end, d - 2 * e), 0, y, -d / 2 + e, c.wall, rotation);
  const tile = [[-x, 0], [0, -rise], [x, 0], [x, -e * 0.45], [0, -rise - e * 0.45], [-x, -e * 0.45]];
  a.add(extrude("pitched roof", tile, d), 0, y, -d / 2, c.roof, rotation);
  a.solid(0, y + rise + 0.36 * e, 0, 0.7 * e, d, 0.32 * e, c.metal);
  const z = d / 2 - e;
  a.add(cylinder("oculus", e * 1.43, e * 1.43, e * 0.35, 16), 0, y + rise * 0.36, z, c.trim, rotation);
  a.add(cylinder("vent", e, e, e * 0.15, 16), 0, y + rise * 0.36, z + 0.35 * e, c.frame, rotation);
}

function mansard(a, w, d, y, e, c, detail) {
  const rise = e * 6.6, x = w / 2 - e * 0.28, z = d / 2 - e * 0.28;
  const pitch = [[-x, -z], [x, -z], [x, z], [-x, z]];
  a.add(extrude("mansard", pitch, rise, { topScale: 0.73 }), 0, y, 0, c.roof);
  a.solid(0, y + rise, 0, x * 1.52, z * 1.52, 0.38 * e, c.metal);
  if (!detail) return;
  const n = Math.max(2, Math.round(w / 2.8));
  for (let i = 0; i < n; i++) {
    const px = (i - (n - 1) / 2) * 1.37 * x / n;
    const size = Math.min(3.1 * e, x / n);
    const front = z * 0.99;
    a.solid(px, y + 0.026 * rise, front - z * 0.12, size, z * 0.24, rise * 0.64, c.trim);
    a.solid(px, y + rise * 0.666, front - z * 0.118, size * 1.18, z * 0.251, e * 0.41, c.metal);
    a.face(px, y + rise * 0.12, size * 0.76, rise * 0.46, front + e * 0.04, c.frame, c.glass);
    a.face(px, y + rise * 0.12, e * 0.16, rise * 0.46, front + e * 0.07, c.trim);
  }
}

export function rowhouse(spec = {}) {
  const { width: w = 7.2, depth: d = 12 } = spec;
  dimensions(w, d);
  const [floors, fh] = levels(spec, 4, 3.2);
  const random = randomSource(spec.seed);
  const roof = spec.roof ?? (spec.material ? ["flat", "flat", "mansard", "gable"][Math.floor(random() * 4)] : "flat");
  const c = buildingPalette(spec);
  const { a, e, roofY: y } = masonry(spec, "rowhouse", w, d, floors, fh, c, random);
  if (roof === "flat") flatRoof(a, w, d, y, e, c, false);
  else if (roof === "gable") gable(a, w, d, y, e, c);
  else if (roof === "mansard") mansard(a, w, d, y, e, c, detailed(spec));
  else throw new RangeError("Unknown roof style");
  if (spec.chimney ?? random() < 0.67) {
    const x = w * 0.31, z = -d * 0.22;
    const height = e * (roof === "flat" ? 4.4 : roof === "gable" ? 6.9 : 9.6);
    a.solid(x, y, z, e * 1.9, e * 2.75, height, shade(c.wall, 0.87));
    a.solid(x, y + height, z, e * 2.24, e * 3.08, e * 0.45, c.stone);
    if (detailed(spec)) for (const s of signs) {
      a.add(cylinder("flue", e * 0.39, e * 0.49, e * 0.94, 8), x, y + height + e * 0.45, z + s * 0.68 * e, c.wall);
    }
  }
  return a.finish(spec.name ?? "rowhouse");
}

export function waterTower(spec = {}) {
  const { radius: r = 1.65, height: h = 6.6 } = spec;
  dimensions(r, h);
  const c = palette(spec), a = new Assembly(), random = randomSource(spec.seed);
  const detail = detailed(spec), n = detail ? 20 : 10, t = Math.min(r, h / 3);
  const y = h * 0.34, end = h * 0.81;
  for (const x of signs) {
    for (const z of signs) {
      a.solid(x * 0.52 * r, 0, z * 0.52 * r, t * 0.22, t * 0.22, h * 0.035, c.stone);
      a.solid(x * 0.52 * r, h * 0.035, z * 0.52 * r, t * 0.112, t * 0.112, h * 0.295, c.metal);
      if (detail) {
        a.rod([[x * 0.52 * r, h * 0.046, z * 0.54 * r], [-x * 0.52 * r, h * 0.31, z * 0.54 * r]], t * 0.032, c.frame, 4);
        a.rod([[x * 0.54 * r, h * 0.046, z * 0.52 * r], [x * 0.54 * r, h * 0.31, -z * 0.52 * r]], t * 0.032, c.frame, 4);
      }
    }
    a.solid(x * 0.52 * r, h * 0.3, 0, t * 0.16, 1.43 * r, h * 0.04, c.metal);
  }
  const staves = Array.from({ length: n }, () => shade(c.wood, 0.76 + random() * 0.43));
  const tank = cylinder("cistern", r * 0.88, r * 0.87, end - y, n);
  paint(tank, ({ triangle, normal }) => Math.abs(normal[1]) > 0.9 ? c.frame : staves[Math.floor((triangle - n) / 2)]);
  a.add(tank, 0, y);
  for (const f of detail ? [0.06, 0.19, 0.43, 0.72, 0.93] : [0.15, 0.84]) {
    const band = lathe("hoop", [[r * 0.86, 0], [r * 0.895, 0], [r * 0.895, h * 0.009], [r * 0.86, h * 0.009]], n);
    a.add(band, 0, y + (end - y) * f, 0, c.frame);
  }
  a.add(cylinder("eave", r, r, h * 0.022, n), 0, end, 0, c.metal);
  a.add(cylinder("cap", 0, r, h * 0.168, n), 0, h * 0.832, 0, c.roof);
  if (detail) {
    for (const s of signs) a.solid(s * r * 0.12, 0, r * 0.932, t * 0.027, t * 0.038, end, c.metal);
    for (let i = 0; i < 15; i++) a.solid(0, end * (i + 0.5) / 15, r * 0.932, r * 0.24, t * 0.033, t * 0.024, c.metal);
    a.add(cylinder("riser", t * 0.08, t * 0.08, y, 8), 0, 0, 0, c.metal);
  }
  return a.finish(spec.name ?? "water-tower");
}

export function block(spec = {}) {
  const { width: w = 21, depth: d = 16 } = spec;
  dimensions(w, d);
  const [floors, fh] = levels(spec, 6, 3.25);
  const c = buildingPalette(spec, { wall: "#bd8666", trim: "#e1d3bd" });
  if (spec.material === "steel" && Math.max(w, d) < 4) {
    const pier = new Assembly(), h = floors * fh;
    pier.solid(0, 0, 0, w, d, h * 0.06, c.stone);
    pier.solid(0, h * 0.06, 0, w * 0.83, d * 0.83, h * 0.9, c.metal);
    pier.solid(0, h * 0.96, 0, w, d, h * 0.04, c.trim);
    return pier.finish(spec.name ?? "pier");
  }
  const { a, e, roofY: y } = masonry(spec, "block", w, d, floors, fh, c, randomSource(spec.seed));
  flatRoof(a, w, d, y, e, c, true);
  const u = Math.min(fh, w * 0.17, d * 0.2);
  const x = -0.21 * w, z = -0.16 * d;
  a.solid(x, y, z, u * 1.64, u * 1.2, u * 0.81, shade(c.wall, 0.82));
  a.solid(x, y + u * 0.81, z, u * 1.73, u * 1.29, u * 0.054, c.metal);
  a.panel(x - u * 0.29, y, u * 0.34, u * 0.68, z + u * 0.6, z + u * 0.62, c.frame);
  a.panel(x + u * 0.32, y + u * 0.38, u * 0.32, u * 0.23, z + u * 0.6, z + u * 0.63, c.roof);
  if (detailed(spec)) {
    for (let i = 0; i < 4; i++) {
      a.face(x + u * 0.32, y + u * (0.414 + i * 0.047), u * 0.29, u * 0.012, z + u * 0.635, c.stone);
    }
  }
  for (const p of detailed(spec) ? [-0.27, -0.12, 0.03] : [-0.18]) {
    const v = p * w;
    a.solid(v, y, d * 0.22, u * 0.55, u * 0.72, u * 0.29, c.stone);
    a.add(cylinder("fan", u * 0.2, u * 0.2, u * 0.043, 10), v, y + u * 0.29, d * 0.22, c.metal);
    if (detailed(spec)) {
      for (const s of [-1, 0, 1]) a.solid(v + u * 0.09 * s, y + u * 0.333, d * 0.22, u * 0.014, u * 0.34, u * 0.012, c.stone);
    }
  }
  if (spec.waterTower ?? (!spec.material || spec.material === "brick")) {
    const tower = waterTower({ radius: u * 0.52, height: u * 2.08, seed: spec.seed, detail: spec.detail, palette: c });
    a.add(tower, w * 0.24, y, -d * 0.1);
  }
  return a.finish(spec.name ?? "block");
}

// Fit the irregular crown without changing the requested planting envelope.
function fitTree(part, radius, height) {
  const { min, max } = bounds(part);
  const scale = [2 * radius / (max[0] - min[0]), height / max[1], 2 * radius / (max[2] - min[2])];
  return transform(part, { scale, translate: [0, 1, 2].map(i => i === 1 ? 0 : -(min[i] + max[i]) * scale[i] / 2) });
}

export function streetTree(spec = {}) {
  const { height: h = 7.5, radius: r = h * 0.29 } = spec;
  dimensions(h, r);
  const a = new Assembly(), c = palette(spec), random = randomSource(spec.seed);
  const detail = detailed(spec), n = detail ? 8 : 5;
  const trunk = Math.min(r * 0.082, h * 0.024);
  a.add(lathe("trunk", [[0, 0], [trunk * 1.42, 0], [trunk, h * 0.09], [trunk * 0.75, h * 0.39],
    [trunk * 0.32, h * 0.69], [0, h * 0.7]], n), 0, 0, 0, c.bark);

  const shape = [[0, -0.91], [0.74, -0.57], [1, 0.08], [0.67, 0.69], [0, 1]];
  const leaf = lathe("foliage", shape, n);
  const phase = random() * TAU;
  const clusters = detail ? 11 : 5;
  for (let i = 0; i < clusters; i++) {
    const top = i === clusters - 1, upper = i >= clusters * 0.53;
    const angle = phase + i * 2.4;
    const reach = top ? 0 : (upper ? 0.35 : 0.59) * r * (0.82 + random() * 0.33);
    const x = Math.cos(angle) * reach, z = Math.sin(angle) * reach;
    const y = h * (top ? 0.86 : (upper ? 0.7 : 0.54) + 0.11 * random());
    if (!upper && !top) {
      const fork = y - h * (0.21 + 0.08 * random());
      a.rod([[0, fork, 0], [x * 0.65, fork + h * 0.093, z * 0.65], [x, y, z]], trunk * 0.43, c.bark, 5);
      if (detail) {
        a.rod([[x * 0.65, fork + h * 0.093, z * 0.65], [x - z * 0.45, y, z + x * 0.45]], trunk * 0.26, c.bark, 4);
      }
    }
    const size = r * (detail ? 0.49 : 0.67) * (0.88 + 0.28 * random());
    const tint = shade(c.leaf, (upper ? 1.04 : 0.83) * (0.88 + 0.27 * random()));
    const patches = Array.from({ length: leaf.indices.length / 3 }, () => 0.94 + random() * 0.12);
    const cluster = paint(transform(leaf, {}), ({ position, triangle }) =>
      shade(tint, (0.91 + 0.29 * position[1]) * patches[triangle]));
    a.add(cluster, x, y, z, undefined, {
      scale: [size, h * (0.15 + random() * 0.056), size * 0.92],
      rotateX: 0.38 * (random() - 0.5), rotateY: angle, rotateZ: 0.44 * (random() - 0.5),
    });
  }
  return fitTree(a.finish(spec.name ?? "street-tree"), r, h);
}

export function streetLamp(spec = {}) {
  const { height: h = 4.2 } = spec;
  dimensions(h);
  const a = new Assembly(), c = palette(spec, { metal: "#344445" });
  const detail = detailed(spec), n = 8;
  const post = detail
    ? [[0, 0], [0.052, 0], [0.052, 0.018], [0.041, 0.026], [0.034, 0.144],
      [0.034, 0.165], [0.021, 0.188], [0.015, 0.2], [0.011, 0.68], [0.019, 0.71],
      [0.014, 0.74], [0.038, 0.765], [0.039, 0.784], [0, 0.784]]
    : [[0, 0], [0.05, 0], [0.034, 0.16], [0.015, 0.2], [0.012, 0.74], [0.04, 0.784], [0, 0.784]];
  a.add(lathe("post", post, n), 0, 0, 0, c.metal);
  const glass = cylinder("lantern", 0.059, 0.036, 0.116, 8);
  paint(glass, ({ position }) => shade(c.light, 0.91 + position[1] * 1.85));
  a.add(glass, 0, 0.784, 0);
  if (detail) {
    for (const [x, z] of circle(1, 8)) {
      a.rod([[x * 0.036, 0.783, z * 0.036], [x * 0.059, 0.901, z * 0.059]], 0.0036, c.metal, 4);
    }
    for (const [r, y] of [[0.037, 0.143], [0.021, 0.706], [0.042, 0.777]]) {
      a.add(cylinder("collar", r, r, 0.009, n), 0, y, 0, shade(c.trim, 0.76));
    }
  }
  a.add(lathe("hood", [[0, 0.9], [0.069, 0.9], [0.069, 0.91], [0.024, 0.953],
    [0.011, 0.96], [0.014, 0.979], [0, 1]], 8), 0, 0, 0, c.metal);
  return transform(a.finish(spec.name ?? "street-lamp"), { scale: h });
}

function plane(spec, kind) {
  const { width = 40, depth = 40 } = spec;
  dimensions(width, depth);
  const a = new Assembly(), x = width / 2, z = depth / 2;
  const tint = spec.color == null ? palette(spec)[kind] : color(spec.color);
  a.quad([-x, 0, z], [x, 0, z], [x, 0, -z], [-x, 0, -z], tint);
  return projectUV(a.finish(spec.name ?? kind), { plane: "xz" });
}

export function groundPlane(spec = {}) {
  return plane(spec, "ground");
}

export function waterPlane(spec = {}) {
  return plane(spec, "water");
}

// Two stepped quarter ellipses meet at the ridge. Each tier has a vertical
// riser, a sloping run of glass, a horizontal rail and a pair of end lights.
function vault(a, half, y, radius, rise, tiers, c, detail, random) {
  const t = Math.min(radius * 0.013, rise / (tiers * 3), half * 0.011);
  const panes = detail ? Math.max(5, Math.min(22, Math.round(half * 0.87))) : 4;
  const section = Array.from({ length: tiers + 1 }, (_, i) => {
    const angle = i * Math.PI / (2 * tiers);
    return { y: y + rise * Math.sin(angle), z: Math.max(t, radius * Math.cos(angle)) };
  });
  for (let i = 0; i < tiers; i++) {
    const lo = section[i], hi = section[i + 1];
    const step = lo.y + (hi.y - lo.y) * 0.21;
    const tint = shade(c.glass, 0.87 + 0.34 * (i / tiers));
    const rail = lo.y + Math.min(t * 0.89, (step - lo.y) * 0.75);
    for (const s of signs) {
      const z = s * lo.z, next = s * hi.z, x = s * half;
      a.quad([-x, lo.y, z], [x, lo.y, z], [x, rail, z], [-x, rail, z], c.metal);
      // Size panes between ribs. Overlapping strips would occlude every
      // corner of the glazing when baking vertex lighting.
      let edge = -x;
      for (let j = 0; j <= panes; j++) {
        const mid = x * (2 * j / panes - 1), width = s * t * (j % 3 === 0 ? 0.88 : 0.51);
        const l = j ? mid - width : -x, r = j === panes ? x : mid + width;
        if (j) {
          const glass = shade(tint, 0.88 + random() * 0.2);
          a.quad([edge, rail, z], [l, rail, z], [l, step, z], [edge, step, z], shade(glass, 0.69));
          a.quad([edge, step, z], [l, step, z], [l, hi.y, next], [edge, hi.y, next], glass, shade(glass, 1.12));
        }
        a.quad([l, rail, z], [r, rail, z], [r, step, z], [l, step, z], c.metal);
        a.quad([l, step, z], [r, step, z], [r, hi.y, next], [l, hi.y, next], c.metal);
        edge = r;
      }
      a.quad([x, lo.y, z], [x, lo.y, -z], [x, rail, -z], [x, rail, z], c.metal);
      a.quad([x, rail, z], [x, rail, -z], [x, step, -z], [x, step, z], shade(tint, 0.77));
      a.quad([x, step, z], [x, step, -z], [x, hi.y, -next], [x, hi.y, next], shade(tint, 0.95));
    }
  }
  a.solid(0, y + rise, 0, 2 * half + 2 * t, 2 * t, t, c.metal);
  if (detail) {
    for (const s of signs) {
      const x = s * (half + 0.55 * t);
      for (let i = 1; i < 10; i++) {
        const angle = i * Math.PI / 10;
        a.rod([[x, y, 0], [x, y + rise * Math.sin(angle), radius * Math.cos(angle)]], t * 0.46, c.metal, 4);
      }
      a.add(cylinder("hub", t * 3.3, t * 3.3, t * 2.1, 12), x - t, y, 0, c.trim, { rotateZ: -Math.PI / 2 });
    }
  }
}

export function vaultDomeWorks(spec = {}) {
  const { tiers = 9, radius = spec.depth ? spec.depth * 0.405 : 8.5 } = spec;
  const { width: w = radius * 4.7, depth: d = radius * 2.45 } = spec;
  const h = spec.baseHeight ?? spec.height ?? radius * 2.3;
  dimensions(w, d, h, radius);
  count(tiers);
  const floors = count(spec.floors ?? Math.max(2, Math.min(7, Math.round(h / 4.6))));
  const c = palette(spec, { wall: "#9c513c", glass: "#6aa6b5", metal: "#455f68" });
  const random = randomSource(spec.seed);
  const { a, e, roofY: y } = masonry(spec, "works", w, d, floors, h / floors, c, random);
  flatRoof(a, w, d, y, e, c, false);
  if (spec.palette?.glass?.length !== 4) c.glass[3] = 0.21;
  const r = Math.min(radius, d * 0.444);
  const half = w * 0.378, curb = Math.min(r * 0.16, h * 0.085);
  const rise = spec.vaultHeight != null ? spec.vaultHeight - curb : r * 0.89;
  dimensions(rise);
  a.solid(0, y, 0, half * 2, r * 2, curb, shade(c.glass, 0.74));
  a.solid(0, y + curb * 0.8, 0, half * 2 + e, r * 2 + e * 0.4, curb * 0.22, c.metal);
  vault(a, half, y + curb, r, rise, tiers, c, detailed(spec), random);
  for (const sx of signs) {
    for (const sz of signs) {
      const x = sx * w * 0.432, z = sz * d * 0.38;
      a.solid(x, y, z, w * 0.085, d * 0.145, curb * 1.27, c.wall);
      a.solid(x, y + curb * 1.27, z, w * 0.094, d * 0.157, curb * 0.16, c.trim);
      if (spec.stack !== false && sx < 0 && sz < 0) {
        const size = Math.min(0.037 * w, 0.056 * d);
        const top = y + curb * 1.43;
        a.add(cylinder("stack", 0.64 * size, size, rise * 1.24, 16), x, top, z, c.wall);
        for (const f of [0.21, 0.75, 1.14, 1.2]) {
          const collar = size * (1.08 - 0.29 * f);
          a.add(cylinder("collar", collar, collar, rise * 0.037, 16), x, top + rise * f, z, c.stone);
        }
        a.add(cylinder("flue", size * 0.52, size * 0.52, rise * 0.022, 16), x, top + rise * 1.24, z, c.frame);
      }
    }
  }
  return a.finish(spec.name ?? "vault-dome-works");
}

// Solve rise = a (cosh(run / a) - 1) for the catenary scale. Express the
// height as a ratio of squared half-angle sines to retain shallow sags.
function catenary(run, rise) {
  const ratio = k => 2 * Math.sinh(k / 2) ** 2 / k;
  let lo = 0, hi = 1;
  while (ratio(hi) < rise / run) hi *= 2;
  for (let i = 0; i < 48; i++) {
    const k = (lo + hi) / 2;
    if (ratio(k) < rise / run) lo = k;
    else hi = k;
  }
  return distance => rise * (Math.sinh(hi * distance / (2 * run)) / Math.sinh(hi / 2)) ** 2;
}

function bridgeTower(a, x, w, h, deck, thickness, c, detail) {
  const leg = Math.min(w * 0.105, h * 0.05), z = w * 0.422;
  const rise = h - deck;
  a.solid(x, 0, 0, 3.6 * leg, w, h * 0.068, c.stone);
  a.solid(x, h * 0.068, 0, 3.82 * leg, w, h * 0.021, c.trim);
  for (const s of signs) {
    a.add(box("pylon", 1.74 * leg, leg, h * 0.851, { topScale: 0.76 }), x, h * 0.089, s * z, c.metal);
    a.solid(x, h * 0.94, z * s, leg * 1.72, leg * 1.12, h * 0.045, shade(c.metal, 1.34));
    a.solid(x, h * 0.985, z * s, leg * 1.46, leg * 0.96, h * 0.015, c.frame);
    if (detail) {
      for (const offset of signs) {
        const from = [x + leg * offset * 0.77, h * 0.089, s * (z + leg * 0.47)];
        const to = [x + leg * offset * 0.59, h * 0.94, s * (z + leg * 0.36)];
        a.rod([from, to], leg * 0.114, shade(c.metal, 1.36), 4);
      }
    }
  }
  const levels = [h * 0.09, deck - thickness * 1.75, deck + rise * 0.34, deck + rise * 0.63, h * 0.926];
  for (let i = 1; i < levels.length; i++) {
    const y = levels[i];
    a.solid(x, y - leg * 0.46, 0, 1.28 * leg, 2 * z, leg * 0.88, c.metal);
    if (detail) a.solid(x, y + leg * 0.4, 0, leg * 1.41, 2 * z, 0.14 * leg, shade(c.metal, 1.48));
    if (i === 2) continue; // Keep the deck portal open.
    for (const s of signs) {
      a.rod([[x, levels[i - 1], s * z], [x, y, -s * z]], leg * 0.31, c.metal, 4);
    }
  }
}

function bridgeDeck(a, span, w, y, thickness, c, detail) {
  const t = thickness;
  a.solid(0, y - t, 0, span, w * 0.96, t, c.roof);
  for (const s of signs) {
    a.solid(0, y, s * w * 0.402, span, w * 0.155, t * 0.19, c.stone);
    a.solid(0, y + t * 0.19, s * w * 0.469, span, w * 0.022, t * 0.52, c.metal);
    a.solid(0, y - t * 2.22, s * w * 0.392, span, w * 0.075, t * 0.31, c.metal);
    a.solid(0, y - t * 0.45, s * w * 0.477, span, w * 0.03, t * 0.39, shade(c.metal, 1.45));
  }
  const bays = Math.min(72, Math.max(16, Math.ceil(span / w * (detail ? 4 : 1.5))));
  for (let i = 0; i < bays; i++) {
    const l = (span - 0.3 * t) * (i / bays - 0.5), r = (span - 0.3 * t) * ((i + 1) / bays - 0.5);
    const low = y - 2.04 * t, high = y - 0.93 * t;
    for (const s of signs) {
      const z = s * w * 0.402;
      a.rod([[l, i % 2 ? low : high, z], [r, i % 2 ? high : low, z]], 0.145 * t, c.metal, 4);
    }
    if (detail) {
      const end = (r + l) * 0.5, z = w * 0.006, top = y + t * 0.008;
      a.quad([l, top, z], [end, top, z], [end, top, -z], [l, top, -z], c.trim);
      if (i % 2) a.solid(l, y - t * 2.09, 0, t * 0.32, w * 0.84, t * 0.33, c.frame);
    }
  }
}

export function suspensionBridge(spec = {}) {
  const { span = 168, width: w = spec.deckWidth ?? 14, towerHeight: h = 38, deckHeight: deck = 0.36 * h } = spec;
  dimensions(span, w, h, deck);
  if (deck <= 0.2 * h || deck >= 0.7 * h) throw new RangeError("Deck must clear the piers and saddles");
  const a = new Assembly(), detail = detailed(spec);
  const c = palette(spec, { metal: "#49717a", frame: "#2e4852", roof: "#626970", stone: "#aba493" });
  const t = Math.min(w * 0.087, h * 0.038, span * 0.012);
  const tower = span * 0.283, end = span * 0.487;
  const saddle = h * 0.965, low = deck + 0.126 * (h - deck), anchor = deck + t * 0.86;
  const central = catenary(tower, saddle - low);
  const side = catenary(end - tower, saddle - anchor);
  const cableRadius = Math.min(w * 0.043, Math.max(t * 0.17, span * 0.00105));
  bridgeDeck(a, span, w, deck, t, c, detail);
  for (const s of signs) {
    bridgeTower(a, s * tower, w, h, deck, t, c, detail);
    const z = s * w * 0.422;
    for (const dir of signs) {
      a.solid(dir * end, deck, z, span * 0.021, w * 0.095, t * 1.12, c.metal);
    }
    const run = (left, right, steps, height) => {
      const cable = [];
      for (let i = 0; i <= steps; i++) {
        const x = left + (right - left) * i / steps, y = height(x);
        cable.push([x, y, z]);
        if (i && i < steps && i % 2 === 0) {
          a.rod([[x, deck + t * 0.14, z], [x, y, z]], cableRadius * 0.43, c.frame, 4);
        }
      }
      a.rod(cable, cableRadius, c.metal, detail ? 8 : 5);
    };
    run(-tower, tower, detail ? 56 : 28, x => low + central(x));
    const approach = x => anchor + side(end - Math.abs(x));
    run(-end, -tower, detail ? 20 : 10, approach);
    run(tower, end, detail ? 20 : 10, approach);
  }
  return a.finish(spec.name ?? "suspension-bridge");
}
