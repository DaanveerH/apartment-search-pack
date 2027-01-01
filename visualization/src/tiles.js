// City shapes from an OpenMapTiles-schema vector tile, ready to use as `surroundings` and `ground`.
// Fetching is the host's job: this module never touches the network.
import { readTile } from './mvt.js';
import { area } from './geo.js';

const WIDTH = { motorway: 22, trunk: 18, primary: 16, secondary: 14, tertiary: 12, minor: 9 };

/** bytes: one decompressed tile. A building cut by the tile's edge comes back in pieces, one per tile. */
export function readCity(bytes, { z, x, y }) {
  const surroundings = [], ground = [], n = 2 ** z;
  readTile(bytes, ['building', 'water', 'landcover', 'transportation'], (layer, ext, p, geom) => {
    const at = ([px, py]) => [((x + px / ext) / n) * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - (2 * (y + py / ext)) / n))) * 180) / Math.PI];
    if (layer === 'transportation') {
      if (WIDTH[p.class] && p.brunnel !== 'tunnel') for (const l of geom) if (l.length > 1) ground.push({ type: 'Feature', properties: { kind: 'road', width_m: WIDTH[p.class] }, geometry: { type: 'LineString', coordinates: l.map(at) } });
      return;
    }
    if (p.hide_3d || (layer === 'water' && p.brunnel === 'tunnel') || (layer === 'landcover' && !['grass', 'wood'].includes(p.class))) return;
    const properties = layer === 'building' ? { height_m: p.render_height > 0 ? p.render_height : null, base_m: p.render_min_height || 0 } : { kind: layer === 'water' ? 'water' : 'park' };
    // Group rings: positive tile-space area starts a new shape, negative is a hole in it.
    const polys = [];
    for (const g of geom) { if (g.length < 3) continue; if (area(g) > 0) polys.push([g]); else if (polys.length) polys.at(-1).push(g); }
    for (const poly of polys) (layer === 'building' ? surroundings : ground).push({ type: 'Feature', properties, geometry: { type: 'Polygon', coordinates: poly.map((r) => { const c = r.map(at); return [...c, c[0]]; }) } });
  });
  return { surroundings: { type: 'FeatureCollection', features: surroundings }, ground: { type: 'FeatureCollection', features: ground } };
}
