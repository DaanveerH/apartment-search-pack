"""Trips the person looked up or a provider measured, and what they mean for one destination.

Nothing here works out a route. Minutes come from a CommuteProvider or from the person; this module adds the legs up,
keeps the slowest case honest and says what is still unknown.
"""
from datetime import date

from aptsearch import contracts, rules

from . import text
from .listings import metres

MODES = tuple(contracts.schema("common")["$defs"]["mode"]["enum"])
TRANSIT = ("subway", "rail", "tram", "bus", "ferry")
EBIKE = "ebike"
EBIKE_LINE = "e-bike"       # how an e-bike leg is marked while the contract has no mode for it
NAMES = {"walk": "walking", "bike": "bike", EBIKE: "e-bike", "bikeshare": "bike share", "scooter": "scooter", "car": "car", "rideshare": "ride share",
         "transit": "public transit"}
# Door to door, nobody beats these in a straight line. They can only rule a way out, never suggest a time for one.
TOP_KMH = {"walk": 7, "bike": 30, EBIKE: 35, "bikeshare": 35, "scooter": 35}
EVIDENCE = ("estimated", "scheduled", "measured")       # weakest first


# ---- e-bikes ----------------------------------------------------------------------
# The mode list has no e-bike. Until it does, an accepted e-bike is stored as "bike" plus one assumption that says so.

def store_modes(modes, at):
    """(allowed_modes, assumptions) for modes that may include "ebike"."""
    modes = list(dict.fromkeys(modes))
    if EBIKE not in modes or EBIKE in MODES:
        return modes, []
    if "bike" in modes:
        kind, note = "ebike", "E-bike is accepted as well as a regular bike. Both are stored as 'bike'."
    else:
        kind, note = "ebike_only", "Only an e-bike is accepted, not a regular bike. It is stored as 'bike'."
    return list(dict.fromkeys("bike" if m == EBIKE else m for m in modes)), [{"field": f"{at}.allowed_modes.{kind}", "note": note}]


def accepted_modes(destination, preferences=None):
    """The modes the person accepts, with "ebike" told apart from "bike". None in place of False or True for e-bikes means not asked."""
    modes = set(destination["allowed_modes"])
    fields = {a["field"] for a in (preferences or {}).get("assumptions", [])}
    at = f"destinations.{destination['id']}.allowed_modes"
    if f"{at}.ebike_only" in fields:
        return modes - {"bike"} | {EBIKE}
    return modes | {EBIKE} if f"{at}.ebike" in fields else modes


def leg_mode(leg):
    return EBIKE if leg["mode"] == "bike" and text.plain(leg["line"] or "").replace(" ", "-") in (EBIKE_LINE, EBIKE) else leg["mode"]


# ---- building a commute document ----------------------------------------------------

def minutes(value, what="minutes"):
    """12, [10, 12, 18] or {"best", "typical", "worst"}. A single number is the typical time; the rest stay unknown."""
    if isinstance(value, dict):
        if set(value) - {"best", "typical", "worst"}:
            raise ValueError(f"{what}: only best, typical and worst are read")
        value = [value.get(k) for k in ("best", "typical", "worst")]
    best, typical, worst = value if isinstance(value, (list, tuple)) and len(value) == 3 else (None, value, None)
    for v in (best, typical, worst):
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < 1440):
            raise ValueError(f"{what}: {v!r} is not a number of minutes")
    if typical is None:
        raise ValueError(f"{what}: the usual time is needed")
    if best is not None and best > typical or worst is not None and worst < typical:
        raise ValueError(f"{what}: best, usual and slowest are out of order")
    return {"best": best, "typical": typical, "worst": worst}


def make_option(legs, evidence, waits=0, slow_day=None, depart_at=None, arrive_at=None, disruptions=(), id=None):
    """One way of making the trip, from its legs in order.

    legs      [{"mode", "minutes", "line"?, "from"?, "to"?, "color"?, "path"?}]; mode may be "ebike"
    waits     minutes spent waiting or changing that no leg includes, in any form minutes() reads
    slow_day  {"basis", "extra"}: how the slowest time is known. basis is a worst_basis from the contract and extra is
              added to the slowest legs, for example one missed ferry. Left out, the slowest time stays unknown unless
              every leg and wait gives its own, and then it counts as an assumed buffer.
    """
    if evidence not in EVIDENCE:
        raise ValueError(f"evidence is one of {', '.join(EVIDENCE)}")
    if not legs:
        raise ValueError("a trip needs at least one leg")
    built = []
    for i, leg in enumerate(legs):
        unknown = set(leg) - {"mode", "minutes", "line", "from", "to", "color", "path"}
        if unknown:
            raise ValueError(f"leg {i + 1}: unknown field {', '.join(sorted(unknown))}")
        mode, line = leg["mode"], leg.get("line")
        if mode == EBIKE and EBIKE not in MODES:
            mode, line = "bike", EBIKE_LINE
        if mode not in MODES:
            raise ValueError(f"leg {i + 1}: {mode!r} is not a way of travelling this knows")
        built.append({"mode": mode, "line": line, "from": leg.get("from") or ("Home" if i == 0 else "Change"),
                      "to": leg.get("to") or ("Destination" if i == len(legs) - 1 else "Change"), "minutes": minutes(leg["minutes"], f"leg {i + 1}"),
                      "color": leg.get("color"), "path": leg.get("path")})
    parts = [g["minutes"] for g in built] + [minutes(waits, "waits") if waits != 0 else {"best": 0, "typical": 0, "worst": 0}]

    def total(key):
        return None if any(p[key] is None for p in parts) else round(sum(p[key] for p in parts), 2)
    worst, basis = total("worst"), "assumed_buffer"
    if slow_day:
        if "basis" not in slow_day:
            raise ValueError("slow_day needs a basis")
        basis, extra = slow_day["basis"], minutes(slow_day.get("extra", 0), "slow_day")["typical"]
        if basis == "unknown":
            raise ValueError("leave slow_day out when the slowest time is not known")
        if worst is None and not extra:
            raise ValueError("slow_day needs extra minutes when a leg has no slowest time")
        worst = sum(p["worst"] if p["worst"] is not None else p["typical"] for p in parts) + extra
    ridden = [g for g in built if g["mode"] != "walk"]
    names = "-".join(dict.fromkeys(leg_mode(g) for g in (ridden or built)))
    return {"id": id or text.make_id(names, *(g["line"] for g in ridden if g["line"] and leg_mode(g) != EBIKE)),
            "door_to_door": {"best": total("best"), "typical": total("typical"), "worst": worst}, "worst_basis": "unknown" if worst is None else basis,
            "evidence": evidence, "depart_at": depart_at, "arrive_at": arrive_at, "transfers": max(0, len(ridden) - 1),
            "walk_minutes": sum(g["minutes"]["typical"] for g in built if g["mode"] == "walk"), "legs": built, "disruptions": list(disruptions)}


def make_commute(city, building_id, destination, options, provider, now, service_date=None, note=None):
    taken, out = set(), []
    for o in options:
        id_, n = o["id"], 2
        while id_ in taken:
            id_, n = f"{o['id']}-{n}", n + 1
        taken.add(id_)
        out.append({**o, "id": id_})
    return contracts.require("commute", {
        "schema_version": "1.0", "city_id": city["id"], "building_id": building_id, "destination_id": destination["id"], "computed_at": text.stamp(now, city),
        "service_date": service_date, "arrive_by": destination["arrive_by"], "provider": provider, "options": out, "note": note})


class LookedUpTrips:
    """CommuteProvider for trips the person looked up themselves, for example in the map app they already use.

    trips: [{"building_id", "destination_id", "looked_up_on", ...the arguments of make_option}]. Evidence is "estimated"
    unless the person says it came from a timetable or a trip they timed.
    """
    id = "looked-up"

    def __init__(self, trips, now):
        self.trips, self.now = list(trips), now

    def compare(self, city, building, destination):
        """A commute, or None when nobody has looked this trip up. None means not measured."""
        found, dates = [], []
        for trip in self.trips:
            if (trip["building_id"], trip["destination_id"]) != (building["id"], destination["id"]):
                continue
            args = {k: v for k, v in trip.items() if k not in ("building_id", "destination_id", "looked_up_on")}
            found.append(make_option(**{"evidence": "estimated", **args}))
            dates.append(trip.get("looked_up_on"))
        if not found:
            return None
        oldest = None if None in dates else min(date.fromisoformat(d) for d in dates).isoformat()
        return make_commute(city, building["id"], destination, found, {"id": self.id, "name": "Looked up by you", "data_as_of": oldest, "attribution": None}, self.now)


# ---- judging ---------------------------------------------------------------------------

def _families(modes):
    """What has to be measured before "nothing works" is a finding. A transit router compares every line at once."""
    return {"transit" if m in TRANSIT else m for m in modes}


def _too_far(family, building, destination, limit):
    """True when even the straight line at top speed takes longer than the limit."""
    if limit is None or family not in TOP_KMH or not building["location"]:
        return False
    return metres(building["location"], destination["location"]) / 1000 / TOP_KMH[family] * 60 > limit


def judge(commute, destination, preferences, building, day):
    """{"answer", "option", "note", "not_measured"} for one home and one destination on an ISO date.

    Uses aptsearch.rules for each option. A "no" also needs every accepted way to have been measured or to be too far
    even in a straight line: one slow walk says nothing about the subway.
    """
    accepted = accepted_modes(destination, preferences)
    usable, unsure = [], []
    for o in (commute or {}).get("options", []):
        ridden = {leg_mode(g) for g in o["legs"]}
        if not _usable(o, destination) or "bike" in ridden and "bike" not in accepted:
            continue
        (unsure if EBIKE in ridden and EBIKE not in accepted else usable).append(o)
    answer, option = rules.best_option({"options": usable}, destination, day)
    # A mixed trip that is too slow says nothing about either of its parts alone, and a closed ferry says nothing about
    # the subway, so only open single-way trips count.
    tried = [_families({leg_mode(g) for g in o["legs"]} - {"walk"} or {"walk"}) for o in usable
             if not any(x["effect"] == "closed" and rules.in_effect(x, day) for x in o["disruptions"])]
    measured = {f for families in tried if len(families) == 1 for f in families}
    limits = [m for m in (destination["max_typical_minutes"], destination["max_worst_case_minutes"]) if m is not None]
    missing = sorted(f for f in _families(accepted) - measured if not _too_far(f, building, destination, min(limits, default=None)))
    if answer is not True and unsure and rules.best_option({"options": unsure}, destination, day)[0] is not False:
        option = rules.best_option({"options": unsure}, destination, day)[1]
        return {"answer": None, "option": option, "note": f"{describe(option)}; say whether an e-bike is all right", "not_measured": missing}
    if option is None and not missing:
        return {"answer": False, "option": None, "note": "Too far for every way you accept, even in a straight line", "not_measured": []}
    if answer is False and missing:
        answer = None
    return {"answer": answer, "option": option, "note": _note(commute, option, answer, missing, destination, day), "not_measured": missing}


def _usable(option, destination):
    """Whether the person would travel this way at all, setting time aside."""
    ridden = {g["mode"] for g in option["legs"]} - {"walk"}
    return (ridden or {"walk"}) <= set(destination["allowed_modes"]) and (len(ridden) < 2 or destination["allow_mixed"])


def _note(commute, option, answer, missing, destination, day):
    ways = ", ".join(NAMES.get(m, m) for m in missing)
    if commute is None:
        return "Not measured"
    if option is None:
        return "No trip was found" if not commute["options"] else "No trip that was measured uses only the ways you accept" + (f". Not measured: {ways}" if ways else "")
    words = [describe(option)]
    d = option["door_to_door"]
    typical, worst, walk = destination["max_typical_minutes"], destination["max_worst_case_minutes"], destination["max_walk_minutes"]
    if typical is None and worst is None:
        words.append("you set no time limit")
    if typical is not None and d["typical"] > typical:
        words.append(f"over your {typical} min limit")
    if worst is not None and d["worst"] is not None and d["worst"] > worst:
        words.append(f"over your {worst} min limit on a slow day")
    if destination["max_transfers"] is not None and option["transfers"] > destination["max_transfers"]:
        words.append(f"{option['transfers']} change(s)")
    if walk is not None and len(option["legs"]) > 1 and option["walk_minutes"] > walk:
        words.append(f"{_round(option['walk_minutes'])} min of walking")
    words += [f"{x['effect']}: {x['text'].rstrip('.')}" for x in option["disruptions"] if rules.in_effect(x, day)]
    if commute["arrive_by"] and destination["arrive_by"] and commute["arrive_by"] != destination["arrive_by"]:
        words.append(f"worked out for {commute['arrive_by']}, not {destination['arrive_by']}")
    if answer is None and missing:
        words.append(f"not measured: {ways}")
    return "; ".join(words)


def _round(n):
    return int(n + 0.5)


def describe(option):
    """'bike share and ferry: usually 24 min, up to 41 (one missed connection)'"""
    ridden = [g for g in option["legs"] if g["mode"] != "walk"]
    ways = list(dict.fromkeys(f"{g['mode']} {g['line']}" if g["line"] and g["mode"] in TRANSIT else NAMES.get(leg_mode(g), g["mode"]) for g in ridden or option["legs"]))
    basis = {"observed_range": "slowest seen", "missed_connection": "one missed connection", "frequency": "just missing one", "assumed_buffer": "assumed"}
    d = option["door_to_door"]
    slow = "slowest not known" if d["worst"] is None else f"up to {_round(d['worst'])} ({basis[option['worst_basis']]})"
    rough = ", an estimate" if option["evidence"] == "estimated" else ""
    return f"{' and '.join(ways)}: usually {_round(d['typical'])} min{rough}, {slow}"
