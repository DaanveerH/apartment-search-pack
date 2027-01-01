"""Writes the sample city. Everything here is invented: the place, the homes, the timetables and the people.

    python3 starter/sample/build.py           rewrite the files in starter/sample/
    python3 starter/sample/build.py --check   fail if they differ from what this script makes

Positions are metres east and north of a point in the open Atlantic, so nothing can be mistaken for a real address.
Contact details use reserved example.com addresses and 555-01xx numbers.
"""
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

CITY, NOW, TODAY = "port-linden", "2027-01-05T09:30:00+00:00", "2027-01-05"
LAT, LNG = 12.0, -45.0
WALK, RIDE, TRAM, BUS, BOAT = 78, 215, 340, 260, 230          # metres a minute


def point(x, y):
    return {"lat": round(LAT + y / 110_600, 6), "lng": round(LNG + x / (111_320 * math.cos(math.radians(LAT))), 6)}


def coord(xy):
    p = point(*xy)
    return [p["lng"], p["lat"]]


def bend(a, b):
    """Streets run north-south and east-west, so walks and rides turn one corner."""
    return [a, b] if a[0] == b[0] or a[1] == b[1] else [a, (b[0], a[1]), b]


def length(path):
    return sum(math.dist(p, q) for p, q in zip(path, path[1:]))


# ---- the city -------------------------------------------------------------------

HOODS = {"quill-point": ("Quill Point", (-700, 60)), "lantern-hill": ("Lantern Hill", (-60, 980)), "orchard-steps": ("Orchard Steps", (260, -900)),
         "low-meadow": ("Low Meadow", (-1700, -760)), "saltworks": ("Saltworks", (1500, -60))}
STOPS = {"Lantern Hill": (0, 1000), "Library Square": (200, 160), "Orchard Steps": (300, -840), "Quill Point": (-640, 60),
         "Eastbank": (1560, 420), "Low Meadow": (-1640, -720), "City Pier": (440, -60), "Saltworks Pier": (1060, -60)}
LINES = {  # line: (mode, colour, minutes between departures, metres a minute, stops in order)
    "1": ("tram", "#7A3E9D", 8, TRAM, ["Lantern Hill", "Library Square", "Orchard Steps"]),
    "2": ("tram", "#B4430F", 10, TRAM, ["Quill Point", "Library Square", "Eastbank"]),
    "14": ("bus", "#1D5FBF", 15, BUS, ["Low Meadow", "Quill Point", "Library Square"]),
    "Ferry": ("ferry", "#0B7285", 20, BOAT, ["City Pier", "Saltworks Pier"])}
FERRY_WORKS = {"id": "ferry-winter-works", "effect": "delays", "from": "2027-01-04", "until": "2027-04-01",
               "text": "Pier works: boats may run up to 15 minutes late.", "url": "https://example.com/port-linden/ferry"}

GROW = 1.0   # stretches the whole plan; larger means longer trips and a wider map
RIVER = 750 * GROW


def grown(xy):
    return (round(xy[0] * GROW), round(xy[1] * GROW))


STOPS = {k: grown(v) for k, v in STOPS.items()}

city = {
    "schema_version": "1.0", "id": CITY, "name": "Port Linden (sample)", "synthetic": True, "country": "XX", "timezone": "UTC", "locale": "en-US",
    "currency": "USD", "area_unit": "sqft", "center": point(150, 100),
    "bounds": {"south": point(0, -2000 * GROW)["lat"], "west": point(-2500 * GROW, 0)["lng"], "north": point(0, 1800 * GROW)["lat"], "east": point(2400 * GROW, 0)["lng"]},
    "neighborhoods": [{"id": k, "name": n, "location": point(*grown(p))} for k, (n, p) in HOODS.items()],
    "landmarks": [{"id": "harbor-library", "name": "Harbor Library", "kind": "library", "location": point(*grown((230, 230)))},
                  {"id": "city-pier", "name": "City Pier", "kind": "ferry landing", "location": point(*STOPS["City Pier"])}],
    "travel_modes": ["walk", "bike", "bikeshare", "tram", "bus", "ferry"], "disruptions": [FERRY_WORKS],
    "datasets": [{"id": "sample-timetable", "kind": "timetable", "name": "Invented timetable for the sample city", "url": None, "license": "Made for this project",
                  "attribution": None, "as_of": TODAY, "valid_until": None, "path": None}],
    "rental_notes": ["This city is invented. In a real city pack, these notes say how fees, deposits and applications usually work and where to check it."]}

# ---- who is looking ---------------------------------------------------------------

GOALS = {k: (label, who, grown(at), by) for k, (label, who, at, by) in {"library": ("Harbor Library", "robin", (230, 230), "09:00"), "workshop": ("Eastbank Workshop", "sam", (1640, 520), "08:30")}.items()}


def goal(id_, days, typical, worst, modes, walk):
    label, person, at, by = GOALS[id_]
    return {"id": id_, "label": label, "person_id": person, "location": point(*at), "arrive_by": by, "days": days, "strength": "must", "max_typical_minutes": typical,
            "max_worst_case_minutes": worst, "allowed_modes": modes, "allow_mixed": True, "max_transfers": 1, "max_walk_minutes": walk}


preferences = {
    "schema_version": "1.0", "id": "sample-search", "city_id": CITY, "updated_at": NOW,
    "people": [{"id": "robin", "label": "Robin"}, {"id": "sam", "label": "Sam"}],
    "budget": {"currency": "USD", "comfort_max": 3200, "hard_max": 3700, "over_limit": "rule_out", "qualify_max": 4000, "basis": "net_effective", "include_required_fees": True},
    "move_in": {"earliest": "2027-02-01", "latest": "2027-03-15"}, "lease_months": {"min": 12, "max": None}, "bedrooms": {"min": 1, "max": 2}, "min_area": 550,
    "areas": {"only": [], "prefer": ["quill-point"], "avoid": ["low-meadow"], "exclude": []},
    "wants": [{"feature": "pets", "accept": ["allowed", "limited"], "strength": "must"}, {"feature": "laundry", "accept": ["in_unit"], "strength": "prefer"},
              {"feature": "outdoor", "accept": ["private"], "strength": "prefer"}, {"feature": "view", "accept": ["yes"], "strength": "prefer"}],
    "destinations": [goal("library", ["mon", "tue", "wed", "thu", "fri"], 22, 30, ["walk", "bikeshare", "tram", "bus", "ferry"], 12),
                     goal("workshop", ["mon", "tue", "wed", "thu"], 26, 38, ["walk", "tram", "bus", "ferry"], 12)],
    "preferred_buildings": ["quill-tower"], "excluded_homes": [],
    "weights": {"cost": 8, "commute": 8, "features": 6, "space": 4, "timing": 3, "area": 4}, "show_unconfirmed": True,
    "contact": {"drafts_enabled": False, "signature": None, "follow_up_after_days": 3},
    "assumptions": [{"field": "min_area", "note": "Nobody gave a smallest size, so 550 sq ft was assumed."}]}

# ---- homes ------------------------------------------------------------------------


def source(id_, name, kind, method, permission, basis, complete=(), note=None):
    return {"schema_version": "1.0", "id": id_, "name": name, "city_ids": [CITY], "kind": kind, "homepage": "https://example.com/port-linden",
            "access": {"method": method, "permission": permission, "automated": False, "basis": basis, "docs_url": None, "terms_url": None, "reviewed_on": TODAY},
            "requires_env": [], "limits": {"min_interval_minutes": None, "max_requests_per_day": None, "retention": None},
            "coverage": {"complete": bool(complete), "building_ids": list(complete), "note": note}, "attribution": None}


sources = [
    source("sample-leasing", "Sample leasing list", "official_building", "user_export", "permitted", "Invented for the sample city.", ["quill-tower", "canal-house", "lantern-court"]),
    source("sample-portal", "Sample portal alert", "portal", "email_alert", "permitted", "Invented for the sample city.", note="Lists some homes, never all of them."),
    source("by-hand", "Added by hand", "user", "manual_entry", "permitted", "Typed in by the person searching.")]
METHOD = {s["id"]: s["access"]["method"] for s in sources}

BUILDINGS = {  # id: (name, address, neighbourhood, position, floors, footprint in metres)
    "quill-tower": ("Quill Tower", "14 Quill Street", "quill-point", (-560, 190), 21, (34, 30)),
    "canal-house": ("Canal House", "3 Canal Walk", "quill-point", (-860, -120), 7, (40, 22)),
    "lantern-court": ("Lantern Court", "88 Lantern Road", "lantern-hill", (110, 900), 9, (44, 30)),
    "hilltop-house": ("Hilltop House", "120 Lantern Road", "lantern-hill", (-190, 1120), 14, (30, 30)),
    "orchard-mews": ("Orchard Mews", "9 Orchard Lane", "orchard-steps", (560, -1180), 4, (52, 18)),
    "linden-row": ("Linden Row", "41 Linden Row", "orchard-steps", (190, -640), 8, (36, 24)),
    "saltworks-lofts": ("Saltworks Lofts", "2 Brine Yard", "saltworks", (1180, 60), 6, (60, 28)),
    "meadow-terrace": ("Meadow Terrace", "210 Meadow Avenue", "low-meadow", (-1980, -1010), 5, (56, 20)),
    "depot-flats": ("Depot Flats", "Depot Street, number not published", "lantern-hill", None, None, None)}
BUILDINGS = {k: (n, a, h, at and grown(at), *rest) for k, (n, a, h, at, *rest) in BUILDINGS.items()}
OFFICE = {"name": "Sample leasing office", "role": "Leasing office", "email": "leasing@example.com", "phone": "555-0100", "url": "https://example.com/port-linden/contact"}


def home(building, unit, claims, *more, status="active", missed=0, floor=None, prices=(), conflicts=(), flags=(), first="2026-12-20", office=True, src="sample-leasing"):
    """The first source to mention a field is the one shown. Later ones only fill gaps or disagree."""
    name, address, hood, at, *_ = BUILDINGS[building]
    id_ = f"{building}:{unit.lower()}" if unit else building
    base = {"building.name": name, "building.address": address, "building.neighborhood_id": hood, **({"building.location": point(*at)} if at else {}),
            **({"unit": unit} if unit else {}), **({"floor": floor} if floor is not None else {}), **claims}
    seen_at = "2027-01-03T08:00:00+00:00" if missed else "2027-01-05T07:00:00+00:00"
    observations = [{"id": f"{id_}:o{i}", "source_id": s, "source_key": None, "method": METHOD[s], "observed_at": when, "url": f"https://example.com/port-linden/{building}",
                     "claims": c, "note": note} for i, (s, c, when, note) in enumerate([(src, base, seen_at, None), *more], 1)]
    shown, origin = {}, {}
    for o in observations:
        for k, v in o["claims"].items():
            if k not in shown:
                shown[k], origin[k] = v, o["id"]
    get = shown.get
    history = [{"at": f"{d}T07:00:00+00:00", "gross": g, "net_effective": n, "observation_id": observations[0]["id"]} for d, g, n in
               (*prices, *([(first if not prices else "2027-01-05", get("rent.gross"), get("rent.net_effective"))] if get("rent.gross") else []))]
    return {
        "schema_version": "1.0", "id": id_, "city_id": CITY,
        "building": {"id": building, "name": get("building.name"), "address": address, "neighborhood_id": hood, "location": get("building.location")},
        "unit": get("unit"), "status": status,
        "rent": {"currency": "USD", "period": "month", **{k: get(f"rent.{k}") for k in ("gross", "net_effective", "required_fees", "concession", "lease_months")}},
        "size": {**{k: get(f"size.{k}") for k in ("bedrooms", "bathrooms", "area")}, "area_unit": "sqft"}, "floor": get("floor"), "available_from": get("available_from"),
        "features": {k: get(f"features.{k}") for k in ("outdoor", "laundry", "view", "elevator", "step_free", "pets", "furnished", "cooling", "dishwasher", "parking")},
        "contact": {**OFFICE, "observation_id": observations[0]["id"]} if office else None,
        "links": [{"label": "Sample listing page", "url": f"https://example.com/port-linden/{building}"}], "flags": [{"level": a, "text": b} for a, b in flags],
        "conflicts": [{"field": f, "observation_ids": [observations[a]["id"], observations[b]["id"]], "note": note} for f, a, b, note in conflicts],
        "first_seen_at": f"{first}T07:00:00+00:00", "last_checked_at": "2027-01-05T07:00:00+00:00", "missed_checks": missed, "price_history": history,
        "observations": observations, "field_sources": origin}


def about(gross=None, net=None, fees=None, beds=1, baths=1, area=None, free=None, deal=None, months=12, **features):
    claims = {"rent.gross": gross, "rent.net_effective": net, "rent.required_fees": fees, "rent.concession": deal, "rent.lease_months": months, "size.bedrooms": beds,
              "size.bathrooms": baths, "size.area": area, "available_from": free, **{f"features.{k}": v for k, v in features.items()}}
    return {k: v for k, v in claims.items() if v is not None}


listings = [
    home("quill-tower", "12C", about(3450, 3163, 45, area=690, free="2027-02-10", deal="1 month free on 12", outdoor="private", laundry="in_unit", view="yes", elevator="yes",
                                     step_free="yes", pets="allowed", furnished="no", cooling="central", dishwasher="yes", parking="available"), floor=12, first="2026-12-28"),
    home("quill-tower", "5A", about(3180, None, 45, area=610, free="2027-02-01", outdoor="none", laundry="in_unit", view="no", elevator="yes", step_free="yes", pets="allowed",
                                    furnished="no", cooling="central", dishwasher="yes", parking="available"), floor=5, prices=[("2026-12-22", 3350, None)], first="2026-12-22"),
    home("canal-house", "2B", about(2890, None, 0, area=640, free="2027-02-15", outdoor="shared", laundry="building", elevator="yes", pets="limited", dishwasher="yes"), floor=2,
         status="unconfirmed", missed=1, first="2026-12-18", flags=[("warn", "Missing from the latest full list. One more miss and it counts as gone.")]),
    home("lantern-court", "3F", about(2950, None, 60, area=655, free="2027-02-20", outdoor="private", laundry="building", elevator="yes", cooling="unit", dishwasher="yes"),
         ("sample-portal", {"rent.gross": 3050}, "2027-01-04T18:20:00+00:00", "From an alert message."), floor=3, first="2026-12-30",
         conflicts=[("rent.gross", 0, 1, "The building says $2,950. The portal alert says $3,050.")]),
    home("lantern-court", "7A", about(3120, None, 60, area=700, free="2027-02-01", laundry="building", elevator="yes", pets="allowed", dishwasher="yes"), floor=7, status="in_contract", first="2026-12-15"),
    home("hilltop-house", "8D", about(4150, None, 80, beds=2, baths=2, area=980, free="2027-03-01", outdoor="private", laundry="in_unit", view="yes", elevator="yes", step_free="yes",
                                      pets="allowed", cooling="central", dishwasher="yes", parking="included"), floor=8, first="2026-12-29", src="sample-portal"),
    home("orchard-mews", "2", about(3300, None, None, beds=2, area=870, free="2027-02-01", outdoor="private", laundry="in_unit", view="no", elevator="no", step_free="no", pets="allowed",
                                    dishwasher="yes"), floor=1, first="2026-12-27", src="sample-portal"),
    home("linden-row", "6E", about(None, None, None, area=600, months=None, outdoor="none", laundry="building", elevator="yes", pets="limited"), floor=6, first="2027-01-04", src="by-hand", office=False,
         flags=[("info", "Heard about from a neighbor. The rent has not been published.")]),
    home("saltworks-lofts", "4B", about(3390, None, 35, area=820, free="now", outdoor="none", laundry="in_unit", view="yes", elevator="yes", step_free="yes", pets="allowed", cooling="central",
                                        dishwasher="yes", parking="available"), floor=4, first="2027-01-02", src="sample-portal"),
    home("meadow-terrace", "1R", about(2250, None, 0, area=720, free="2027-02-01", outdoor="private", laundry="none", view="no", elevator="no", step_free="yes", pets="allowed", parking="included"),
         floor=0, first="2026-12-19", src="sample-portal"),
    home("depot-flats", "3C", about(2780, None, None, area=580, free="2027-02-15", laundry="building", elevator="no", pets="allowed"), floor=3, first="2027-01-05", src="sample-portal", office=False,
         flags=[("warn", "The exact address has not been published, so trips cannot be measured.")])]

changes = [{"id": f"change-{i}", "at": f"{at}+00:00", "type": t, "listing_id": l, "source_id": s, "text": x} for i, (at, t, l, s, x) in enumerate([
    ("2027-01-05T07:00:00", "status", "canal-house:2b", "sample-leasing", "Canal House 2B was missing from the building's full list for the first time."),
    ("2027-01-05T07:00:00", "price", "quill-tower:5a", "sample-leasing", "Quill Tower 5A dropped from $3,350 to $3,180."),
    ("2027-01-05T07:00:00", "new", "depot-flats:3c", "sample-portal", "Depot Flats 3C is new."),
    ("2027-01-04T07:00:00", "new", "linden-row:6e", "by-hand", "Linden Row 6E was added by hand.")], 1)]

# ---- trips ------------------------------------------------------------------------


def minutes(best, typical, worst):
    return {"best": round(best), "typical": round(typical), "worst": None if worst is None else round(worst)}


def leg(mode, line, a, b, path, times, color=None):
    return {"mode": mode, "line": line, "from": a, "to": b, "minutes": minutes(*times), "color": color, "path": [coord(p) for p in path]}


BRIDGE = (grown((447, 207)), grown((1059, 324)))      # the tram bridge, which people may also walk across


def walk(a, b, start, end):
    path = bend(start, end)
    if (start[0] > RIVER) != (end[0] > RIVER):
        near, far = BRIDGE if start[0] < RIVER else BRIDGE[::-1]
        path = [*bend(start, near), *bend(far, end)]
    t = max(1, length(path) / WALK)
    return leg("walk", None, a, b, path, (t * .9, t, t * 1.15))


def trip(id_, legs, wait, basis, evidence, by, transfers=0, disruptions=()):
    total = {k: sum(g["minutes"][k] for g in legs) + wait[i] if all(g["minutes"][k] is not None for g in legs) and wait[i] is not None else None
             for i, k in enumerate(("best", "typical", "worst"))}
    arrive = int(by[:2]) * 60 + int(by[3:]) - 3
    clock = lambda m: f"{m // 60:02d}:{m % 60:02d}"
    return {"id": id_, "door_to_door": total, "worst_basis": basis if total["worst"] is not None else "unknown", "evidence": evidence,
            "depart_at": clock(arrive - total["typical"]) if evidence == "scheduled" else None, "arrive_at": clock(arrive) if evidence == "scheduled" else None,
            "transfers": transfers, "walk_minutes": sum(g["minutes"]["typical"] for g in legs if g["mode"] == "walk"), "legs": legs, "disruptions": list(disruptions)}


def ride(line, a, b):
    mode, color, _, speed, stops = LINES[line]
    i, j = stops.index(a), stops.index(b)
    path = [STOPS[s] for s in (stops[i:j + 1] if i < j else stops[j:i + 1][::-1])]
    t = length(path) / speed + 1
    return leg(mode, line, a, b, path, (t * .95, t, t * 1.2), color)


def nearest(at, line):
    return min(LINES[line][4], key=lambda s: length(bend(at, STOPS[s])))


def options(at, goal_id):
    label, _, end, by = GOALS[goal_id]
    out, river = [], (at[0] > RIVER) != (end[0] > RIVER)
    foot = walk("Home", label, at, end)
    if foot["minutes"]["typical"] <= 150:
        out.append(trip("walk", [foot], (0, 0, 0), "assumed_buffer", "estimated", by))
    land = [line for line in LINES if line != "Ferry"]
    plans = [[x] for x in land] + [[x, y] for x in land for y in land if x != y]
    for plan in plans:
        a, z = nearest(at, plan[0]), nearest(end, plan[-1])
        if len(plan) == 1:
            rides = [ride(plan[0], a, z)] if a != z else None
        else:
            swap = next((s for s in ("Library Square", "Quill Point") if all(s in LINES[x][4] for x in plan)), None)
            rides = [ride(plan[0], a, swap), ride(plan[1], swap, z)] if swap and swap not in (a, z) else None
        if not rides:
            continue
        every = [LINES[x][2] for x in plan]
        wait = (1 * len(plan), sum(every) / 2 / len(plan), sum(every))
        out.append(trip("-".join([rides[0]["mode"], *plan]).lower(), [walk("Home", f"{a} stop", at, STOPS[a]), *rides, walk(f"{z} stop", label, STOPS[z], end)],
                        [round(w) for w in wait], "missed_connection" if len(plan) > 1 else "frequency", "scheduled", by, len(plan) - 1))
    if not river:
        path = bend(at, end)
        t = length(path) / RIDE + 1
        if t < 45:
            out.append(trip("bikeshare", [walk("Home", "Bike dock", at, (at[0] + 60, at[1])), leg("bikeshare", "Sample Bikes", "Bike dock", f"{label} dock", path, (t * .8, t, t * 1.5)),
                                          walk(f"{label} dock", label, (end[0] - 50, end[1]), end)], (1, 2, 6), "observed_range", "estimated", by))
    else:
        east = at[0] > RIVER
        a, z = ("Saltworks Pier", "City Pier") if east else ("City Pier", "Saltworks Pier")
        boat = ride("Ferry", a, z)
        near, far = (at, STOPS[a]), (STOPS[z], end)
        if length(bend(*near)) < 900:
            legs, id_ = [walk("Home", a, *near), boat], "ferry"
        else:
            t = length(bend(*near)) / RIDE + 1
            legs, id_ = [walk("Home", "Bike dock", at, (at[0] + 60, at[1])), leg("bikeshare", "Sample Bikes", "Bike dock", a, bend(*near), (t * .8, t, t * 1.5)), boat], "bikeshare-ferry"
        out.append(trip(id_, [*legs, walk(z, label, *far)], (3, 9, None), "unknown", "estimated", by, 0 if id_ == "ferry" else 1, [FERRY_WORKS]))
    ranked = sorted(out, key=lambda o: o["door_to_door"]["typical"])
    return [o for i, o in enumerate(ranked) if i < 4 or o["id"] in ("walk", "bikeshare")]


PROVIDER = {"id": "sample-trips", "name": "Invented sample timetable", "data_as_of": TODAY, "attribution": None}
commutes = [{"schema_version": "1.0", "city_id": CITY, "building_id": b, "destination_id": g, "computed_at": NOW, "service_date": TODAY, "arrive_by": GOALS[g][3], "provider": PROVIDER,
             "options": options(at, g), "note": "Sample times. A real search needs real street and timetable data."} for b, (_, _, _, at, *_) in BUILDINGS.items() if at for g in GOALS]

# ---- shapes for the 3D view ---------------------------------------------------------


def box(x, y, w, d):
    ring = [(x - w / 2, y - d / 2), (x + w / 2, y - d / 2), (x + w / 2, y + d / 2), (x - w / 2, y + d / 2), (x - w / 2, y - d / 2)]
    return {"type": "Polygon", "coordinates": [[coord(p) for p in ring]]}


footprints = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"building_id": b, "height_m": round(floors * 3.2, 1), "height_basis": "floors_estimate", "source": "Invented for the sample city"}, "geometry": box(*at, *size)}
    for b, (_, _, _, at, floors, size) in BUILDINGS.items() if at]}

def shore(y):
    """The west and east banks of the river at this height on the plan."""
    y /= GROW
    ease = min(1, max(0, (-350 - y) / 470))
    return (465 + 265 * ease + 15 * math.sin(y / 250)) * GROW, (1035 + 155 * ease + 18 * math.sin(y / 300 + 1)) * GROW


def shape(kind, points, **more):
    line = kind == "road"
    ring = [coord(p) for p in points]
    return {"type": "Feature", "properties": {"kind": kind, **more}, "geometry": {"type": "LineString" if line else "Polygon", "coordinates": ring if line else [[*ring, ring[0]]]}}


SOUTH, NORTH, WEST, EAST = (round(v * GROW) for v in (-1760, 1540, -2300, 2180))
BLOCK = 110
PARKS = [tuple(v * GROW for v in p) for p in [(-200, -450, 130, -190), (1300, -530, 1500, -270), (-1230, 500, -900, 760)]]     # west, south, east, north
steps = range(SOUTH, NORTH + 1, 100)
river = [(shore(y)[0], y) for y in steps] + [(shore(y)[1], y) for y in reversed(steps)]
roads = [[STOPS[s] for s in stops] for mode, _, _, _, stops in LINES.values() if mode != "ferry"]


def ground():
    out = [shape("water", river), *(shape("park", [(w, s), (e, s), (e, n), (w, n)]) for w, s, e, n in PARKS)]
    out += [shape("pier", [(x - 60, y - 9), (x + 60, y - 9), (x + 60, y + 9), (x - 60, y + 9)]) for x, y in (STOPS["City Pier"], STOPS["Saltworks Pier"])]
    out += [shape("road", path, width_m=16) for path in roads]
    for y in range(SOUTH, NORTH, BLOCK * 3):
        out += [shape("road", [(WEST, y), (shore(y)[0] - 20, y)], width_m=10), shape("road", [(shore(y)[1] + 20, y), (EAST, y)], width_m=10)]
    for x in range(WEST, EAST, BLOCK * 3):
        if not 400 * GROW < x < 1220 * GROW:
            out.append(shape("road", [(x, SOUTH), (x, NORTH)], width_m=10))
    return {"type": "FeatureCollection", "features": out}


def off_road(x, y, room=26):
    for path in roads:
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            t = max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
            if math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) < room:
                return False
    return True


def surroundings():
    """Invented blocks: denser and taller near each neighborhood's middle. The same every time."""
    pick, tall = random.Random(7), {"quill-point": 34, "lantern-hill": 17, "orchard-steps": 12, "low-meadow": 8, "saltworks": 20}
    centers = {k: grown(at) for k, (_, at) in HOODS.items()}
    homes_at = [at for _, _, _, at, *_ in BUILDINGS.values() if at]
    out = []
    for gx in range(WEST, EAST, BLOCK):
        for gy in range(SOUTH, NORTH, BLOCK):
            for dx, dy in ((30, 30), (80, 30), (30, 80), (80, 80)):
                x, y = gx + dx, gy + dy
                hood = min(centers, key=lambda k: math.dist(centers[k], (x, y)))
                away = math.dist(centers[hood], (x, y))
                west, east = shore(y)
                if pick.random() > max(.08, .8 * (1 - away / (950 * GROW))) or west - 30 < x < east + 30 or any(w - 15 < x < e + 15 and s - 15 < y < n + 15 for w, s, e, n in PARKS):
                    continue
                if not off_road(x, y) or any(abs(x - hx) < 48 and abs(y - hy) < 44 for hx, hy in homes_at):
                    continue
                height = max(5, tall[hood] * (1.25 - min(1, away / (950 * GROW))) * pick.uniform(.55, 1.35))
                out.append({"type": "Feature", "properties": {"height_m": round(height, 1)}, "geometry": box(x, y, pick.randint(26, 42), pick.randint(26, 42))})
    return {"type": "FeatureCollection", "features": out}


FILES = {"city": city, "sources": sources, "listings": listings, "preferences": preferences, "commutes": commutes, "changes": changes, "footprints": footprints, "ground": ground(), "surroundings": surroundings(),
         "sample": {"now": NOW, "note": "An invented city for trying the app. No home, person, price or timetable here is real."}}


def text(doc):
    if isinstance(doc, dict) and doc.get("type") == "FeatureCollection":       # shapes, one to a line
        return '{"type": "FeatureCollection", "features": [\n' + ",\n".join(json.dumps(f, separators=(",", ":")) for f in doc["features"]) + "\n]}\n"
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def main():
    if "--check" in sys.argv:
        stale = [k for k, d in FILES.items() if not (HERE / f"{k}.json").exists() or (HERE / f"{k}.json").read_text(encoding="utf-8") != text(d)]
        print("Out of date: " + ", ".join(stale) if stale else "Sample files match build.py.")
        return 1 if stale else 0
    for k, d in FILES.items():
        (HERE / f"{k}.json").write_text(text(d), encoding="utf-8")
    print(f"Wrote {len(FILES)} files: {len(listings)} homes, {len(commutes)} commute comparisons.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
