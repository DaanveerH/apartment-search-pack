import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { buildScene, sceneStats } from '../demo/scene.js';
import { createRenderer } from '../demo/renderer.js';

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, '..', '..');

const surroundings = JSON.parse(readFileSync(resolve(repoRoot, 'starter/sample/surroundings.json'), 'utf8'));
const ground = JSON.parse(readFileSync(resolve(repoRoot, 'starter/sample/ground.json'), 'utf8'));

function assertAllFinite(arr, label) {
  for (let i = 0; i < arr.length; i++) {
    assert.ok(Number.isFinite(arr[i]), `${label}[${i}] must be finite (got ${arr[i]})`);
  }
}

test('buildScene produces non-empty, valid, finite draw items from sample pack data', () => {
  const items = buildScene({ surroundings, ground }, { quality: 'standard' });
  assert.ok(Array.isArray(items), 'buildScene returns an array');
  assert.ok(items.length >= 6, `expected at least 6 draw items, got ${items.length}`);

  const names = new Set(items.map((item) => item.name));
  assert.ok(names.has('ground-plane'), 'includes ground-plane');
  assert.ok(names.has('water-surface'), 'includes water-surface');
  assert.ok(names.has('vault-dome-works'), 'includes vault-dome-works');
  assert.ok(names.has('suspension-bridge'), 'includes suspension-bridge');

  for (const item of items) {
    assert.ok(item.part, `${item.name} has part`);
    const { positions, normals, uvs, colors, indices } = item.part;
    assert.ok(positions instanceof Float32Array && positions.length > 0, `${item.name} positions non-empty`);
    assert.equal(positions.length % 3, 0, `${item.name} positions multiple of 3`);
    const vCount = positions.length / 3;

    assert.ok(normals instanceof Float32Array && normals.length === positions.length, `${item.name} normals match vertex count`);
    assert.ok(uvs instanceof Float32Array && uvs.length === vCount * 2, `${item.name} uvs match vertex count`);
    assert.ok(colors instanceof Float32Array && colors.length === vCount * 4, `${item.name} RGBA colors match vertex count`);
    assert.ok(indices instanceof Uint32Array && indices.length > 0 && indices.length % 3 === 0, `${item.name} valid triangle indices`);

    assertAllFinite(positions, `${item.name}.positions`);
    assertAllFinite(normals, `${item.name}.normals`);
    assertAllFinite(uvs, `${item.name}.uvs`);
    assertAllFinite(colors, `${item.name}.colors`);

    for (let i = 0; i < indices.length; i++) {
      assert.ok(indices[i] < vCount, `${item.name} index ${indices[i]} < ${vCount}`);
    }

    if (item.texture) {
      assert.ok(item.texture.width > 0 && item.texture.height > 0, `${item.name} texture dims valid`);
      assert.ok(item.texture.data instanceof Uint8Array, `${item.name} texture data is Uint8Array`);
      assert.equal(item.texture.data.length, item.texture.width * item.texture.height * 4, `${item.name} texture RGBA byte length`);
    }
  }
});

test('buildScene stays within a reasonable real-time triangle budget across quality levels', () => {
  const lowItems = buildScene({ surroundings, ground }, { quality: 'low' });
  const stdItems = buildScene({ surroundings, ground }, { quality: 'standard' });
  const low = sceneStats(lowItems);
  const std = sceneStats(stdItems);

  assert.ok(low.triangles >= 500, `low quality triangle count too small (${low.triangles})`);
  assert.ok(std.triangles >= low.triangles, `standard (${std.triangles}) should have >= low (${low.triangles}) triangles`);
  assert.ok(std.triangles <= 400000, `standard triangle count (${std.triangles}) should fit real-time WebGL2 budget`);
});

test('createRenderer handles missing WebGL2 context with a readable fallback message', () => {
  const fakeCanvas = { getContext: () => null };
  const renderer = createRenderer(fakeCanvas);
  assert.equal(renderer.available, false);
  assert.equal(typeof renderer.reason, 'string');
  assert.match(renderer.reason, /WebGL2/i);
  assert.deepEqual(renderer.setScene([]), { parts: 0, triangles: 0, vertices: 0 });
  renderer.setTheme('dusk');
  renderer.setAutoRotate(true);
  renderer.resetView();
  renderer.render();
  renderer.dispose();
});
