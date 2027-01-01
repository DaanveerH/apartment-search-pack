# Clay Engine Notes & Mapping to `modeling/`

Research notes on [Clay Engine](https://clayengine.com/) and its code-authored 3D modeling workflow, documenting what transfers to this browser-first, offline-first apartment pack and what stays outside scope.

## 1. How Clay Defines Models in Code

Clay Engine is a native desktop/mobile game engine built for TypeScript authoring ([docs.clayengine.com](https://docs.clayengine.com/)). Instead of requiring an external DCC tool (Blender, Maya) for every asset, Clay ships a programmatic modeling library — `clay/modeling` — that constructs, paints, UVs, compacts, bakes, and rigs 3D geometry directly in TypeScript ([Model authoring](https://docs.clayengine.com/scene/modeling.html)).

Core workflow in `clay/modeling`:

1. **Part-based construction**: Models are built from named `Part` objects using solid and surface operations (`box`, `extrude`, `sweep`, `wire`, `surface`, `isosurface`, `chamfer`, `refine`, `conform`, `trim`, `split`, `cut`, `join`, `intersect`, `merge`).
2. **Coordinate convention**: Model authoring defaults to millimetres and Z-up (`units("cm")` or `units("m")` overrides length units; boxes start at their bottom face; angles are degrees). Converting to scene space (`part.mesh` / `modelToScene()`) maps `+Z -> +Y`, `+Y -> -Z`, and lengths to metres.
3. **Composition and placement**: Parts are positioned with `at(part, { z: ... })` or placed relative to existing frames via `local(part)` / `at(part, { on: local(object), z: 10 })`, and grouped with `group(name, ...parts)`.
4. **Vertex/face painting**: After solid operations complete (cuts and bevels rebuild topology), `paint(part, fn, faceFilter?)` visits triangle corners so adjacent faces can hold distinct vertex colors, normals, UVs, and custom shader attributes (`v.setAttribute(...)`). Faces can be selected by tag (e.g., `["chamfer"]`) or direction (`"+Z"`).
5. **UV projection**: `projectUV(part, { faces, size, frame, rect, textureSize, type: "cylindrical", wrapU })` projects planar or cylindrical UVs onto selected faces, including atlas sub-rectangles and seam splitting.
6. **Mesh hygiene and baking**: `merge` combines parts while preserving normals, UVs, vertex colors, and custom attributes. `compact(geometry, { weld, tolerance })` strips unused vertices and optionally welds identical rows. `bakeVertexAO(receivers, { radius, blockers })` traces rays against meshes to produce per-vertex ambient occlusion scalars (`0` occluded to `1` open), and `raycastBatch(blockers, rays)` accelerates batch ray queries.
7. **Build-time baking**: Complex procedural models or textures can be listed in `clay.json`'s `bake` array so they are prebuilt before launch rather than regenerated at startup ([Project layout](https://docs.clayengine.com/basics/project-layout.html)).

## 2. Clay Engine API Surface Overview

Across the Clay Engine documentation, the platform spans several subsystems beyond modeling:

- **Modeling & rigging (`clay/modeling`)** — [scene/modeling.html](https://docs.clayengine.com/scene/modeling.html): Solid/surface primitives (`box`, `extrude`, `sweep`, `wire`, `surface`, `isosurface`, `chamfer`, `refine`, `conform`, `trim`, `split`, CSG `cut`/`join`/`intersect`, `merge`), `paint`, `projectUV`, `compact`, `bakeVertexAO`, `raycastBatch`, plus skeletal rigging (`joint`, `rig`, `socket`, `bindSkin`, `skin`, `pose`, `sample`, `clip`, `keyframes`, `ikKeyframes`, `recordClip`, `animationClip`, `TwoBoneIK`).
- **Project layout & strict TypeScript** — [basics/project-layout.html](https://docs.clayengine.com/basics/project-layout.html), [typescript/authoring.html](https://docs.clayengine.com/typescript/authoring.html): Entry at `main.ts`/`main.tsx` configured by `clay.json`. Compiles a strict subset of TypeScript (static imports only, no npm packages or dynamic `import()`, concrete types instead of `any`/`unknown`, no `extends Mesh`). Exports frame hooks (`update(dt)`, `lateUpdate`) from any imported module. Embeds JSON and `?raw` text imports directly.
- **Assets & hot reload** — [basics/assets-and-hot-reload.html](https://docs.clayengine.com/basics/assets-and-hot-reload.html): Synchronous preloaded `assets.gltf` / `assets.texture` / `assets.audio` for literal paths under `assets/`, plus async loaders (`loadGltfAsync`, `GLTFLoader`, `HDRLoader`, built-in Draco/meshopt). File-watching hot reload updates function bodies, CSS, textures, and glTF meshes in place while restarting setup when scene construction changes.
- **Lighting & environment** — [scene/lighting.html](https://docs.clayengine.com/scene/lighting.html): Three.js-compatible `AmbientLight`, `HemisphereLight`, `DirectionalLight`, `PointLight`, `SpotLight`, `RectAreaLight`, `LightProbe`, `PCFShadowMap`/`VSMShadowMap`, cascaded shadow maps (`sun.shadow.cascades`), HDR `EquirectangularReflectionMapping` IBL, and procedural `Sky` with ACES Filmic tone mapping.
- **Particles & VFX** — [scene/particles.html](https://docs.clayengine.com/scene/particles.html): `ParticleEmitter` with `NumberRange`, `NumberSequence`, `ColorSequence`, emission shapes (`Point`, `Sphere`, `Cylinder`, `Disc`, `Mesh`), flipbooks, analytic collision planes/spheres/boxes, and chained `birthEmitter`/`deathEmitter`/`collisionEmitter`.
- **Cameras & framing** — [scene/cameras.html](https://docs.clayengine.com/scene/cameras.html): `PerspectiveCamera`, `OrbitControls` with damping and `follow()`, plus a full Cinemachine-style virtual camera stack (`CinemachineBrain`, `CinemachineCamera`, `CinemachineOrbitalFollow`, `CinemachineThirdPersonFollow`, `CinemachineDecollider`, `CinemachineImpulseSource`, priority-based shot blending).
- **CLI, playtesting & diagnostics** — [tools/cli.html](https://docs.clayengine.com/tools/cli.html): `clay new`/`init`, `clay run` (including single-file preview, `--headless --frames N --capture-png`, `--input-replay`, `--target ios-simulator`), `clay check` / `--fix`, `clay test`, `clay doctor`, `clay report` with frame-marker diagnostics (`diagnostics.begin`/`end`/`mark`/`counter`), `clay translate`, and `clay serve` / `--players N` multiplayer lag/loss simulation.

## 3. What Transfers vs. What Does Not

This repository is local-first, offline-first, and runs plain browser ES modules with zero build step and zero runtime dependencies (`CONTRIBUTING.md`, `docs/architecture.md`). Evaluating Clay's ideas against those constraints gives a clear split:

### Transfers cleanly to a browser city pack

- **Pure-code geometry kernel**: Named `Part` structs carrying typed-array buffers (`positions`, `normals`, `uvs`, `colors`, `indices`), built from composable primitives (`box`, `cylinder`, `extrude`, `lathe`, `sweep`) and immutable transforms (`transform`) plus `merge`.
- **Corner-level vertex painting (`paint`)**: Visiting every triangle corner with `{ position, normal, uv, color, triangle, corner }` allows crisp architectural facades (cornices, plinths, roofs, recessed bays, lit dusk windows) without heavy texture atlases.
- **Planar UV projection (`projectUV`)**: Projecting world/local coordinates onto XZ, XY, or YZ planes lets tiled procedural textures wrap buildings, masonry, water, and ground planes uniformly.
- **Offline/load-time vertex AO (`bakeVertexAO` + `applyAO`)**: Precomputing occlusion into vertex colors adds contact shadow depth around rooflines, setbacks, bridge trusses, and alleys at zero per-frame shader cost.
- **Procedural RGBA textures in code**: Deterministic seeded textures (`Uint8Array` RGBA buffers) remove external image assets, remain CSP-safe (no remote URLs or blobs), and are unit-testable in Node without a browser or DOM.
- **Data-driven parametric generators**: Turning GeoJSON footprints, heights, and material tags into detailed architectural assemblies (row houses, blocks, waterfront industrial vaults, suspension bridges, street trees, lamps) keeps cities strictly as data.
- **Deterministic headless testing**: Because geometry, painting, textures, and scene assembly are pure JavaScript functions, Node's built-in test runner validates bounds, finiteness, determinism, and triangle budgets offline.

### Does not transfer (out of scope)

- **Native engine & compiled TypeScript runtime**: Clay targets native Windows/macOS/Linux/iOS binaries via its own strict-TS compiler and Three.js host; our pack runs directly in any modern browser over plain WebGL2 + ES modules with no build step.
- **Skeletal rigging, skinning, and IK**: `joint`, `rig`, `bindSkin`, `ikKeyframes`, `recordClip`, and `TwoBoneIK` serve articulated characters and props, not static urban architecture.
- **Gameplay simulation & VFX systems**: `ParticleEmitter`, Rapier physics colliders, `CinemachineBrain` virtual-camera blending, audio playback, and input-replay playtesting belong to interactive games rather than architectural visualization.
- **Multiplayer, Steam, and launcher publishing**: `clay serve`, IP lag/loss simulation, Steamworks lobbies/App IDs, and Clay Launcher distribution have no role in a local-first apartment search tool.
- **File-watching hot reload & `.clay/` build caches**: Browser ES modules reload cleanly on refresh from a static local server (`python3 -m http.server`) without a custom watcher daemon.

## 4. Concrete Mapping to `modeling/`

| Clay Engine concept | Clay API (`docs.clayengine.com`) | `modeling/` equivalent | Notes |
| --- | --- | --- | --- |
| Part geometry container | `Part` (`clay/modeling`) | `Part` object in `modeling/src/part.js` | `{ name, positions, normals, uvs, colors, indices }` using `Float32Array` & `Uint32Array`; Y-up metres directly |
| Primitives & profiles | `box`, `extrude`, `sweep`, `wire` | `box`, `cylinder`, `extrude`, `lathe`, `sweep` in `modeling/src/part.js` | Right-handed Y-up; generators face `+Z`, bridge span and vault ridge run along `X` |
| Transforms & grouping | `at`, `group`, `merge` | `transform`, `merge`, `bounds`, `triangleCount` in `modeling/src/part.js` | `transform` returns a fresh `Part` (non-mutating); `merge` combines parts into draw batches |
| Face / vertex painting | `paint(part, fn, filter)` | `paint(part, fn, filter?)` in `modeling/src/paint.js` | Visits triangle corners; vertex alpha doubles as dusk emissive / lit-window weight |
| UV mapping | `projectUV(part, opts)` | `projectUV(part, { scaleU, scaleV, plane })` in `modeling/src/paint.js` | Planar projection (`xz`, `xy`, `yz`) for tiled procedural textures |
| Ambient occlusion bake | `bakeVertexAO` | `bakeVertexAO` + `applyAO` in `modeling/src/paint.js` | Scalar per-vertex occlusion (`0..1`) baked into vertex RGB before upload |
| Procedural textures | `clay.json` `bake` scripts / `DataTexture` | `modeling/src/textures.js` | Pure seeded RGBA generators (`brick`, `stone`, `glass`, `plaster`, `concrete`, `water`, `foliage`, `noise`) |
| Parametric world assets | User TS modules (`src/world/`) | `modeling/src/generators.js` | `rowhouse`, `block`, `waterTower`, `streetTree`, `streetLamp`, `vaultDomeWorks`, `suspensionBridge`, `groundPlane`, `waterPlane` |
| Scene lighting & camera | `DirectionalLight`, `HemisphereLight`, `OrbitControls` | `modeling/demo/renderer.js` | Self-contained WebGL2 renderer: directional sun + sky/ground hemisphere ambient, Day/Dusk toggle, emissive alpha, orbit/zoom, gamma |
| Level/scene assembly | `main.ts` + JSON data imports | `modeling/demo/scene.js` | Pure `buildScene({ surroundings, ground }, { quality })` turning sample GeoJSON into textured draw items |
| Headless verification | `clay check` / `clay test` | `modeling/tests/*.test.mjs` | Offline `node --test` checks on geometry, textures, determinism, finiteness, and triangle budgets |
