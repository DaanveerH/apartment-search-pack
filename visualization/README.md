# 3D shortlist map

Draws any `map-scene` as a 3D city. Shortlisted buildings stand at their true height in full color. Everything else is lower and paler, and a notice on the map says by how much.

It runs in the browser from plain files: no build step, no network requests, no tile server, no accounts.

```
cd visualization
python3 -m http.server 8000 --bind 127.0.0.1     # then open http://127.0.0.1:8000/demo/
```

The demo is a hand-drawn approximation of Williamsburg, Brooklyn, and the Lower East Side across the East River. **All nine sample buildings, listings, prices, destinations and journeys are fictional.** Street positions, landmark dimensions and transit paths are schematic. The demo reads no search results or private files.

Choose **Domino Refinery** for a close-up of the brick shell and nine-tier glass vault, or **Bridge** for the steel towers and suspension cables. **Dusk** switches the lighting. **Reset** returns to the opening view. The surrounding model starts at 70% height. **True heights** restores its modeled dimensions. Run `node demo/make-city.mjs` to regenerate the three data files deterministically.

Public design references include [PAU’s refinery project](https://pau.studio/work/the-domino-sugar-refinery-reimagined/), [Domino Park’s Artifact Walk](https://www.dominopark.com/news/golden-hour-bliss-domino-park-is-nyc-s-ultimate-sunset-spot) and [NYC DOT’s bridge description](https://www.nyc.gov/html/dot/html/infrastructure/williamsburg-bridge.shtml).

## Use it

```js
import { mount, buildingList } from "/visualization/src/index.js";

const view = mount(element, scene, { surroundings, ground, onSelect: (buildingId) => {} });
const list = buildingList(sidebar, view, { onToggle: (buildingId, wanted) => {} });

view.update(scene);            // new scene; camera and selection stay
view.select(buildingId);       // or null; does not call onSelect
view.setEmphasis(buildingId, "interested");  // show a click at once; null goes back to the scene
view.destroy();
```

`createMap(element, { scene, tiles })` from `docs/architecture.md` returns the same view, with `setScene`.

| Option | Meaning |
| --- | --- |
| `surroundings` | GeoJSON polygons of other buildings, with `height_m` and optional `base_m`, `building_id` and `material` |
| `ground` | GeoJSON with `kind`: `water`, `park` or `pier` polygons, `road` lines with `width_m` |
| `tiles` | `{ zoom, load(z, x, y) }`, where `load` returns the bytes of an OpenMapTiles vector tile, or null. Your page does the fetching and must add the tile credit to `attributions` |
| `mode` | `"auto"`, or `"plan"` for the flat map |
| `spotlight` | Default true, see below |
| `onSelect`, `onHover` | Called for what the person does, never for calls from code |

A surroundings feature can use `material` values `default`, `brick`, `glass`, `steel` or `landmark` (limestone). Missing or unrecognized values use plaster. Stack polygons with `base_m` and `height_m` measured from the same ground level. Every material follows the scene’s scale, opacity and visibility. The flat plan uses the same material families.

Two optional GeoJSON properties help with layered scenes. A `place_id` matching a scene place lifts its 3D label above the highest associated polygon. A polygon marked `route_deck: true` carries route vertices inside its outline at its modeled height. Include vertices on either side of a span and at grade changes, since the renderer interpolates between points.

Use `view.lookAt(camera)` with the same center, zoom, pitch and bearing fields as the scene camera to visit a 3D viewpoint without changing the reset position.

Also on the view: `hover`, `fit`, `reset`, `topDown`, `setTrueHeights`, `setSpotlight`, `setTheme`, `mode` (`"3d"` or `"plan"`), `available`, `problems`, and `on("select" | "hover" | "ready" | "error" | "change", fn)`, which returns a function that stops listening. A scene that cannot be read throws and leaves the current one in place.

The element needs a height. If it has none yet, or the style sheet is still loading, the opening view and any `fit` or `select` are framed again once the real size is known. The module does not check a scene against the full contract; use `aptsearch.contracts` for that.

**Content security policy.** `script-src 'self'; style-src 'self'` is enough for the module. It uses no eval, workers, blobs, fonts, images or inline style text. It adds a link to `city-view.css` if the page has none.

**MapLibre.** To draw the same model over your own MapLibre GL JS map, use `addToMap(map, scene, options)` from `src/maplibre.js`. MapLibre is not included. It was tried once by hand with 6.23.1 on a blank background; no check here covers it.

## What it will and will not show

- A highlighted building is drawn at its true height, never above it. It rises because the rest is lowered.
- Meshes always hold true heights. One number scales them on screen, and the notice prints that same number, even if `scale_note` says something else. A note with a different percentage is left out. **True heights** turns scaling off.
- **Spotlight shortlist**: once something is shortlisted, `candidate` buildings are lowered with the rest. They stay marked as candidates in the list. This goes one step further than the shared rule that only `muted` buildings shrink, so it is a visible switch. Pass `spotlight: false` to follow the shared rule.
- Being selected is not being shortlisted. A scene that marks a building `focus` does not say which it is, so the map says only "Selected" and does not count it as shortlisted, unless the scene before it did.
- An unknown height is a flat outline and a missing outline is a pin. Both are counted or described in words.
- An unconfirmed building is a dashed glass box. A floor that cannot fit in the building is reported, not drawn. Floors are placed at 3.1 m each, so the bright band is approximate.
- Scene text is inserted as text, never as markup.

## Without 3D

Without WebGL 2, or if the graphics context is lost for good, the same scene appears as a flat plan with heights written beside the buildings. `available` is then false. People can also choose **Flat map** themselves.

Buildings are real buttons in both views and in the list. Arrow keys move the 3D map, Shift with arrow keys turns and tilts it, plus and minus zoom. Reduced motion is respected. State is shown by height, outline, a check mark and words as well as color.

## Test

```
node --test tests/*.test.mjs          # Node 20 or later, nothing to install
node tests/browser.mjs                # needs Chrome and an existing playwright-core
```

The browser checks use the installed Google Chrome. `PLAYWRIGHT_CORE` and `AXE_CORE` can point at package folders you already have; 1.66.1 and 4.14.1 are known to work:

```
PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core AXE_CORE=/path/to/node_modules/axe-core node tests/browser.mjs
```

Without axe-core the two accessibility scans print `skip`. `--shots FOLDER` saves screenshots.

## Gaps

- A building in `focus` loses its shortlist state in `map-scene`. A separate field for it would let the map name both.
- `map-scene` has no surroundings geometry, so pages must pass `surroundings` separately. Without it, highlighted buildings stand on an empty plain.
- A route cannot say that it is a rough line rather than a followed path, so the map cannot either.
- A scene gives home floors but not the number of floors or a storey height.
- A building cut by a tile edge is drawn in pieces. Only the nine tiles around the starting view are loaded.
- Very long buildings, over about 1.6 km from the middle of their block, are left out and counted.
- Not carried over from the earlier map: the view from a home's window, walking directions, and transit and bike-station layers. The window view needs true surroundings, so it should not be combined with scaling.

## Where the code comes from

The renderer, meshes, signs, tile reader and framing are adapted from the project owner's own earlier apartment map. Its place names, listings, addresses, photos, routes and fonts were left out. `vendor/earcut` is by Mapbox under the ISC license, included beside it. The project uses the [MIT License](../LICENSE). See [third-party notices](../THIRD_PARTY_NOTICES.md) for bundled components and their licenses.
