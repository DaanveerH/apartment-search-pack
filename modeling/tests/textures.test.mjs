import test from 'node:test';
import assert from 'node:assert/strict';
import { performance } from 'node:perf_hooks';
import {
  brickTexture,
  stoneTexture,
  glassTexture,
  plasterTexture,
  concreteTexture,
  waterTexture,
  foliageTexture,
  noiseTexture,
} from '../src/textures.js';

const GENERATORS = [
  ['brickTexture', brickTexture],
  ['stoneTexture', stoneTexture],
  ['glassTexture', glassTexture],
  ['plasterTexture', plasterTexture],
  ['concreteTexture', concreteTexture],
  ['waterTexture', waterTexture],
  ['foliageTexture', foliageTexture],
  ['noiseTexture', noiseTexture],
];

function bytesEqual(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

function channelStats(data) {
  let minR = 255, maxR = 0, minG = 255, maxG = 0, minB = 255, maxB = 0;
  let sumR = 0, sumG = 0, sumB = 0;
  const n = data.length / 4;
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i], g = data[i + 1], b = data[i + 2];
    if (r < minR) minR = r; if (r > maxR) maxR = r;
    if (g < minG) minG = g; if (g > maxG) maxG = g;
    if (b < minB) minB = b; if (b > maxB) maxB = b;
    sumR += r; sumG += g; sumB += b;
  }
  return {
    span: Math.max(maxR - minR, maxG - minG, maxB - minB),
    mean: [sumR / n, sumG / n, sumB / n],
  };
}

test('all texture generators return valid RGBA Uint8Array with expected dimensions and opaque alpha', () => {
  for (const [name, fn] of GENERATORS) {
    const tex = fn({ width: 64, height: 48, seed: 42 });
    assert.equal(tex.width, 64, `${name} width`);
    assert.equal(tex.height, 48, `${name} height`);
    assert.ok(tex.data instanceof Uint8Array, `${name} data is Uint8Array`);
    assert.equal(tex.data.length, 64 * 48 * 4, `${name} byte length`);

    let allOpaque = true;
    for (let i = 3; i < tex.data.length; i += 4) {
      if (tex.data[i] !== 255) {
        allOpaque = false;
        break;
      }
    }
    assert.ok(allOpaque, `${name} alpha channel should be 255`);

    const stats = channelStats(tex.data);
    assert.ok(stats.span >= 18, `${name} should have visible tonal variation (span=${stats.span})`);
  }
});

test('all texture generators are deterministic for the same seed and differ across seeds', () => {
  for (const [name, fn] of GENERATORS) {
    const a = fn({ width: 64, height: 64, seed: 101 });
    const b = fn({ width: 64, height: 64, seed: 101 });
    const c = fn({ width: 64, height: 64, seed: 202 });
    assert.ok(bytesEqual(a.data, b.data), `${name} must be identical for equal seed`);
    assert.ok(!bytesEqual(a.data, c.data), `${name} must differ for different seeds`);
  }
});

test('palette options shift texture output color (hex strings and 0..1 RGB arrays)', () => {
  const redBrick = brickTexture({ width: 64, height: 64, seed: 7, palette: { bricks: ['#cc3322'], mortar: '#eeeeee' } });
  const blueBrick = brickTexture({ width: 64, height: 64, seed: 7, palette: { bricks: [[0.2, 0.4, 0.85]], mortar: [0.85, 0.85, 0.9] } });
  const redMean = channelStats(redBrick.data).mean;
  const blueMean = channelStats(blueBrick.data).mean;
  assert.ok(redMean[0] > redMean[2] + 30, 'red brick palette should be red-dominant');
  assert.ok(blueMean[2] > blueMean[0] + 30, 'blue brick palette should be blue-dominant');

  const warmGlass = glassTexture({ width: 64, height: 64, seed: 3, litRatio: 0.9, palette: { lit: '#ffdd88', glass: '#335577' } });
  const darkGlass = glassTexture({ width: 64, height: 64, seed: 3, litRatio: 0.0, palette: { lit: '#ffdd88', glass: '#112233', sky: '#223344' } });
  assert.ok(channelStats(warmGlass.data).mean[0] > channelStats(darkGlass.data).mean[0] + 40, 'lit panes should brighten glassTexture');

  const greenFoliage = foliageTexture({ width: 64, height: 64, seed: 5, palette: ['#184018', '#307030', '#50a040'] });
  const autumnFoliage = foliageTexture({ width: 64, height: 64, seed: 5, palette: ['#7a2210', '#b84c18', '#e59a28'] });
  const gm = channelStats(greenFoliage.data).mean;
  const am = channelStats(autumnFoliage.data).mean;
  assert.ok(gm[1] > gm[0] + 15, 'green foliage palette should be green-dominant');
  assert.ok(am[0] > am[1] + 20, 'autumn foliage palette should be red/orange-dominant');

  const customNoise = noiseTexture({ width: 32, height: 32, seed: 9, palette: { low: [0.1, 0.2, 0.8], high: [0.2, 0.4, 1.0] } });
  const nm = channelStats(customNoise.data).mean;
  assert.ok(nm[2] > nm[0] + 80, 'custom noise palette should tint output');
});

test('all texture generators stay fast at 256x256', () => {
  // Sanity bound only: shared CI runners are much slower than a laptop and
  // single-sample timings are noisy, so warm up, take the best of two runs and
  // use a ceiling that still catches accidental quadratic or per-pixel bloat.
  const LIMIT_MS = 500, TOTAL_LIMIT_MS = 3000;
  for (const [, fn] of GENERATORS) fn({ width: 64, height: 64, seed: 1 });
  let total = 0;
  for (const [name, fn] of GENERATORS) {
    let best = Infinity, tex;
    for (let run = 0; run < 2; run++) {
      const t0 = performance.now();
      tex = fn({ width: 256, height: 256, seed: 11 });
      best = Math.min(best, performance.now() - t0);
    }
    total += best;
    assert.equal(tex.data.length, 256 * 256 * 4);
    assert.ok(best < LIMIT_MS, `${name} at 256x256 took ${best.toFixed(2)} ms (limit ${LIMIT_MS} ms)`);
  }
  assert.ok(total < TOTAL_LIMIT_MS, `all generators at 256x256 took ${total.toFixed(2)} ms (limit ${TOTAL_LIMIT_MS} ms)`);
});
