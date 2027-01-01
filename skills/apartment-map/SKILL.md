---
name: apartment-map
description: Prepare a private 3D map handoff for a rental shortlist. Use to group homes by building, describe route layers and mark unknown geometry or heights.
---

# Hand off a map scene

Work from the approved shortlist and geographic evidence. Stay local by default. A remote tile or geocoding lookup needs explicit approval for that service, data and purpose. Deliver the scene privately to the renter. For a requested external share, prepare a redacted preview, identify the recipient and wait for explicit authorization. Stop at the preview. Do not contact anyone. The renter handles distribution.

1. Match the city, shortlist revision, building IDs and listing IDs. Group multiple units under one building. Separate selected, interested, candidate and muted buildings. Include at most one focus. Supply a readable list of homes missing coordinates.
2. Check coordinate ranges and city bounds. Use named latitude and longitude for points, longitude then latitude for GeoJSON positions and route arrays. Verify rings close and the shape belongs to the correct building. Without a footprint use a pin. Without a location omit the marker and explain why.
3. Use sourced heights in meters. Label floor-based estimates and their method. When unknown leave height null and omit any invented mass. Keep unit floor separate from building height. Preserve actual heights for emphasized buildings. Disclose any scaling of surroundings and retain attribution.
4. Include only approved public or synthetic destinations and verified path segments for the chosen options. Remove sensitive endpoints and geometry that reveals them. Missing paths stay off the map. Distinguish a suggested layer from a rendered result.

## Return the scene

With the project files, read `city.json`, `listings.json`, `shortlist.json`, approved `commutes.json` and licensed geometry. Return one `map-scene.json` object under the map-scene contract. Check every home against its building, every route against a known destination, and include attributions. Supply a text alternative. A scene can be prepared without rendering it.

With pasted descriptions only, return a map brief giving selected homes, grouping, price basis, height evidence, uncertainty, route omissions, data dates and credits. Mark missing details unknown and state what cannot be placed or drawn. If the request includes a commute comparison, keep the times and disrupted-day fallback in the same private response.

**Example input** — “Pavilion 4B, building p, known point, no footprint or height, ferry duration only.”

**Example output** — Group 4B under p. Request a pin with unknown height, no ferry line and a text note giving the trip time if supplied. No model, route, floor view or external upload is implied.
