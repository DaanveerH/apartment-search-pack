# Code-authored buildings and street furniture

Turn dimensions and a seed into indexed triangles with plain ES modules. The geometry and paint functions work in a browser or Node 20+ without a build, package install, network or DOM. Distances are in metres. Use these shapes for illustrative scenes. A missing building footprint in a real shortlist still calls for a pin.

From the repository root, run `node --test modeling/tests/*.test.mjs`. The examples below use imports relative to this directory.

```js
import { rowhouse, streetTree } from "./src/generators.js";
import { merge, transform, triangleCount } from "./src/part.js";

const home = rowhouse({ width: 7, depth: 12, floors: 3, roof: "mansard", seed: 4 });
const tree = transform(streetTree({ height: 6, seed: 5 }), { translate: [2, 0, 9] });
const lot = merge("lot", [home, tree]);
console.log(triangleCount(lot));
```

## Part

A `Part` is a plain object. All attributes use the same vertex index. Faces wind counterclockwise when seen from outside in a right-handed coordinate system with +Y up. Buildings face +Z. Each generator returns one part centred on XZ with its base at `y = 0`.

| Field | Type | Contents |
| --- | --- | --- |
| `name` | string | Label for the assembled mesh |
| `positions` | `Float32Array` | x, y, z per vertex |
| `normals` | `Float32Array` | Unit x, y, z per vertex |
| `uvs` | `Float32Array` | u, v per vertex, allowed to wrap |
| `colors` | `Float32Array` | r, g, b, a per vertex, each in [0, 1] |
| `indices` | `Uint32Array` | Three vertex indices per triangle |

Hard edges and UV seams can have several vertices at the same position. Primitive colours default to white with alpha 1. The scene generators use **alpha as the demo's emission weight**. Ordinary surfaces have 0, lit panes and lantern glass have 1, and the vault has a soft glow. An explicit RGBA palette overrides these defaults. For an opaque renderer that interprets alpha as opacity, ignore this channel or use `paint` to set it to 1.

## Geometry

[part.js](src/part.js) creates fresh parts. Rotation angles are in radians. These snippets build a small set of parts in local coordinates and then place them.

```js
import {
  box, cylinder, extrude, lathe, sweep, merge, transform, bounds, triangleCount,
} from "./src/part.js";

const slab = box("slab", 8, 6, 0.2, { color: [0.7, 0.65, 0.59, 0] });
const post = cylinder("post", 0.09, 0.12, 2.4, 12);
const wall = extrude("wing", [[0, 0], [4, 0], [4, 1], [1, 1], [1, 3], [0, 3]], 3);
const cap = lathe("cap", [[0, 0], [0.2, 0], [0.2, 0.05], [0, 0.17]], 12);
const rail = sweep("rail", [[0, 0, 0], [1, 0, 0], [2, 0.2, 0.5]],
  [[-0.03, -0.02], [0.03, -0.02], [0.03, 0.02], [-0.03, 0.02]]);
const end = transform(post, { scale: [1, 1.2, 1], rotateY: Math.PI / 4, translate: [2, 0, 1] });
const group = merge("entry", [slab, end]);
console.log(bounds(group), triangleCount(group));
```

- `box(name, w, d, h, opts?)` spans X, Z and Y in that argument order. Its footprint is centred on the origin. `cylinder(name, rTop, rBottom, h, segments = 16)` is capped and also accepts one zero radius for a cone.
- `extrude(name, outline, depth, opts?)` lifts one simple XZ polygon along +Y. Concave rings, either winding and a repeated closing point work. The outline keeps its coordinates. Caps use the repository's [Earcut ES module](../visualization/vendor/earcut/earcut.js). Split holes and self-intersections into simple shapes first.
- `box` and `extrude` accept `color`, `caps: false` for open ends and a positive `topScale` that scales the top about the local Y axis.
- `lathe(name, profile, segments = 16)` revolves [radius, y] pairs around Y. Trace the outside from bottom to top. End the profile on the axis to close that end. Each segment keeps its own slope.
- `sweep(name, path, profile, opts?)` carries a closed [u, v] section along an open XYZ path. The frame follows bends using parallel transport. Options include `up` for initial orientation, `caps` and `color`. Avoid reversals and bends tighter than the section radius.
- `transform(part, opts)` applies uniform or XYZ `scale`, then `rotateX`, `rotateY`, `rotateZ` and finally `translate`. It corrects normals for nonuniform scale and reverses winding under reflection. Zero scale is invalid.
- `merge(name, parts)` concatenates buffers and offsets indices. It preserves internal faces. `bounds(part)` gives `{ min, max }` as XYZ arrays. `triangleCount(part)` returns the index count divided by three.

## Paint, UVs and ambient occlusion

[paint.js](src/paint.js) operates on the current coordinates. Complete any corner painting before baking so the occlusion array matches the final vertex count.

```js
import { box, transform } from "./src/part.js";
import { paint, projectUV, bakeVertexAO, applyAO } from "./src/paint.js";

const panel = box("panel", 3, 0.3, 2);
paint(panel, ({ position: [, y], color }) => [0.3 + y / 6, 0.48, 0.57, color[3]],
  ({ normal }) => normal[2] > 0.9);
projectUV(panel, { plane: "xy", scaleU: 0.5, scaleV: 1 });
const canopy = transform(box("shade", 4, 2, 0.2), { translate: [0, 2.1, 0.5] });
const ao = bakeVertexAO(panel, { radius: 2, samples: 16, occluders: [panel, canopy] });
applyAO(panel, ao, 0.45);
```

- `paint(part, fn, filter?)` calls the optional predicate and then `fn` on selected triangle corners. Both receive `{ position, normal, uv, color, triangle, corner }` from the original mesh. Triangle numbers start at zero and corners run from 0 to 2. Return RGBA. Conflicting colours split only the affected vertices, so read the buffers again after painting.
- `projectUV(part, opts?)` replaces UVs with the two named coordinates multiplied by `scaleU` and `scaleV`, in repeats per metre. The defaults are `plane: "xz"` and scales of 1. Other planes are `"xy"` and `"yz"`.
- `bakeVertexAO(part, opts?)` returns a `Float32Array` with one visibility value per vertex, from 0 for blocked to 1 for open. It casts 16 deterministic, cosine-weighted hemisphere rays by default with a 2 m radius. `occluders` accepts one part or a list in the same coordinate system. The default is the receiver alone. An explicit list replaces that default.
- `applyAO(part, ao, strength = 1)` multiplies RGB by `1 - strength + strength * ao` and preserves alpha. Use a strength from 0 to 1. Painting, projection and AO application all mutate and return the part. Baking leaves the part unchanged.

## Generators

[generators.js](src/generators.js) accepts a plain specification for each part. All fields are optional. Dimensions must be positive and counts must be positive integers.

```js
import {
  rowhouse, block, waterTower, streetTree, streetLamp,
  vaultDomeWorks, suspensionBridge, groundPlane, waterPlane,
} from "./src/generators.js";

const terrace = rowhouse({ width: 7.2, depth: 12, floors: 4, floorHeight: 3.2,
  roof: "gable", chimney: true, palette: { wall: "#a25840", trim: "#e6d5be" }, seed: 7 });
const apartments = block({ width: 21, depth: 16, floors: 6, waterTower: true, seed: 6 });
const tank = waterTower({ radius: 1.65, height: 6.6, seed: 3 });
const tree = streetTree({ radius: 2.1, height: 7.5, seed: 8 });
const lamp = streetLamp({ height: 4.2, palette: { light: [1, 0.81, 0.52, 1] } });
const works = vaultDomeWorks({ tiers: 9, radius: 8.5, height: 20, stack: true });
const bridge = suspensionBridge({ span: 168, width: 14, towerHeight: 38, deckHeight: 14 });
const plaza = groundPlane({ width: 80, depth: 45, color: "#b8b0a1" });
const basin = waterPlane({ width: 60, depth: 32, color: "#4d879a" });
```

- `rowhouse` supports `"flat"`, `"gable"` and `"mansard"` roofs. The detailed front uses recessed glass, projecting sills and lintels, panelled doors, masonry piers and a cornice. Set `chimney` explicitly or let the seed choose.
- `block` adds a parapet, bulkhead and vents. The default masonry block includes a rooftop tank. Set `waterTower: false` to omit it. Tall blocks and glass facades use rows of panes with projecting floor bands. Narrow steel supports use a simple capped pier.
- Both building types accept `floors` or `stories`. Set `floorHeight` directly or give the total wall `height` to divide among the floors. Cornices and roof structures rise above that height. `material` selects a seeded finish such as `"brick"`, `"glass"`, `"steel"` or `"default"`. A material can also select a roof style and rooftop equipment unless specified explicitly. `lit` sets the fraction of windows likely to be lit, from 0 to 1.
- `waterTower` includes a braced frame, wood staves, hoops and a conical cap. `streetTree` fits a branching tree inside the specified crown radius and height. `streetLamp` scales the post, lantern and hood together.
- `vaultDomeWorks` places a tiered barrel vault along X. `height` sets the masonry shell height, with `baseHeight` taking precedence when both are supplied. `radius` is the half-width across Z, limited to fit the given `depth`. `vaultHeight` controls the rise including the curb. Set `stack: false` to remove the chimney.
- `suspensionBridge` runs along X. `span` covers the whole deck, `width` or `deckWidth` spans Z and `towerHeight` reaches the top of the towers. The deck surface sits at `deckHeight`, by default 36% of tower height. Keep it above 20% and below 70% to clear the bracing. Suspenders terminate on sampled catenaries.
- `groundPlane` and `waterPlane` each consist of two upward-facing triangles at zero elevation. Raise one slightly with `transform` if they overlap.

`palette` accepts `#rrggbb` strings or RGB and RGBA arrays in [0, 1]. Available keys are `wall` (also `brick`), `trim`, `stone`, `roof`, `frame`, `glass`, `door`, `light`, `metal`, `wood`, `leaf`, `bark`, `water` and `ground`.

## Procedural textures

[textures.js](src/textures.js) returns `{ width, height, data }` with RGBA bytes in a `Uint8Array`. A renderer can upload the bytes directly and tile them with the part's UVs.

```js
import {
  brickTexture, stoneTexture, glassTexture, plasterTexture,
  concreteTexture, waterTexture, foliageTexture, noiseTexture,
} from "./src/textures.js";

const tile = { width: 128, height: 128, seed: 9 };
const surfaces = [
  brickTexture({ ...tile, rows: 12, cols: 6 }), stoneTexture(tile),
  glassTexture({ ...tile, litRatio: 0.2 }), plasterTexture(tile),
  concreteTexture(tile), waterTexture(tile), foliageTexture(tile), noiseTexture(tile),
];
```

## Clay Engine mapping

The [Clay Engine authoring guide](https://docs.clayengine.com/scene/modeling) describes constructing parts in code, painting triangle corners, projecting textures and baking occlusion. These modules use that workflow with plain typed arrays. See the [implementation notes](docs/clay-engine-notes.md) for the wider comparison.

| Authoring operation | Approach here |
| --- | --- |
| Primitives and profiles | Boxes, cylinders, capped polygon extrusion, revolved profiles and swept sections |
| Placement and assembly | Copy with `transform` and batch with `merge`. A window opening is built from wall panels and returns |
| Surface colour and lighting | Per-corner `paint`, planar `projectUV`, procedural textures and ray-cast vertex occlusion |
| Outside this library | Solid Boolean union, cut and intersection, isosurfaces, subdivision, conforming, rigging, skinning, animation and particle effects |

## Determinism and performance

The same specification and seed reproduce the same buffers. Local seeded sequences drive window lighting, finish variation, branches and foliage. The geometry modules have no clock, network or display dependencies. Keep source data separate from generated decoration.

Use `detail: 0` for distant copies. The window layout survives the change while pane geometry, trim, branches and roof details get simpler. Reuse a part with `transform` and batch parts that share a material with `merge`. Each vertex takes 48 bytes and each triangle adds 12 bytes of indices. Bake ambient occlusion once for nearby objects. Its cost grows with receiver vertices and samples, and a bounding volume hierarchy limits the triangles tested for each ray.

| Default part | Full triangles | `detail: 0` triangles |
| --- | ---: | ---: |
| `rowhouse` | 3,278 | 276 |
| `block` | 9,604 | 896 |
| `waterTower` | 1,252 | 340 |
| `streetTree` | 820 | 268 |
| `streetLamp` | 496 | 192 |
| `vaultDomeWorks` | 14,250 | 1,704 |
| `suspensionBridge` | 6,540 | 2,520 |
| `groundPlane`, `waterPlane` | 2 each | 2 each |

The [street budget test](tests/generators.test.mjs) combines 18 houses, three blocks, 12 trees, 12 lamps, a works building, a bridge and two planes. Its 49 parts total 125,962 triangles at full detail and 17,692 at low detail. Actual counts depend on dimensions, roofs and seeds.

## Demo

Open the [demo guide](demo/README.md) for the local scene, controls and offline checks.
