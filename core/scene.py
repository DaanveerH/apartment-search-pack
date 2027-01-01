"""Builds the map scene: which buildings to stress, what to call them and which measured paths to draw."""
import math

from aptsearch import contracts, rules

from . import text
from .commute import judge
from .listings import ENDED
from .shortlist import travel_day

SURROUNDINGS = {"style": "scaled", "opacity": 0.35, "height_scale": 0.4, "scale_note": "Other buildings are drawn at 40% of their height."}


class Scenes:
    """The SceneBuilder port. Destinations and routes need the preferences, so they are given here; without them neither is drawn."""

    def __init__(self, preferences=None, surroundings=None, theme="day"):
        self.preferences, self.surroundings, self.theme = preferences, surroundings or SURROUNDINGS, theme

    def build(self, city, listings, shortlist, commutes, footprints, selected, now):
        """Buildings nobody gave a location for are left off the map, never placed by guess; see unplaced()."""
        entries = {e["listing_id"]: e for e in shortlist["entries"]}
        shapes = {f["properties"]["building_id"]: f for f in (footprints or {}).get("features", []) if (f.get("properties") or {}).get("building_id")}
        homes = {}
        for l in sorted(listings, key=lambda l: l["id"]):
            if l["id"] in entries:
                homes.setdefault(l["building"]["id"], []).append(l)
        buildings = [self._building(id_, group, entries, shapes.get(id_), id_ == selected) for id_, group in homes.items() if _location(group)]
        prefs = self.preferences
        places = [{"id": d["id"], "name": d["label"], "kind": "destination", "location": d["location"]} for d in (prefs or {}).get("destinations", [])]
        taken = {p["id"] for p in places}
        places += [{"id": x["id"], "name": x["name"], "kind": "landmark", "location": x["location"]} for x in city["landmarks"] if x["id"] not in taken]
        credits = [d["attribution"] for d in city["datasets"]] + [c["provider"]["attribution"] for c in commutes]
        return contracts.require("map-scene", {
            "schema_version": "1.0", "city_id": city["id"], "generated_at": text.stamp(now, city), "theme": self.theme, "camera": _camera(city, buildings, selected),
            "buildings": buildings, "surroundings": dict(self.surroundings), "routes": self._routes(homes.get(selected), commutes, city, now), "places": places,
            "attributions": list(dict.fromkeys(c for c in credits if c)) or ["Synthetic data" if city["synthetic"] else f"{city['name']} city pack"]})

    @staticmethod
    def _building(id_, group, entries, shape, selected):
        mine = [entries[l["id"]] for l in group]
        open_homes = [l for l in group if l["status"] not in ENDED]
        costs = [entries[l["id"]]["monthly_cost"] for l in open_homes if entries[l["id"]]["monthly_cost"] is not None]
        price = text.money_text(min(costs), group[0]["rent"]["currency"]) if costs else None
        about = (shape or {}).get("properties", {})
        height, basis = about.get("height_m"), about.get("height_basis", "unknown")
        interest = {e["interest"] for e in mine}
        return {"building_id": id_, "name": next((l["building"]["name"] for l in group if l["building"]["name"]), group[0]["building"]["address"]),
                "label": f"{len(open_homes)} from {price}" if price and len(open_homes) > 1 else price, "location": _location(group),
                "footprint": shape["geometry"] if shape else None, "height_m": None if basis == "unknown" else height,
                "height_basis": "unknown" if height is None else basis, "emphasis": rules.emphasis(mine, selected),
                "confirmed": any(l["status"] == "active" for l in group),
                "homes": [{"listing_id": l["id"], "floor": l["floor"], "floor_estimated": _derived(l, "floor")} for l in group],
                "badge": next((words for key, words in (("visiting", "Visiting"), ("favorite", "Favorite")) if key in interest), None)}

    def _routes(self, group, commutes, city, now):
        """The best trip to each destination from the selected building. Only paths a provider supplied are drawn."""
        if not group or not self.preferences or not _location(group):
            return []
        building, out = {**group[0]["building"], "location": _location(group)}, []
        day = travel_day(self.preferences, text.local_day(now, city).isoformat())
        trips = {c["destination_id"]: c for c in commutes if c["building_id"] == building["id"]}
        for d in self.preferences["destinations"]:
            option = judge(trips.get(d["id"]), d, self.preferences, building, day)["option"]
            parts = [{k: g[k] for k in ("mode", "line", "color", "path")} for g in (option or {}).get("legs", []) if g["path"]]
            if parts:
                out.append({"id": text.make_id(building["id"], d["id"]), "building_id": building["id"], "destination_id": d["id"], "parts": parts})
        return out


def unplaced(listings):
    """Homes the map cannot show because no source gave their building a location."""
    placed = {l["building"]["id"] for l in listings if l["building"]["location"]}
    return [l["id"] for l in listings if l["building"]["id"] not in placed]


def _location(group):
    return next((l["building"]["location"] for l in group if l["building"]["location"]), None)


def _derived(l, field):
    source = l["field_sources"].get(field)
    return any(o["id"] == source and o["method"] == "derived" for o in l["observations"])


def _camera(city, buildings, selected):
    points = [b["location"] for b in buildings if b["building_id"] == selected] or [b["location"] for b in buildings if b["emphasis"] != "muted"] \
        or [b["location"] for b in buildings]
    if not points:
        return {"center": city["center"], "zoom": 12, "pitch": 50, "bearing": 0}
    lats, lngs = [p["lat"] for p in points], [p["lng"] for p in points]
    center = {"lat": round((min(lats) + max(lats)) / 2, 6), "lng": round((min(lngs) + max(lngs)) / 2, 6)}
    span = max(max(lats) - min(lats), (max(lngs) - min(lngs)) * math.cos(math.radians(center["lat"])), 0.003)
    return {"center": center, "zoom": round(min(16, max(9, math.log2(360 / span) - 1)), 1), "pitch": 60, "bearing": 20}
