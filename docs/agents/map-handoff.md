# Hand off the shortlist to a 3D map

[Workflow](index.md) · [Reusable skill](../../skills/apartment-map/SKILL.md) · [Prepare a draft](drafts.md)

The handoff is a private [map scene](../../contracts/map-scene.schema.json) and a short text equivalent. It can be reviewed without a renderer. If the assistant cannot read the schema or has no file access, use the brief below. Do not claim to have drawn a map.

## Select the minimum inputs

| From | Use | Leave out |
| --- | --- | --- |
| [City](examples/city.json) and authorized geographic data | Bounds, public landmarks, geometry provenance, currency and required credits | Private geocoder requests and sensitive source URLs |
| [Listings](examples/listings.json) | Stable building and home IDs, confirmed point, floor evidence, short label | Contacts, raw observations, personal notes and signatures |
| [Shortlist](examples/shortlist.json) | Visible candidates, selected home, cost basis, uncertainty and interest needed for the private view | Household details, full criteria and excluded homes outside the view |
| [Commutes](examples/commutes.json) | Selected option per destination, supported path segments and approved public anchors | Precise private endpoints, sensitive route tails and inferred paths |

Preview external disclosures separately. Tiles and geocoding requests can reveal a search area. Screenshots, share links, route lines, saved camera positions and labels can expose destinations even when names are removed. Keep the scene local unless the user explicitly approves the specific recipient or service, purpose and exact content. Prefer the text brief when map assets cannot be used privately. Never publish or contact anyone from this workflow.

## Construct and check the scene

1. Match city IDs and select a consistent snapshot. Join homes to buildings by ID, never by display name. Put multiple units in the same building's `homes` array. Show unlocated homes in a separate list. Do not move an unknown home to the city center.
2. Fit the camera to the selected homes or a chosen focus. With the [shared emphasis rules](../../aptsearch/rules.py), one selected building is `focus`. Next come interested, favorite or visiting homes, then candidates. Passed or failed homes without another active unit are muted. Preserve the filter set when moving between list and map.
3. Use `{lat, lng}` for named points. For a footprint or path use [GeoJSON longitude, latitude order](https://www.rfc-editor.org/rfc/rfc7946#section-3.1.1). Check city bounds, coordinate order, ownership of the footprint, closed rings and at least two positions per path. The project accepts Polygon or MultiPolygon footprints. Without one, use a pin.
4. Distinguish surveyed height, an explicit floor-count estimate and unknown height. Supply meters and the estimate's basis. An unknown height is null with `height_basis=unknown`. A floor number is a separate fact. Never infer private views, light, unit orientation or building height from a unit number.
5. The [scene builder](../../core/scene.py) sets `confirmed` when at least one home in the building is active. A confirmed marker can still have an estimated height. Use an outline for an unconfirmed building. Preserve the height of emphasized buildings. If the context is shortened for legibility, use `style=scaled`, a scale below 1 and a visible `scale_note`. Show the full-height context before comparing obstructions. Include credits and data dates.
6. Join each route to the correct building and destination. Copy only supported paths from the chosen option, in travel order. Keep gaps between segments. Never draw a direct connector across water or infer a bike route from a walk time. If geometry is missing, show a timed text leg and omit the line.

## Example handoff

**Input** — The [fictional block plan](examples/footprints.geojson) supplies Pavilion's footprint and six floors. The May 1 unit sheet identifies 4B on floor 4. The trip provider supplies only the ridden paths of A1 and B2. The renter selected Pavilion.

**Output** — [Review the complete scene](examples/map-scene.json). The equivalent manual brief is ready to copy.

> Lumen Bay, May 1, 2030. Focus Pavilion, building p, home p-4b. Center on latitude 0.18, longitude −22.40. Use the supplied footprint. Six floors at an assumed 3 m each give an estimated 18 m. Label the estimate. Highlight floor 4 from the unit sheet. The displayed $2,435 includes mandatory charges on gross rent. Show the Favorite badge and keep the laundry question in the list. Reduce surrounding heights to 50% with a visible note. Show the public bus A1 and ferry B2 segments only. Walk paths are unavailable. Trips on May 7 take 31 and 34 minutes respectively. Credit the fictional Lumen Bay block plan and trip data.

**Review before use** — Selecting 4B should identify the same row and cost in the list. Changing the focus must leave at most one focused building. Removing the footprint should yield a pin. Removing either route path should leave its duration readable. A list of homes, costs, uncertainties and routes must remain usable if tiles or 3D support fail.
