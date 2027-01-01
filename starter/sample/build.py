"""Writes the sample city. Everything here is invented: the homes, rents, timetables and people.

    python3 starter/sample/build.py           rewrite the files in starter/sample/
    python3 starter/sample/build.py --check   fail if they differ from what this script makes

The setting is a stylized Williamsburg, Brooklyn and the Domino Sugar Refinery on the East River,
with the Lower East Side across the water. The geography is public; every apartment building,
apartment, rent, person, price history and timetable is invented for trying the app.
Contact details use reserved example.com addresses and 555-01xx numbers.
"""
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

CITY, NOW, TODAY = "williamsburg-sample", "2027-01-05T09:30:00+00:00", "2027-01-05"
ORIGIN_LAT, ORIGIN_LNG = 40.7145, -73.9645
M_LAT = 111_320.0
M_LNG = 111_320.0 * math.cos(math.radians(ORIGIN_LAT))
WALK, BIKE, RIDE, SUBWAY, BUS, BOAT = 78, 190, 215, 420, 240, 230      # metres a minute


def point(x, y):
    return {"lat": round(ORIGIN_LAT + y / M_LAT, 6), "lng": round(ORIGIN_LNG + x / M_LNG, 6)}


def coord(xy):
    p = point(*xy)
    return [p["lng"], p["lat"]]


def from_latlng(lat, lng):
    return ((lng - ORIGIN_LNG) * M_LNG, (lat - ORIGIN_LAT) * M_LAT)


# ---- the river and the street grid ------------------------------------------------

def smooth(anchors, value):
    """Smooth interpolation through (x, y) anchors sorted by x."""
    if value <= anchors[0][0]:
        return anchors[0][1]
    if value >= anchors[-1][0]:
        return anchors[-1][1]
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        if x0 <= value <= x1:
            t = (value - x0) / (x1 - x0)
            s = t * t * (3 - 2 * t)
            return y0 + (y1 - y0) * s
    return anchors[-1][1]


# Shorelines as (lat, lng) anchors from south to north, converted to local metres.
BROOKLYN_SHORE_LL = [(40.6960, -73.9720), (40.7020, -73.9705), (40.7060, -73.9696), (40.7104, -73.9683),
                     (40.7147, -73.9687), (40.7180, -73.9663), (40.7193, -73.9646), (40.7210, -73.9620),
                     (40.7250, -73.9590), (40.7300, -73.9565)]
MANHATTAN_SHORE_LL = [(40.6960, -73.9735), (40.7020, -73.9745), (40.7060, -73.9756), (40.7104, -73.9770),
                      (40.7135, -73.9782), (40.7160, -73.9795), (40.7185, -73.9810), (40.7220, -73.9820),
                      (40.7250, -73.9823), (40.7300, -73.9825)]
BROOKLYN_SHORE = sorted((from_latlng(lat, lng)[1], from_latlng(lat, lng)[0]) for lat, lng in BROOKLYN_SHORE_LL)
MANHATTAN_SHORE = sorted((from_latlng(lat, lng)[1], from_latlng(lat, lng)[0]) for lat, lng in MANHATTAN_SHORE_LL)
KENT_OFFSET = [(-600, 65), (-250, 75), (20, 145), (250, 120), (534, 55), (720, 32), (1000, 30)]


def brooklyn_shore_x(y):
    return smooth(BROOKLYN_SHORE, y)


def manhattan_shore_x(y):
    return smooth(MANHATTAN_SHORE, y)


def kent_x(y):
    return brooklyn_shore_x(y) + smooth(KENT_OFFSET, y)


# Williamsburg's grid is rotated about 23 degrees east of north.
THETA = math.radians(23.0)
COS, SIN = math.cos(THETA), math.sin(THETA)
G0X, G0Y = -205.0, 18.0


def gpoint(u, v):
    return (G0X + u * COS + v * SIN, G0Y - u * SIN + v * COS)


def gxy(u, v):
    return point(*gpoint(u, v))


def gcoord(u, v):
    return coord(gpoint(u, v))


def to_grid(x, y):
    dx, dy = x - G0X, y - G0Y
    return (dx * COS - dy * SIN, dx * SIN + dy * COS)


def gv_world(v):
    """World y of a point on the Kent reference line at grid coordinate v."""
    return G0Y + v * COS


def kent_point(v):
    y = gv_world(v)
    return (kent_x(y), y)


def on_brooklyn_land(x, y, margin=0.0):
    return x > brooklyn_shore_x(y) + margin


def on_manhattan_land(x, y, margin=0.0):
    return x < manhattan_shore_x(y) - margin


# Williamsburg avenues run north-northeast (along grid v); streets run east-southeast (along grid u).
AVENUES = [("Wythe Avenue", 140), ("Berry Street", 290), ("Bedford Avenue", 420), ("Driggs Avenue", 570),
           ("Roebling Street", 720), ("Union Avenue", 900), ("Lorimer Street", 1030), ("Graham Avenue", 1170),
           ("Bushwick Avenue", 1330), ("Knickerbocker Avenue", 1500), ("Wilson Avenue", 1660)]
STREETS = [("S 11th Street", -640), ("S 10th Street", -570), ("S 9th Street", -500), ("S 8th Street", -430),
           ("Division Avenue", -360), ("S 6th Street", -270), ("S 5th Street", -200), ("S 4th Street", -130),
           ("S 3rd Street", -60), ("S 2nd Street", 10), ("S 1st Street", 80), ("Grand Street", 150),
           ("Metropolitan Avenue", 215), ("N 1st Street", 280), ("N 2nd Street", 350), ("N 3rd Street", 420),
           ("N 4th Street", 490), ("N 5th Street", 560), ("N 6th Street", 630), ("N 7th Street", 700),
           ("N 8th Street", 770), ("N 9th Street", 840), ("N 10th Street", 910), ("N 11th Street", 980),
           ("N 12th Street", 1050), ("Greenpoint Avenue", 1120), ("Calyer Street", 1190), ("Clay Street", 1260)]
WEST, EAST, SOUTH, NORTH = -1780.0, 2190.0, -1225.0, 1330.0


# Williamsburg Bridge: Brooklyn end near S 5th to the Lower East Side.
B_END = from_latlng(40.7104, -73.9660)
M_END = from_latlng(40.7135, -73.9780)
BDX, BDY = M_END[0] - B_END[0], M_END[1] - B_END[1]
BLEN = math.hypot(BDX, BDY)
BD, BN = (BDX / BLEN, BDY / BLEN), (-BDY / BLEN, BDX / BLEN)


def bridge_at(t, offset=0.0):
    return (B_END[0] + BDX * t + BN[0] * offset, B_END[1] + BDY * t + BN[1] * offset)


def bridge_path(t0=0.0, t1=1.0, steps=4):
    return [bridge_at(t0 + (t1 - t0) * i / steps) for i in range(steps + 1)]


def near_bridge(x, y, margin=22.0):
    dx, dy = x - B_END[0], y - B_END[1]
    t = (dx * BD[0] + dy * BD[1]) / BLEN
    off = dx * BN[0] + dy * BN[1]
    return -0.16 < t < 1.14 and abs(off) < margin


# ---- the city -------------------------------------------------------------------

HOODS = {"south-williamsburg": ("South Williamsburg", (900, -320)), "northside": ("Northside", (640, 660)),
         "east-williamsburg": ("East Williamsburg", (1500, 350)), "greenpoint-south": ("South Greenpoint", (560, 1120)),
         "lower-east-side": ("Lower East Side", None)}
LANE_STOPS = {}      # filled below, after the piers are placed


def pier_at(v, length, width):
    y = gv_world(v)
    xs = brooklyn_shore_x(y)
    return {"ring": [(xs - length, y - width / 2), (xs + 4, y - width / 2), (xs + 4, y + width / 2), (xs - length, y + width / 2)],
            "stop": (xs - length + 10, y)}


PIER_S2 = pier_at(10, 70, 16)
PIER_S3 = pier_at(-60, 56, 14)
PIER_N5 = pier_at(560, 86, 18)
FERRY_STOPS = {"South Williamsburg Pier": PIER_S2["stop"], "North Williamsburg Pier": PIER_N5["stop"],
               "Lower East Side Pier": (manhattan_shore_x(gv_world(10)) + 78, gv_world(10) - 20)}

landmark_bridge = point(*bridge_at(0.5))

city = {
    "schema_version": "1.0", "id": CITY, "name": "Williamsburg, Brooklyn (sample)", "synthetic": True, "country": "US",
    "timezone": "America/New_York", "locale": "en-US", "currency": "USD", "area_unit": "sqft", "center": point(0, 0),
    "bounds": {"south": point(0, SOUTH)["lat"], "west": point(WEST, 0)["lng"], "north": point(0, NORTH)["lat"], "east": point(EAST, 0)["lng"]},
    "neighborhoods": [{"id": k, "name": n, "location": point(*gpoint(*p)) if p else {"lat": 40.7155, "lng": -73.9810}} for k, (n, p) in HOODS.items()],
    "landmarks": [{"id": "domino-sugar-refinery", "name": "Domino Sugar Refinery", "kind": "historic landmark", "location": {"lat": 40.7147, "lng": -73.9675}},
                  {"id": "north-williamsburg-pier", "name": "North Williamsburg Pier", "kind": "ferry landing", "location": point(*PIER_N5["stop"])},
                  {"id": "williamsburg-bridge", "name": "Williamsburg Bridge", "kind": "bridge", "location": landmark_bridge}],
    "travel_modes": ["walk", "bike", "bikeshare", "subway", "bus", "ferry"],
    "disruptions": [{"id": "ferry-winter-works", "effect": "delays", "from": "2027-01-04", "until": "2027-04-01",
                     "text": "North Williamsburg ferry pier works: boats may run up to 15 minutes late.", "url": "https://example.com/williamsburg-sample/ferry"}],
    "datasets": [{"id": "sample-timetable", "kind": "timetable", "name": "Invented Williamsburg timetable for the sample city", "url": None,
                  "license": "Made for this project", "attribution": None, "as_of": TODAY, "valid_until": None, "path": None}],
    "rental_notes": ["This city is invented for trying the app. In a real New York City pack, these notes say how fees, deposits, broker fees and applications usually work and where to check it."]}

# ---- who is looking ---------------------------------------------------------------

GOALS = {"les-studio": ("Lower East Side Studio", "robin", {"lat": 40.7148, "lng": -73.9808}, "09:00"),
         "design-lab": ("Northside Design Lab", "sam", gxy(300, 760), "08:30")}


def goal(id_, days, typical, worst, modes, walk):
    label, person, at, by = GOALS[id_]
    return {"id": id_, "label": label, "person_id": person, "location": at, "arrive_by": by, "days": days, "strength": "must",
            "max_typical_minutes": typical, "max_worst_case_minutes": worst, "allowed_modes": modes, "allow_mixed": True,
            "max_transfers": 1, "max_walk_minutes": walk}


preferences = {
    "schema_version": "1.0", "id": "sample-search", "city_id": CITY, "updated_at": NOW,
    "people": [{"id": "robin", "label": "Robin"}, {"id": "sam", "label": "Sam"}],
    "budget": {"currency": "USD", "comfort_max": 3200, "hard_max": 3700, "over_limit": "rule_out", "qualify_max": 4000, "basis": "net_effective", "include_required_fees": True},
    "move_in": {"earliest": "2027-02-01", "latest": "2027-03-15"}, "lease_months": {"min": 12, "max": None}, "bedrooms": {"min": 1, "max": 2}, "min_area": 550,
    "areas": {"only": [], "prefer": ["south-williamsburg"], "avoid": ["east-williamsburg"], "exclude": []},
    "wants": [{"feature": "pets", "accept": ["allowed", "limited"], "strength": "must"}, {"feature": "laundry", "accept": ["in_unit"], "strength": "prefer"},
              {"feature": "outdoor", "accept": ["private"], "strength": "prefer"}, {"feature": "view", "accept": ["yes"], "strength": "prefer"}],
    "destinations": [goal("les-studio", ["mon", "tue", "wed", "thu", "fri"], 30, 45, ["walk", "bike", "bikeshare", "subway", "bus", "ferry"], 15),
                     goal("design-lab", ["mon", "tue", "wed", "thu"], 26, 38, ["walk", "subway", "bus"], 13)],
    "preferred_buildings": ["riverbend-tower"], "excluded_homes": [],
    "weights": {"cost": 8, "commute": 8, "features": 6, "space": 4, "timing": 3, "area": 4}, "show_unconfirmed": True,
    "contact": {"drafts_enabled": False, "signature": None, "follow_up_after_days": 3},
    "assumptions": [{"field": "min_area", "note": "Nobody gave a smallest size, so 550 sq ft was assumed."}]}

# ---- homes ------------------------------------------------------------------------


def source(id_, name, kind, method, permission, basis, complete=(), note=None):
    return {"schema_version": "1.0", "id": id_, "name": name, "city_ids": [CITY], "kind": kind, "homepage": "https://example.com/williamsburg-sample",
            "access": {"method": method, "permission": permission, "automated": False, "basis": basis, "docs_url": None, "terms_url": None, "reviewed_on": TODAY},
            "requires_env": [], "limits": {"min_interval_minutes": None, "max_requests_per_day": None, "retention": None},
            "coverage": {"complete": bool(complete), "building_ids": list(complete), "note": note}, "attribution": None}


sources = [
    source("sample-leasing", "Sample leasing list", "official_building", "user_export", "permitted", "Invented for the sample city.", ["riverbend-tower", "wythe-brickworks", "berry-court"]),
    source("sample-portal", "Sample portal alert", "portal", "email_alert", "permitted", "Invented for the sample city.", note="Lists some homes, never all of them."),
    source("by-hand", "Added by hand", "user", "manual_entry", "permitted", "Typed in by the person searching.")]
METHOD = {s["id"]: s["access"]["method"] for s in sources}

BUILDINGS = {  # id: (name, address, neighbourhood, grid position, floors, footprint in metres)
    "riverbend-tower": ("Riverbend Tower", "12 Riverbend Way", "south-williamsburg", (60, -165), 21, (34, 30)),
    "wythe-brickworks": ("Wythe Brickworks", "8 Wythe Brickworks Lane", "northside", (200, 250), 7, (40, 22)),
    "berry-court": ("Berry Court", "18 Berry Court", "south-williamsburg", (330, 45), 9, (44, 30)),
    "northside-house": ("Northside House", "40 Northside Row", "northside", (505, 520), 14, (30, 30)),
    "southside-mews": ("Southside Mews", "6 Southside Mews", "south-williamsburg", (1235, -620), 4, (52, 18)),
    "roebling-walk": ("Roebling Walk", "9 Roebling Walk", "south-williamsburg", (760, -95), 8, (36, 24)),
    "refinery-row": ("Refinery Row", "3 Refinery Row", "northside", (60, 183), 6, (60, 28)),
    "bushwick-edge": ("Bushwick Edge", "77 Bushwick Edge", "east-williamsburg", (1450, -465), 5, (56, 20)),
    "bedford-annex": ("Bedford Annex", "Bedford Walk, number not published", "northside", None, None, None)}
OFFICE = {"name": "Sample leasing office", "role": "Leasing office", "email": "leasing@example.com", "phone": "555-0100", "url": "https://example.com/williamsburg-sample/contact"}


def home(building, unit, claims, *more, status="active", missed=0, floor=None, prices=(), conflicts=(), flags=(), first="2026-12-20", office=True, src="sample-leasing"):
    """The first source to mention a field is the one shown. Later ones only fill gaps or disagree."""
    name, address, hood, uv, *_ = BUILDINGS[building]
    id_ = f"{building}:{unit.lower()}" if unit else building
    base = {"building.name": name, "building.address": address, "building.neighborhood_id": hood, **({"building.location": gxy(*uv)} if uv else {}),
            **({"unit": unit} if unit else {}), **({"floor": floor} if floor is not None else {}), **claims}
    seen_at = "2027-01-03T08:00:00+00:00" if missed else "2027-01-05T07:00:00+00:00"
    observations = [{"id": f"{id_}:o{i}", "source_id": s, "source_key": None, "method": METHOD[s], "observed_at": when, "url": f"https://example.com/williamsburg-sample/{building}",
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
        "links": [{"label": "Sample listing page", "url": f"https://example.com/williamsburg-sample/{building}"}], "flags": [{"level": a, "text": b} for a, b in flags],
        "conflicts": [{"field": f, "observation_ids": [observations[a]["id"], observations[b]["id"]], "note": note} for f, a, b, note in conflicts],
        "first_seen_at": f"{first}T07:00:00+00:00", "last_checked_at": "2027-01-05T07:00:00+00:00", "missed_checks": missed, "price_history": history,
        "observations": observations, "field_sources": origin}


def about(gross=None, net=None, fees=None, beds=1, baths=1, area=None, free=None, deal=None, months=12, **features):
    claims = {"rent.gross": gross, "rent.net_effective": net, "rent.required_fees": fees, "rent.concession": deal, "rent.lease_months": months, "size.bedrooms": beds,
              "size.bathrooms": baths, "size.area": area, "available_from": free, **{f"features.{k}": v for k, v in features.items()}}
    return {k: v for k, v in claims.items() if v is not None}


listings = [
    home("riverbend-tower", "12C", about(3450, 3163, 45, area=690, free="2027-02-10", deal="1 month free on 12", outdoor="private", laundry="in_unit", view="yes", elevator="yes",
                                         step_free="yes", pets="allowed", furnished="no", cooling="central", dishwasher="yes", parking="available"), floor=12, first="2026-12-28"),
    home("riverbend-tower", "5A", about(3180, None, 45, area=610, free="2027-02-01", outdoor="none", laundry="in_unit", view="no", elevator="yes", step_free="yes", pets="allowed",
                                        furnished="no", cooling="central", dishwasher="yes", parking="available"), floor=5, prices=[("2026-12-22", 3350, None)], first="2026-12-22"),
    home("wythe-brickworks", "2B", about(2890, None, 0, area=640, free="2027-02-15", outdoor="shared", laundry="building", elevator="yes", pets="limited", dishwasher="yes"), floor=2,
         status="unconfirmed", missed=1, first="2026-12-18", flags=[("warn", "Missing from the latest full list. One more miss and it counts as gone.")]),
    home("berry-court", "3F", about(2950, None, 60, area=655, free="2027-02-20", outdoor="private", laundry="building", elevator="yes", cooling="unit", dishwasher="yes"),
         ("sample-portal", {"rent.gross": 3050}, "2027-01-04T18:20:00+00:00", "From an alert message."), floor=3, first="2026-12-30",
         conflicts=[("rent.gross", 0, 1, "The building says $2,950. The portal alert says $3,050.")]),
    home("berry-court", "7A", about(3120, None, 60, area=700, free="2027-02-01", laundry="building", elevator="yes", pets="allowed", dishwasher="yes"), floor=7, status="in_contract", first="2026-12-15"),
    home("northside-house", "8D", about(4150, None, 80, beds=2, baths=2, area=980, free="2027-03-01", outdoor="private", laundry="in_unit", view="yes", elevator="yes", step_free="yes",
                                        pets="allowed", cooling="central", dishwasher="yes", parking="included"), floor=8, first="2026-12-29", src="sample-portal"),
    home("southside-mews", "2", about(3300, None, None, beds=2, area=870, free="2027-02-01", outdoor="private", laundry="in_unit", view="no", elevator="no", step_free="no", pets="allowed",
                                      dishwasher="yes"), floor=1, first="2026-12-27", src="sample-portal"),
    home("roebling-walk", "6E", about(None, None, None, area=600, months=None, outdoor="none", laundry="building", elevator="yes", pets="limited"), floor=6, first="2027-01-04", src="by-hand", office=False,
         flags=[("info", "Heard about from a neighbor. The rent has not been published.")]),
    home("refinery-row", "4B", about(3390, None, 35, area=820, free="now", outdoor="none", laundry="in_unit", view="yes", elevator="yes", step_free="yes", pets="allowed", cooling="central",
                                     dishwasher="yes", parking="available"), floor=4, first="2027-01-02", src="sample-portal"),
    home("bushwick-edge", "1R", about(2250, None, 0, area=720, free="2027-02-01", outdoor="private", laundry="none", view="no", elevator="no", step_free="yes", pets="allowed", parking="included"),
         floor=0, first="2026-12-19", src="sample-portal"),
    home("bedford-annex", "3C", about(2780, None, None, area=580, free="2027-02-15", laundry="building", elevator="no", pets="allowed"), floor=3, first="2027-01-05", src="sample-portal", office=False,
         flags=[("warn", "The exact address has not been published, so trips cannot be measured.")])]

changes = [{"id": f"change-{i}", "at": f"{at}+00:00", "type": t, "listing_id": l, "source_id": s, "text": x} for i, (at, t, l, s, x) in enumerate([
    ("2027-01-05T07:00:00", "status", "wythe-brickworks:2b", "sample-leasing", "Wythe Brickworks 2B was missing from the building's full list for the first time."),
    ("2027-01-05T07:00:00", "price", "riverbend-tower:5a", "sample-leasing", "Riverbend Tower 5A dropped from $3,350 to $3,180."),
    ("2027-01-05T07:00:00", "new", "bedford-annex:3c", "sample-portal", "Bedford Annex 3C is new."),
    ("2027-01-04T07:00:00", "new", "roebling-walk:6e", "by-hand", "Roebling Walk 6E was added by hand.")], 1)]

# ---- trips ------------------------------------------------------------------------


def minutes(best, typical, worst):
    return {"best": round(best), "typical": round(typical), "worst": None if worst is None else round(worst)}


def leg(mode, line, a, b, path, times, color=None):
    return {"mode": mode, "line": line, "from": a, "to": b, "minutes": minutes(*times), "color": color, "path": [coord(p) for p in path]}


def length(path):
    return sum(math.dist(p, q) for p, q in zip(path, path[1:]))


# Transit lines: (mode, colour, minutes between departures, metres a minute, stops in order)
STOPS = {
    "Bedford Avenue": gpoint(420, 700), "Metropolitan Avenue": gpoint(840, 215), "Graham Avenue": gpoint(1100, 215),
    "Greenpoint Avenue": gpoint(500, 1080), "Broadway": gpoint(700, -300),
    "Marcy Avenue": gpoint(300, -400), "Delancey Street": from_latlng(40.7140, -73.9790), "Essex Street": from_latlng(40.7175, -73.9805),
    "Bridge Plaza": gpoint(320, -380), "Grand Street": gpoint(420, 150), "Northside Waterfront": gpoint(80, 560),
    **FERRY_STOPS}
LINES = {
    "L": ("subway", "#7C8A99", 8, SUBWAY, ["Bedford Avenue", "Metropolitan Avenue", "Graham Avenue"]),
    "G": ("subway", "#6BA539", 12, SUBWAY, ["Greenpoint Avenue", "Metropolitan Avenue", "Broadway"]),
    "J": ("subway", "#996633", 10, SUBWAY, ["Marcy Avenue", "Delancey Street", "Essex Street"]),
    "B62": ("bus", "#1D5FBF", 15, BUS, ["Bridge Plaza", "Grand Street", "Bedford Avenue", "Northside Waterfront"]),
    "Ferry": ("ferry", "#0B7285", 20, BOAT, ["North Williamsburg Pier", "South Williamsburg Pier", "Lower East Side Pier"])}
FERRY_WORKS = city["disruptions"][0]


def in_bk(x, y):
    return x > brooklyn_shore_x(y)


def in_mh(x, y):
    return x < manhattan_shore_x(y)


def bend(a, b, which="bk"):
    """An L-shaped walk along the street grid."""
    if which == "mh":
        # Manhattan grid is a separate rotated frame anchored on the Lower East Side.
        ca, sa = math.cos(math.radians(28.0)), math.sin(math.radians(28.0))
        ox, oy = -1260.0, 0.0
        def to_uv(p):
            dx, dy = p[0] - ox, p[1] - oy
            return (dx * ca + dy * sa, -dx * sa + dy * ca)
        def to_xy(uv):
            return (ox + uv[0] * ca - uv[1] * sa, oy + uv[0] * sa + uv[1] * ca)
        au, av = to_uv(a)
        bu, bv = to_uv(b)
        return [a, to_xy((bu, av)), b]
    au, av = to_grid(*a)
    bu, bv = to_grid(*b)
    if abs(au - bu) < 1e-6 or abs(av - bv) < 1e-6:
        return [a, b]
    return [a, gpoint(bu, av), b]


def path_between(a, b, which=None):
    side_a = "bk" if in_bk(*a) else "mh" if in_mh(*a) else "water"
    side_b = "bk" if in_bk(*b) else "mh" if in_mh(*b) else "water"
    if side_a == "water" and side_b in ("bk", "mh"):
        side_a = side_b
    if side_b == "water" and side_a in ("bk", "mh"):
        side_b = side_a
    if side_a == side_b:
        return bend(a, b, side_a if side_a != "water" else "bk")
    if side_a == "mh":
        return [*bend(a, M_END, "mh"), *bridge_path(1.0, 0.0, 4), *bend(B_END, b, "bk")]
    return [*bend(a, B_END, "bk"), *bridge_path(0.0, 1.0, 4), *bend(M_END, b, "mh")]


def walk(a, b, start, end):
    path = path_between(start, end)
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
    names = stops[i:j + 1] if i < j else stops[j:i + 1][::-1]
    path = [STOPS[s] for s in names]
    if line == "J" and "Marcy Avenue" in names and "Delancey Street" in names:
        path = [*path[:names.index("Marcy Avenue") + 1], *bridge_path(0.0, 1.0, 4)[1:-1], *path[names.index("Delancey Street"):]]
    if line == "Ferry":
        path = [STOPS[s] for s in names]
    t = length(path) / speed + 1
    return leg(mode, line, a, b, path, (t * .95, t, t * 1.2), color)


def nearest(at, line):
    return min(LINES[line][4], key=lambda s: length(bend(at, STOPS[s])))


def options(at, goal_id):
    label, _, end_pt, by = GOALS[goal_id]
    end = (end_pt["lat"], end_pt["lng"])
    end_xy = from_latlng(*end)
    out = []
    foot = walk("Home", label, at, end_xy)
    if foot["minutes"]["typical"] <= 150:
        out.append(trip("walk", [foot], (0, 0, 0), "assumed_buffer", "estimated", by))
    land = [line for line in LINES if line != "Ferry"]
    plans = [[x] for x in land] + [[x, y] for x in land for y in land if x != y]
    for plan in plans:
        a, z = nearest(at, plan[0]), nearest(end_xy, plan[-1])
        if len(plan) == 1:
            rides = [ride(plan[0], a, z)] if a != z else None
        else:
            swap = next((s for s in ("Metropolitan Avenue", "Bedford Avenue", "Grand Street", "Bridge Plaza") if all(s in LINES[x][4] for x in plan)), None)
            rides = [ride(plan[0], a, swap), ride(plan[1], swap, z)] if swap and swap not in (a, z) else None
        if not rides:
            continue
        every = [LINES[x][2] for x in plan]
        wait = (1 * len(plan), sum(every) / 2 / len(plan), sum(every))
        out.append(trip("-".join([rides[0]["mode"], *plan]).lower(), [walk("Home", f"{a} stop", at, STOPS[a]), *rides, walk(f"{z} stop", label, STOPS[z], end_xy)],
                        [round(w) for w in wait], "missed_connection" if len(plan) > 1 else "frequency", "scheduled", by, len(plan) - 1))
    # Bike share, including over the Williamsburg Bridge.
    dock_a = (at[0] + 60, at[1])
    dock_b = (end_xy[0] - 50, end_xy[1])
    path = path_between(dock_a, dock_b)
    t = length(path) / RIDE + 1
    if t < 45:
        out.append(trip("bikeshare", [walk("Home", "Bike dock", at, dock_a), leg("bikeshare", "Sample Bikes", "Bike dock", f"{label} dock", path, (t * .8, t, t * 1.5)),
                                      walk(f"{label} dock", label, dock_b, end_xy)], (1, 2, 6), "observed_range", "estimated", by))
    # East River ferry across to the Lower East Side.
    if (in_bk(*at) != in_bk(*end_xy)) or (in_mh(*at) != in_mh(*end_xy)):
        stops = LINES["Ferry"][4]
        if in_bk(*at):
            a = min(stops[:-1], key=lambda s: length(bend(at, STOPS[s], "bk")))
            z = stops[-1]
        else:
            a = stops[-1]
            z = min(stops[:-1], key=lambda s: length(bend(STOPS[s], end_xy, "mh")))
        boat = ride("Ferry", a, z)
        near_a = length(bend(at, STOPS[a], "bk"))
        if near_a < 900:
            legs, id_ = [walk("Home", a, at, STOPS[a]), boat], "ferry"
        else:
            t = near_a / RIDE + 1
            legs, id_ = [walk("Home", "Bike dock", at, dock_a), leg("bikeshare", "Sample Bikes", "Bike dock", a, path_between(dock_a, STOPS[a]), (t * .8, t, t * 1.5)), boat], "bikeshare-ferry"
        out.append(trip(id_, [*legs, walk(z, label, STOPS[z], end_xy)], (3, 9, None), "unknown", "estimated", by, 0 if id_ == "ferry" else 1, [FERRY_WORKS]))
    ranked = sorted(out, key=lambda o: o["door_to_door"]["typical"])
    return [o for i, o in enumerate(ranked) if i < 5 or o["id"] in ("walk", "bikeshare")]


PROVIDER = {"id": "sample-trips", "name": "Invented sample timetable", "data_as_of": TODAY, "attribution": None}
BUILDING_XY = {b: gpoint(*uv) for b, (_, _, _, uv, *_) in BUILDINGS.items() if uv}
commutes = [{"schema_version": "1.0", "city_id": CITY, "building_id": b, "destination_id": g, "computed_at": NOW, "service_date": TODAY, "arrive_by": GOALS[g][3], "provider": PROVIDER,
             "options": options(at, g), "note": "Sample times. A real search needs real street and timetable data."} for b, at in BUILDING_XY.items() for g in GOALS]

# ---- shapes for the 3D view ---------------------------------------------------------


def rect_uv(u0, u1, v0, v1):
    ring = [gcoord(u0, v0), gcoord(u1, v0), gcoord(u1, v1), gcoord(u0, v1), gcoord(u0, v0)]
    return {"type": "Polygon", "coordinates": [ring]}


def box_xy(x, y, w, d):
    ring = [(x - w / 2, y - d / 2), (x + w / 2, y - d / 2), (x + w / 2, y + d / 2), (x - w / 2, y + d / 2), (x - w / 2, y - d / 2)]
    return {"type": "Polygon", "coordinates": [[coord(p) for p in ring]]}


def ring_poly(points):
    pts = [coord(p) for p in points]
    return {"type": "Polygon", "coordinates": [[*pts, pts[0]]]}


def ngon(cx, cy, r, n=16):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def obox(center, angle, along, across):
    """Oriented rectangle polygon in world xy."""
    ca, sa = math.cos(angle), math.sin(angle)
    def p(a, b):
        return (center[0] + a * ca - b * sa, center[1] + a * sa + b * ca)
    return [p(-along / 2, -across / 2), p(along / 2, -across / 2), p(along / 2, across / 2), p(-along / 2, across / 2)]


def _footprint_features():
    out = []
    for b, (_, _, _, uv, floors, size) in BUILDINGS.items():
        if not uv:
            continue
        u, v = uv
        w, d = size
        out.append({"type": "Feature", "properties": {"building_id": b, "height_m": round(floors * 3.2, 1), "height_basis": "floors_estimate", "source": "Invented for the sample city"},
                    "geometry": rect_uv(u - w / 2, u + w / 2, v - d / 2, v + d / 2)})
    return out


footprints = {"type": "FeatureCollection", "features": _footprint_features()}

SAMPLE_RECTS = [(uv[0] - size[0] / 2, uv[0] + size[0] / 2, uv[1] - size[1] / 2, uv[1] + size[1] / 2)
                for _, _, _, uv, _, size in BUILDINGS.values() if uv]
DOMINO_RECT = (-146, -10, -84, 32)
MCCARREN = (430, 650, 780, 1060)


def hits(rect, others, pad=0.0):
    u0, u1, v0, v1 = rect
    return any(not (u1 + pad < o0 or u0 - pad > o1 or v1 + pad < p0 or v0 - pad > p1) for o0, o1, p0, p1 in others)


# ---- ground: water, parks, piers, roads ---------------------------------------------


def shape(kind, points, **more):
    line = kind == "road"
    ring = [coord(p) for p in points]
    return {"type": "Feature", "properties": {"kind": kind, **more}, "geometry": {"type": "LineString" if line else "Polygon", "coordinates": ring if line else [[*ring, ring[0]]]}}


def water_polygon():
    ys = [SOUTH + i * (NORTH - SOUTH) / 48 for i in range(49)]
    left = [(manhattan_shore_x(y) - 2, y) for y in ys]
    right = [(brooklyn_shore_x(y) + 2, y) for y in reversed(ys)]
    return shape("water", left + right)


def shore_strip(v0, v1, inner, step=16):
    """A strip along the Brooklyn waterfront between shore+outer and shore+inner."""
    outer, points_r, points_l = 6.0, [], []
    for i in range(int((v1 - v0) / step) + 1):
        v = v0 + i * step
        y = gv_world(v)
        xs = brooklyn_shore_x(y)
        points_l.append((xs + outer, y))
        points_r.append((xs + inner, y))
    return points_l + points_r[::-1]


def clipped_runs(points, ok):
    runs, cur = [], []
    for p in points:
        if ok(*p):
            cur.append(p)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def brooklyn_roads():
    out = []
    # Kent Avenue follows the waterfront curve.
    kent_line = [kent_point(v) for v in range(-330, 910, 15)]
    for run in clipped_runs(kent_line, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_brooklyn_land(x, y, -2)):
        out.append(shape("road", run, width_m=14))
    for name, u in AVENUES:
        line = [gpoint(u, v) for v in range(-680, 1320, 20)]
        for run in clipped_runs(line, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_brooklyn_land(x, y, 0)):
            out.append(shape("road", run, width_m=16 if u in (420, 900, 1170, 1330) else 12))
    for name, v in STREETS:
        line = [gpoint(u, v) for u in range(-40, 1760, 20)]
        for run in clipped_runs(line, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_brooklyn_land(x, y, 0)):
            out.append(shape("road", run, width_m=14 if v in (150, 215) else 10))
    # Broadway runs diagonally through South Williamsburg.
    broadway = [gpoint(20 + i * 14, -280 - i * 7.6) for i in range(82)]
    for run in clipped_runs(broadway, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_brooklyn_land(x, y, 0)):
        out.append(shape("road", run, width_m=16))
    return out


# Lower East Side grid: its own rotated frame on the Manhattan side.
MT = math.radians(28.0)
MC, MS = math.cos(MT), math.sin(MT)
M0X, M0Y = -1260.0, 0.0
M_AVENUES = [("Clinton Street", 0), ("Attorney Street", 130), ("Norfolk Street", 260), ("Suffolk Street", 390),
             ("Ridge Street", 520), ("Pitt Street", 650), ("Willett Street", 780), ("Sherman Street", 910), ("Goerck Street", 1040)]
M_STREETS = [("Canal Street", -600), ("Water Street", -510), ("Cherry Street", -420), ("Madison Street", -330), ("Henry Street", -240),
             ("East Broadway", -150), ("Grand Street", -60), ("Broome Street", 30), ("Delancey Street", 120), ("Rivington Street", 210),
             ("Stanton Street", 300), ("Houston Street", 390), ("1st Street", 480), ("2nd Street", 570), ("3rd Street", 660), ("4th Street", 750)]


def mpoint(u, v):
    return (M0X + u * MC - v * MS, M0Y + u * MS + v * MC)


def manhattan_roads():
    out = []
    for name, u in M_AVENUES:
        line = [mpoint(u, v) for v in range(-680, 860, 20)]
        for run in clipped_runs(line, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_manhattan_land(x, y, 0)):
            out.append(shape("road", run, width_m=14))
    for name, v in M_STREETS:
        line = [mpoint(u, v) for u in range(-90, 1160, 20)]
        for run in clipped_runs(line, lambda x, y: WEST < x < EAST and SOUTH < y < NORTH and on_manhattan_land(x, y, 0)):
            out.append(shape("road", run, width_m=10))
    return out


def ground():
    out = [water_polygon()]
    out += [shape("park", shore_strip(-280, 400, 38)), shape("park", shore_strip(130, 190, 32)), shape("park", shore_strip(690, 840, 32))]
    out += [shape("park", [gpoint(*p) for p in [(MCCARREN[0], MCCARREN[2]), (MCCARREN[1], MCCARREN[2]), (MCCARREN[1], MCCARREN[3]), (MCCARREN[0], MCCARREN[3])]])]
    out += [shape("pier", p["ring"]) for p in (PIER_S2, PIER_S3, PIER_N5)]
    out += brooklyn_roads() + manhattan_roads()
    return {"type": "FeatureCollection", "features": out}


# ---- surroundings: landmarks and city fabric -----------------------------------------

def landmark_feature(points, height, material, base=0.0):
    props = {"height_m": round(height, 1), "material": material}
    if base > 0:
        props["base_m"] = round(base, 1)
    return {"type": "Feature", "properties": props, "geometry": ring_poly(points)}


def domino_features():
    out = []
    # 1882 brick masonry shell: stepped main block and lower wings.
    brick = [((-96, -50), (-28, 2), 42.0), ((-90, 2), (-36, 11), 34.0), ((-86, -60), (-38, -50), 30.0),
             ((-102, -42), (-96, -16), 28.0), ((-28, -44), (-21, -24), 25.0), ((-80, -68), (-58, -60), 22.0)]
    for (u0, v0), (u1, v1), h in brick:
        out.append(landmark_feature([gpoint(u0, v0), gpoint(u1, v0), gpoint(u1, v1), gpoint(u0, v1)], h, "brick"))
    # Iconic brick smokestack tower (~56 m).
    out.append(landmark_feature(ngon(*gpoint(-32, -58), 5.2), 56.0, "brick"))
    # Arched barrel-vaulted glass crown: nine stepped vault slices rising from 38 m to 68 m.
    for i in range(9):
        u0 = -92 + i * (60 / 9) + 0.2
        u1 = -92 + (i + 1) * (60 / 9) - 0.2
        top = 38 + 30 * math.sqrt(math.sin(math.pi * (i + 0.5) / 9))
        out.append(landmark_feature([gpoint(u0, -44), gpoint(u1, -44), gpoint(u1, -4), gpoint(u0, -4)], top, "glass", base=38.0))
    # Elevated steel raw-sugar gantry cranes along Domino Park.
    for vc in (120, 250):
        yc = gv_world(vc)
        xc = brooklyn_shore_x(yc) + 70
        out += gantry_features((xc, yc))
    return out


def gantry_features(center):
    out = []
    cx, cy = center
    # Four legs, a top girder and a boom reaching over the water.
    for du in (-8, 8):
        for dv in (-3, 3):
            p = gpoint(cx + du, cy + dv)
            out.append(landmark_feature([(p[0] - 0.9, p[1] - 0.9), (p[0] + 0.9, p[1] - 0.9), (p[0] + 0.9, p[1] + 0.9), (p[0] - 0.9, p[1] + 0.9)], 14.0, "steel"))
    out.append(landmark_feature([gpoint(cx - 11, cy - 2.2), gpoint(cx + 11, cy - 2.2), gpoint(cx + 11, cy + 2.2), gpoint(cx - 11, cy + 2.2)], 17.5, "steel", base=14.0))
    out.append(landmark_feature([gpoint(cx - 25, cy - 1.2), gpoint(cx - 10, cy - 1.2), gpoint(cx - 10, cy + 1.2), gpoint(cx - 25, cy + 1.2)], 17.2, "steel", base=15.2))
    return out


def bridge_features():
    out = []
    # Twin steel towers ~100 m tall.
    for t in (0.20, 0.80):
        c = bridge_at(t)
        ang = math.atan2(BDY, BDX)
        for off in (-9.0, 9.0):
            leg_c = bridge_at(t, off)
            out.append(landmark_feature(obox(leg_c, ang, 5.0, 5.0), 101.0, "steel"))
        for base, h, w in ((58.0, 63.0, 4.0), (94.0, 101.0, 5.0)):
            out.append(landmark_feature(obox(c, ang, w, 24.0), h, "steel", base=base))
    # Elevated deck: approaches and spans, base 38 m to 43 m.
    for t0, t1, width in ((-0.12, 0.0, 18.0), (0.0, 0.20, 22.0), (0.20, 0.80, 22.0), (0.80, 1.0, 22.0), (1.0, 1.10, 18.0)):
        a, b = bridge_at(t0), bridge_at(t1)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        out.append(landmark_feature(obox(mid, math.atan2(BDY, BDX), length([a, b]), width), 43.0, "steel", base=38.0))
    # Support piers under the approach spans.
    for t in (-0.06, -0.12, 1.05, 1.10):
        out.append(landmark_feature(obox(bridge_at(t), math.atan2(BDY, BDX), 4.0, 16.0), 38.0, "steel"))
    # Stepped suspension cables on both sides of the deck.
    spans = [(0.20, 0.80, 11, lambda t: 48 + 50 * ((t - 0.5) / 0.3) ** 2),
             (0.03, 0.20, 6, lambda t: 50 + 48 * ((t - 0.03) / 0.17) ** 2),
             (0.80, 0.97, 6, lambda t: 50 + 48 * ((0.97 - t) / 0.17) ** 2)]
    ang = math.atan2(BDY, BDX)
    for t0, t1, steps, zfun in spans:
        step = (t1 - t0) / steps
        for i in range(steps):
            tm = t0 + (i + 0.5) * step
            z = zfun(tm)
            for off in (-9.5, 9.5):
                out.append(landmark_feature(obox(bridge_at(tm, off), ang, BLEN * step * 1.05, 1.4), z + 0.8, "steel", base=z - 0.8))
    return out


BROADWAY_LINE = [gpoint(20 + i * 14, -280 - i * 7.6) for i in range(82)]


def near_broadway(x, y, margin=15.0):
    best = 1e9
    for (ax, ay), (bx, by) in zip(BROADWAY_LINE, BROADWAY_LINE[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best < margin


def corners_uv(u0, u1, v0, v1):
    return [gpoint(u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]


def can_place_bk(rect, placed):
    u0, u1, v0, v1 = rect
    if hits(rect, SAMPLE_RECTS, 7) or hits(rect, [DOMINO_RECT], 4) or hits(rect, [MCCARREN], 2) or hits(rect, placed, 1.0):
        return False
    for x, y in corners_uv(u0, u1, v0, v1):
        if not (WEST + 15 < x < EAST - 15 and SOUTH + 15 < y < NORTH - 15):
            return False
        if not on_brooklyn_land(x, y, 12):
            return False
        if near_bridge(x, y, 20) or near_broadway(x, y, 14):
            return False
    cx, cy = gpoint((u0 + u1) / 2, (v0 + v1) / 2)
    return not near_bridge(cx, cy, 22)


def can_place_mh(rect, placed_mh):
    # rect is in Manhattan grid coordinates (u0,u1,v0,v1)
    u0, u1, v0, v1 = rect
    if hits(rect, placed_mh, 1.0):
        return False
    for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)):
        x, y = mpoint(u, v)
        if not (WEST + 15 < x < EAST - 15 and SOUTH + 15 < y < NORTH - 15):
            return False
        if not on_manhattan_land(x, y, 12):
            return False
        if near_bridge(x, y, 20):
            return False
    cx, cy = mpoint((u0 + u1) / 2, (v0 + v1) / 2)
    return not near_bridge(cx, cy, 22)


def feature_uv(rect, height, material=None, base=0.0):
    props = {"height_m": round(height, 1)}
    if base > 0:
        props["base_m"] = round(base, 1)
    if material and material != "default":
        props["material"] = material
    u0, u1, v0, v1 = rect
    return {"type": "Feature", "properties": props, "geometry": rect_uv(u0, u1, v0, v1)}


def feature_mh(rect, height, material=None):
    props = {"height_m": round(height, 1)}
    if material and material != "default":
        props["material"] = material
    u0, u1, v0, v1 = rect
    ring = [coord(mpoint(u0, v0)), coord(mpoint(u1, v0)), coord(mpoint(u1, v1)), coord(mpoint(u0, v1)), coord(mpoint(u0, v0))]
    return {"type": "Feature", "properties": props, "geometry": {"type": "Polygon", "coordinates": [ring]}}


def rowhouse_row(rect_space, row_rect_fn, pick, placed, out, height_range, material_choices, width_range):
    u0, u1 = rect_space
    u = u0 + pick.uniform(0.2, 1.2)
    while u < u1 - 8:
        w = min(pick.uniform(*width_range), u1 - u)
        if w < 7.5:
            break
        rect = row_rect_fn(u, u + w)
        if can_place_bk(rect, placed):
            placed.append(rect)
            h = pick.uniform(*height_range)
            mat = pick.choice(material_choices)
            out.append(feature_uv(rect, h, mat))
        u += w + pick.uniform(0.4, 1.2)


def brooklyn_blocks():
    pick = random.Random(20270105)
    placed, out = [], []
    # Waterfront strip between the curved Kent Avenue and Wythe Avenue: modern towers.
    for _, v0s in STREETS[:-1]:
        pass
    for (_, v0), (_, v1) in zip(STREETS, STREETS[1:]):
        b0, b1 = v0 + 9, v1 - 9
        if b1 - b0 < 18:
            continue
        for i in range(2):
            w = pick.uniform(28, 38)
            d = pick.uniform(28, min(40, b1 - b0 - 2))
            cu = pick.uniform(48, 96)
            cv = (b0 + b1) / 2 + (i - 0.5) * min(24, max(0, b1 - b0 - d - 2))
            rect = (cu - w / 2, cu + w / 2, cv - d / 2, cv + d / 2)
            if rect[2] < b0 or rect[3] > b1:
                continue
            if hits(rect, SAMPLE_RECTS, 7) or hits(rect, [DOMINO_RECT], 4):
                continue
            ok = True
            for x, y in corners_uv(*rect):
                if not (WEST + 15 < x < EAST - 15 and SOUTH + 15 < y < NORTH - 15) or not on_brooklyn_land(x, y, 14):
                    ok = False
                    break
                # East of the curved Kent Avenue, with a little clearance.
                if x < kent_x(y) + 14:
                    ok = False
                    break
                if near_bridge(x, y, 20) or near_broadway(x, y, 14):
                    ok = False
                    break
            if not ok or hits(rect, placed, 1.5):
                continue
            placed.append(rect)
            h = pick.uniform(34, 92) if -300 < cv < 700 else pick.uniform(16, 36)
            mat = "glass" if pick.random() < 0.6 else "default"
            out.append(feature_uv(rect, h, mat))
    # Grid blocks east of Wythe Avenue.
    for (_, u0a), (_, u1a) in zip(AVENUES, AVENUES[1:]):
        u0, u1 = u0a + 12, u1a - 12
        if u1 - u0 < 22:
            continue
        for (_, v0a), (_, v1a) in zip(STREETS, STREETS[1:]):
            v0, v1 = v0a + 9, v1a - 9
            if v1 - v0 < 18:
                continue
            uc, vc = (u0 + u1) / 2, (v0 + v1) / 2
            # Choose the character of this block.
            if u1 < 900 and vc >= 130 and vc < 1050:
                kind = "rowhouse" if pick.random() < 0.75 else "loft"
            elif vc >= 1050 and u1 < 1200:
                kind = "rowhouse"
            else:
                kind = "loft" if pick.random() < 0.72 else "rowhouse"
            if kind == "rowhouse":
                depth = min(17.0, (v1 - v0) / 2 - 4)
                if depth < 9:
                    continue
                for row in (0, 1):
                    def make_row(u0_, u1_, v0_=v0, v1_=v1, row_=row, depth_=depth):
                        return (u0_, u1_, v0_ if row_ == 0 else v1_ - depth_, v0_ + depth_ if row_ == 0 else v1_)
                    # Slight setback for a backyard in the middle.
                    rowhouse_row((u0, u1), lambda a, b, r=make_row: r(a, b), pick, placed, out, (9.5, 16.5), ["default", "default", "brick"], (12, 18))
            else:
                # Brick industrial lofts and warehouses: two or three larger footprints.
                cols = 2 if (u1 - u0) < 190 else 3
                cw = (u1 - u0) / cols
                rows = 1 if pick.random() < 0.45 else 2
                rh = (v1 - v0) / rows
                for ci in range(cols):
                    for ri in range(rows):
                        w = pick.uniform(min(24, cw - 4), max(min(26, cw - 2), cw - 3))
                        d = pick.uniform(min(18, rh - 4), max(min(20, rh - 2), rh - 3))
                        if w < 14 or d < 12:
                            continue
                        cu = u0 + cw * (ci + 0.5) + pick.uniform(-2, 2)
                        cv = v0 + rh * (ri + 0.5) + pick.uniform(-1, 1)
                        rect = (cu - w / 2, cu + w / 2, cv - d / 2, cv + d / 2)
                        if rect[0] < u0 or rect[1] > u1 or rect[2] < v0 or rect[3] > v1:
                            continue
                        if not can_place_bk(rect, placed):
                            continue
                        placed.append(rect)
                        h = pick.uniform(14, 29) if uc < 900 else pick.uniform(12, 26)
                        mat = "brick" if pick.random() < 0.86 else "default"
                        out.append(feature_uv(rect, h, mat))
    return out, placed


def manhattan_blocks():
    pick = random.Random(77)
    placed, out = [], []
    for (_, u0a), (_, u1a) in zip(M_AVENUES, M_AVENUES[1:]):
        u0, u1 = u0a + 11, u1a - 11
        if u1 - u0 < 20:
            continue
        for (_, v0a), (_, v1a) in zip(M_STREETS, M_STREETS[1:]):
            v0, v1 = v0a + 8, v1a - 8
            if v1 - v0 < 16:
                continue
            depth = min(18.0, (v1 - v0) / 2 - 3)
            if depth < 9:
                continue
            for row in (0, 1):
                u = u0 + pick.uniform(0.3, 1.5)
                while u < u1 - 8:
                    w = min(pick.uniform(13, 26), u1 - u)
                    if w < 8:
                        break
                    rect = (u, u + w, v0 if row == 0 else v1 - depth, v0 + depth if row == 0 else v1)
                    if can_place_mh(rect, placed):
                        placed.append(rect)
                        uc, vc = (rect[0] + rect[1]) / 2, (rect[2] + rect[3]) / 2
                        cx, cy = mpoint(uc, vc)
                        near_delancey = abs(cy) < 260 and abs(cx - (-1180)) < 500
                        if near_delancey and pick.random() < 0.18:
                            h, mat = pick.uniform(34, 58), "glass"
                        elif pick.random() < 0.34:
                            h, mat = pick.uniform(12, 26), "brick"
                        else:
                            h, mat = pick.uniform(14, 34), "default"
                        out.append(feature_mh(rect, h, mat))
                    u += w + pick.uniform(0.5, 1.5)
    return out, placed


def surroundings():
    fabric, _ = brooklyn_blocks()
    les, _ = manhattan_blocks()
    return {"type": "FeatureCollection", "features": [*domino_features(), *bridge_features(), *fabric, *les]}


FILES = {"city": city, "sources": sources, "listings": listings, "preferences": preferences, "commutes": commutes, "changes": changes, "footprints": footprints,
         "ground": ground(), "surroundings": surroundings(),
         "sample": {"now": NOW, "note": "An invented Williamsburg, Brooklyn sample for trying the app. No home, person, price or timetable here is real."}}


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
