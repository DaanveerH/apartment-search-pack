const clamp = x => Math.max(0, Math.min(1, x));
const read = (buffer, i, size) => Array.from(buffer.subarray(i * size, (i + 1) * size));

// Callbacks see the original mesh throughout. Keep the existing index wherever
// possible and duplicate only the vertices with conflicting corner colors.
export function paint(part, fn, filter) {
  const { positions, normals, uvs, colors, indices } = part;
  const count = positions.length / 3;
  const seen = new Uint8Array(count);
  const painted = colors.slice();
  const copies = [], variants = new Map();
  const result = indices.slice();
  for (let k = 0; k < indices.length; k++) {
    const i = indices[k];
    const corner = {
      position: read(positions, i, 3), normal: read(normals, i, 3),
      uv: read(uvs, i, 2), color: read(colors, i, 4),
      triangle: Math.floor(k / 3), corner: k % 3,
    };
    const rgba = !filter || filter(corner) ? fn(corner) : corner.color;
    if (rgba?.length !== 4 || !rgba.every(Number.isFinite)) throw new TypeError("Expected an RGBA color");
    const color = rgba.map(x => Math.fround(clamp(x)));
    if (!seen[i]) {
      seen[i] = 1;
      painted.set(color, i * 4);
    } else if (color.some((x, j) => x !== painted[i * 4 + j])) {
      if (!variants.has(i)) variants.set(i, []);
      const alternatives = variants.get(i);
      let other = alternatives.find(c => color.every((x, j) => x === c.color[j]));
      if (!other) {
        other = { i, color, index: count + copies.length };
        alternatives.push(other);
        copies.push(other);
      }
      result[k] = other.index;
    }
  }
  if (!copies.length) {
    colors.set(painted);
    return part;
  }
  function expand(values, size) {
    const out = new Float32Array((count + copies.length) * size);
    out.set(values);
    for (const { i, index, color } of copies) {
      out.set(size === 4 ? color : values.subarray(i * size, i * size + size), index * size);
    }
    return out;
  }
  part.positions = expand(positions, 3);
  part.normals = expand(normals, 3);
  part.uvs = expand(uvs, 2);
  part.colors = expand(painted, 4);
  part.indices = result;
  return part;
}

export function projectUV(part, { scaleU = 1, scaleV = 1, plane = "xz" } = {}) {
  if (!["xz", "xy", "yz"].includes(plane) || ![scaleU, scaleV].every(Number.isFinite)) {
    throw new RangeError("Invalid UV projection");
  }
  const u = plane === "yz" ? 1 : 0, v = plane === "xy" ? 1 : 2;
  for (let i = 0, j = 0; i < part.positions.length; i += 3, j += 2) {
    part.uvs[j] = part.positions[i + u] * scaleU;
    part.uvs[j + 1] = part.positions[i + v] * scaleV;
  }
  return part;
}

// A bounding volume hierarchy keeps a short AO ray local even on a street
// merged into one Part. Store the triangle origin and its two edges once.
function hierarchy(parts) {
  const count = parts.reduce((n, p) => n + p.indices.length / 3, 0);
  const triangles = new Float64Array(count * 9);
  const bounds = new Float64Array(count * 6);
  const ids = new Uint32Array(count);
  let t = 0;
  for (const { positions, indices } of parts) {
    for (let i = 0; i < indices.length; i += 3, t++) {
      ids[t] = t;
      for (let j = 0; j < 3; j++) {
        const a = positions[indices[i] * 3 + j], b = positions[indices[i + 1] * 3 + j];
        const c = positions[indices[i + 2] * 3 + j];
        triangles[t * 9 + j] = a;
        triangles[t * 9 + j + 3] = b - a;
        triangles[t * 9 + j + 6] = c - a;
        bounds[t * 6 + j] = Math.min(a, b, c);
        bounds[t * 6 + j + 3] = Math.max(a, b, c);
      }
    }
  }

  function build(start, end) {
    const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
    for (let i = start; i < end; i++) {
      const k = ids[i] * 6;
      for (let j = 0; j < 3; j++) {
        min[j] = Math.min(min[j], bounds[k + j]);
        max[j] = Math.max(max[j], bounds[k + j + 3]);
      }
    }
    const node = { min, max, start, end };
    if (end - start <= 8) return node;
    const extent = max.map((x, i) => x - min[i]);
    const axis = extent.indexOf(Math.max(...extent));
    const split = min[axis] + max[axis];
    let mid = start;
    for (let i = start; i < end; i++) {
      const k = ids[i] * 6 + axis;
      if (bounds[k] + bounds[k + 3] < split) {
        const id = ids[i];
        ids[i] = ids[mid];
        ids[mid++] = id;
      }
    }
    if (mid === start || mid === end) mid = Math.floor((start + end) / 2);
    node.left = build(start, mid);
    node.right = build(mid, end);
    return node;
  }
  return { root: build(0, count), ids, triangles };
}

// Two-sided ray/triangle test. A hit past the requested radius is irrelevant.
function hitTriangle(ray, data, i) {
  const ex = data[i + 3], ey = data[i + 4], ez = data[i + 5];
  const fx = data[i + 6], fy = data[i + 7], fz = data[i + 8];
  const [x, y, z] = ray.direction;
  const px = y * fz - z * fy, py = z * fx - x * fz, pz = x * fy - y * fx;
  const det = ex * px + ey * py + ez * pz;
  if (Math.abs(det) < 1e-12) return false;
  const ax = ray.origin[0] - data[i], ay = ray.origin[1] - data[i + 1], az = ray.origin[2] - data[i + 2];
  const u = (ax * px + ay * py + az * pz) / det;
  if (u < 0 || u > 1) return false;
  const qx = ay * ez - az * ey, qy = az * ex - ax * ez, qz = ax * ey - ay * ex;
  const v = (x * qx + y * qy + z * qz) / det;
  if (v < 0 || u + v > 1) return false;
  const distance = (fx * qx + fy * qy + fz * qz) / det;
  return distance > 0 && distance <= ray.radius;
}

function blocked(tree, node, ray) {
  let near = 0, far = ray.radius;
  for (let i = 0; i < 3; i++) {
    const a = (node.min[i] - ray.origin[i]) * ray.inverse[i];
    const b = (node.max[i] - ray.origin[i]) * ray.inverse[i];
    near = Math.max(near, Math.min(a, b));
    far = Math.min(far, Math.max(a, b));
    if (near > far) return false;
  }
  if (node.left) return blocked(tree, node.left, ray) || blocked(tree, node.right, ray);
  for (let i = node.start; i < node.end; i++) {
    if (hitTriangle(ray, tree.triangles, tree.ids[i] * 9)) return true;
  }
  return false;
}

export function bakeVertexAO(part, { radius = 2, samples = 16, occluders = [part] } = {}) {
  if (!Number.isFinite(radius) || radius <= 0 || !Number.isInteger(samples) || samples < 1) {
    throw new RangeError("Expected a positive radius and sample count");
  }
  const tree = hierarchy(Array.isArray(occluders) ? occluders : [occluders]);
  const ao = new Float32Array(part.positions.length / 3);
  if (!tree.ids.length) return ao.fill(1);
  // A golden-angle disk lifted onto the hemisphere gives cosine-weighted rays.
  const rays = Array.from({ length: samples }, (_, i) => {
    const r = Math.sqrt((i + 0.5) / samples), angle = Math.PI * (3 - Math.sqrt(5)) * i;
    return [r * Math.cos(angle), r * Math.sin(angle), Math.sqrt(1 - r * r)];
  });
  const ray = { origin: [0, 0, 0], direction: [0, 0, 0], inverse: [0, 0, 0], radius };
  const bias = Math.min(1e-4, radius * 1e-5);
  for (let i = 0; i < ao.length; i++) {
    const n = read(part.normals, i, 3);
    const [x, y, z] = n;
    const u = Math.abs(y) < 0.9 ? [z, 0, -x] : [0, -z, y];
    const length = Math.hypot(...u);
    for (let j = 0; j < 3; j++) {
      u[j] /= length;
      ray.origin[j] = part.positions[3 * i + j] + n[j] * bias;
    }
    const v = [y * u[2] - z * u[1], z * u[0] - x * u[2], x * u[1] - y * u[0]];
    let hits = 0;
    for (const [a, b, c] of rays) {
      for (let j = 0; j < 3; j++) {
        ray.direction[j] = a * u[j] + b * v[j] + c * n[j];
        ray.inverse[j] = 1 / (ray.direction[j] || 1e-30);
      }
      if (blocked(tree, tree.root, ray)) hits++;
    }
    ao[i] = 1 - hits / samples;
  }
  return ao;
}

export function applyAO(part, ao, strength = 1) {
  if (ao.length !== part.colors.length / 4 || !ao.every(Number.isFinite) ||
      !Number.isFinite(strength) || strength < 0 || strength > 1) {
    throw new RangeError("Invalid AO values or strength");
  }
  for (let i = 0; i < ao.length; i++) {
    const factor = 1 + strength * (clamp(ao[i]) - 1);
    for (let j = 0; j < 3; j++) part.colors[i * 4 + j] *= factor;
  }
  return part;
}
