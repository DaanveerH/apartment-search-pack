# Code-Modeled City Demo

A browser-native, zero-dependency WebGL2 demo that builds an entire waterfront city scene strictly in JavaScript from the pack's sample GeoJSON data (`starter/sample/surroundings.json` and `starter/sample/ground.json`). No external 3D asset files, no image files, no build step, and no network requests.

![Daylight view of the code-modeled waterfront city](media/code-modeled-city-day.jpg)

![Dusk view with illuminated windows and street lamps](media/code-modeled-city-dusk.jpg)

## How to run

From the repository root, start a local static HTTP server:

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Then open:

```
http://127.0.0.1:8000/modeling/demo/
```

Controls:
- **Drag** to orbit, **Shift-drag** (or right-drag) to pan, **scroll** to zoom.
- **Arrow keys**, `+`/`-`, and `R` work when the canvas is focused.
- **Dusk** switches between daylight and twilight lighting (illuminating emissive windows and street lamps).
- **Auto-rotate** toggles a gentle turntable orbit.
- **Reset view** returns to the opening camera framing.

## What is shown

The scene is synthesized deterministically from the pack's sample waterfront data:

- **Waterfront terrain & river**: ground plane, shoreline park strips, piers, road corridors, and a rippling water plane textured with procedural `waterTexture` and `concreteTexture`.
- **Tiered vault-dome industrial works**: detected from the clustered multi-tier glass/brick waterfront complex in the sample data and rendered using the parametric `vaultDomeWorks` generator with brick masonry and curtain-wall glass textures.
- **Suspension bridge**: inferred from the twin high-rise steel tower piers and river span in the sample data and built with the `suspensionBridge` generator (towers, deck, catenary cables, hangers).
- **Row houses & urban blocks**: generic low-rise row houses and taller mid-rise/high-rise blocks placed from the footprint polygons, heights, and material tags in `surroundings.json`, complete with roofs, cornices, rooftop water towers, vertex painting, and baked ambient occlusion.
- **Streetscape**: procedural `streetTree` canopies with `foliageTexture` and `streetLamp` posts along waterfront park edges and avenues, glowing warmly in Dusk mode.

All buildings, streets, and waterfront geometry come from data; no city or landmark names are hard-coded in code.

## Mapping to Clay Engine's approach

Inspired by [Clay Engine](https://clayengine.com/)'s code-first modeling pipeline (see [clay-engine-notes.md](../docs/clay-engine-notes.md)):

| Demo piece | File | Clay Engine analogue |
| --- | --- | --- |
| Geometry kernel | `modeling/src/part.js` | `clay/modeling` `Part`, primitives, `transform`, `merge` |
| Vertex paint, UVs & AO | `modeling/src/paint.js` | `paint`, `projectUV`, `bakeVertexAO` |
| Parametric buildings & props | `modeling/src/generators.js` | Procedural TypeScript world modules |
| Seeded RGBA textures | `modeling/src/textures.js` | Baked procedural textures / `DataTexture` |
| Scene assembly from JSON | `modeling/demo/scene.js` | `main.ts` + static JSON level data |
| WebGL2 viewer & lighting | `modeling/demo/renderer.js` | Directional sun, hemisphere ambient, `OrbitControls` |
| Offline validation | `modeling/tests/*.test.mjs` | `clay check` / headless verification |

## Offline tests

Run with Node 20+ (no installs required):

```sh
node --test modeling/tests/*.test.mjs
```
