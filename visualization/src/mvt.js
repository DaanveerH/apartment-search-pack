// Just enough of a Mapbox Vector Tile reader for polygons and lines of chosen layers.
const text = new TextDecoder();

function fields(buf, pos, end, visit) {
  const r = { pos };
  const varint = () => {
    let v = 0, m = 1, b;
    do { b = buf[r.pos++]; v += (b & 127) * m; m *= 128; } while (b > 127);
    return v;
  };
  while (r.pos < end) {
    const key = varint(), tag = Math.floor(key / 8), type = key % 8;
    if (type === 0) visit(tag, varint());
    else if (type === 2) { const n = varint(), s = r.pos; r.pos += n; visit(tag, s, s + n); }
    else if (type === 5) { visit(tag, r.pos); r.pos += 4; }
    else if (type === 1) { visit(tag, r.pos); r.pos += 8; }
    else throw new Error('Unreadable map tile');
  }
}

function packed(buf, s, e) {
  const out = [];
  while (s < e) {
    let v = 0, m = 1, b;
    do { b = buf[s++]; v += (b & 127) * m; m *= 128; } while (b > 127);
    out.push(v);
  }
  return out;
}

function value(buf, s, e) {
  const dv = new DataView(buf.buffer, buf.byteOffset);
  let v = null;
  fields(buf, s, e, (tag, a, b) => {
    if (tag === 1) v = text.decode(buf.subarray(a, b));
    else if (tag === 2) v = dv.getFloat32(a, true);
    else if (tag === 3) v = dv.getFloat64(a, true);
    else if (tag === 4 || tag === 5) v = a;
    else if (tag === 6) v = a % 2 ? -(a + 1) / 2 : a / 2;
    else if (tag === 7) v = !!a;
  });
  return v;
}

function rings(cmds) {
  const out = [];
  let i = 0, x = 0, y = 0, cur = null;
  const zz = (n) => (n % 2 ? -(n + 1) / 2 : n / 2);
  while (i < cmds.length) {
    const c = cmds[i++], op = c & 7, n = c >>> 3;
    if (op === 7) continue;
    for (let k = 0; k < n; k++) {
      x += zz(cmds[i++]); y += zz(cmds[i++]);
      if (op === 1) out.push((cur = []));
      cur.push([x, y]);
    }
  }
  return out;
}

// Calls visit(layerName, extent, props, lines) for each feature in the wanted layers.
export function readTile(buf, wanted, visit) {
  fields(buf, 0, buf.length, (tag, s, e) => {
    if (tag !== 3) return;
    let name = '', extent = 4096;
    const keys = [], vals = [], feats = [];
    fields(buf, s, e, (t, a, b) => {
      if (t === 1) name = text.decode(buf.subarray(a, b));
      else if (t === 2) feats.push([a, b]);
      else if (t === 3) keys.push(text.decode(buf.subarray(a, b)));
      else if (t === 4) vals.push([a, b]);
      else if (t === 5) extent = a;
    });
    if (!wanted.includes(name)) return;
    const V = vals.map(([a, b]) => value(buf, a, b));
    for (const [a, b] of feats) {
      const props = {};
      let geom = null;
      fields(buf, a, b, (t, p, q) => {
        if (t === 2) { const g = packed(buf, p, q); for (let i = 0; i < g.length; i += 2) props[keys[g[i]]] = V[g[i + 1]]; }
        else if (t === 4) geom = packed(buf, p, q);
      });
      if (geom) visit(name, extent, props, rings(geom));
    }
  });
}
