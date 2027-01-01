"""Judges every home against the preferences. A gate answers yes, no or not known, and every point is explained."""
from datetime import datetime

from aptsearch import contracts, rules

from . import resolutions as settled
from . import text
from .commute import judge
from .listings import ENDED, STALE_AFTER_DAYS, freshness, lapsed_terms, stated

INTEREST = ("none", "interested", "favorite", "visiting", "passed")
NAMES = {"outdoor": "Outdoor space", "laundry": "Laundry", "view": "View", "elevator": "Elevator", "step_free": "Step-free access", "pets": "Pets",
         "furnished": "Furnished", "cooling": "Air conditioning", "dishwasher": "Dishwasher", "parking": "Parking"}
LABELS = {"cost": "Monthly cost", "commute": "Commute", "features": "Features", "space": "Space", "timing": "Move-in and lease", "area": "Neighborhood"}
UNKNOWN = 0.5       # an open question sits halfway: it neither helps nor hurts as much as an answer would
UNCONFIRMED = -10


class Shortlist:
    """The Ranker port. health: {source id: health from check_source}, used only to explain, never to rule out."""

    def __init__(self, stale_after_days=STALE_AFTER_DAYS, health=None, sources=()):
        self.stale_after_days, self.health, self.names = stale_after_days, health or {}, {s["id"]: s["name"] for s in sources}

    def shortlist(self, city, preferences, listings, commutes, decisions, now, changes=(), resolutions=()):
        """resolutions: the person's own answers. Each counts only for its home and field, and only while it still holds."""
        for name, docs in (("preferences", [preferences]), ("listing", listings), ("commute", commutes)):
            for doc in docs:
                if doc["city_id"] != city["id"]:
                    raise ValueError(f"A {name} document belongs to {doc['city_id']}, not {city['id']}")
        today, self.zone = text.local_day(now, city).isoformat(), city["timezone"]
        day = travel_day(preferences, today)
        trips = {(c["building_id"], c["destination_id"]): c for c in commutes}
        entries = []
        for l in listings:
            if l["status"] == "unconfirmed" and not preferences["show_unconfirmed"]:
                continue
            judged = {d["id"]: judge(trips.get((l["building"]["id"], d["id"])), d, preferences, l["building"], day) for d in preferences["destinations"]}
            mine = decisions.get(l["id"], {})
            interest = mine.get("interest") or "none"
            if interest not in INTEREST:
                raise ValueError(f"{interest!r} is not one of {', '.join(INTEREST)}")
            mine_too = settled.answers(l, resolutions, city, now)
            gates, over = self._gates(l, preferences, judged, today, now, mine_too), []
            if not rules.rules_out(preferences["budget"]):
                over = [{"key": g["key"], "note": g["note"]} for g in gates if g["key"] in ("budget", "qualify") and g["result"] is False]
                gates = [g for g in gates if g["key"] not in {x["key"] for x in over}]
            parts = _score(_as_answered(l, mine_too), preferences, judged, today)
            entries.append({"listing_id": l["id"], "rank": 1, "verdict": contracts.verdict(gates), "gates": gates, **({"over_limits": over} if over else {}),
                            "score": max(0, min(100, round(sum(p["points"] for p in parts)))), "score_parts": parts,
                            "monthly_cost": rules.monthly_cost(l, preferences["budget"]), "interest": interest, "note": text.clean(mine.get("note"))})
        entries.sort(key=contracts.rank_key)
        for rank, e in enumerate(entries, 1):
            e["rank"] = rank
        known = {l["id"] for l in listings}
        moved = sorted((c for c in changes if c["listing_id"] is None or c["listing_id"] in known), key=lambda c: datetime.fromisoformat(c["at"]), reverse=True)
        return contracts.require("shortlist", {"schema_version": "1.0", "city_id": city["id"], "preferences_id": preferences["id"],
                                               "generated_at": text.stamp(now, city), "entries": entries, "changes": moved})

    def _gates(self, l, prefs, judged, today, now, mine):
        out = []

        def gate(key, result, note, by=None):
            out.append({"key": key, "result": result, "note": note, **({"answered_by": by} if by else {})})
        gate("availability", *self._availability(l, now))
        gate("budget", *_budget(l, prefs["budget"]))
        if prefs["budget"]["qualify_max"] is not None:
            gate("qualify", *_qualify(l, prefs["budget"]))
        if any(prefs["move_in"].values()):
            gate("move_in", *_move_in(l, prefs["move_in"], today))
        firm = rules.firm(prefs)
        if "lease" in firm:
            gate("lease", *self._lease(l, prefs["lease_months"], now, mine.get("rent.lease_months")))
        beds = prefs["bedrooms"]
        if beds["min"] or beds["max"] is not None:
            n = l["size"]["bedrooms"]
            gate("bedrooms", None if n is None else beds["min"] <= n and rules.within(n, beds["max"]), _beds(n))
        if "size" in firm:
            gate("size", *self._size(l, prefs["min_area"], now, mine.get("size.area")))
        if prefs["areas"]["only"] or prefs["areas"]["exclude"]:
            gate("area", *_area(l, prefs["areas"]))
        if prefs["excluded_homes"]:
            gate("excluded", *_excluded(l, prefs["excluded_homes"]))
        for want in prefs["wants"]:
            if want["strength"] == "must":
                gate(f"feature:{want['feature']}", *_feature(l, want))
        for d in prefs["destinations"]:
            if d["strength"] == "must":
                gate(f"commute:{d['id']}", judged[d["id"]]["answer"], judged[d["id"]]["note"])
        return out

    def _lease(self, l, want, now, mine):
        lo, hi = want["min"], want["max"]
        limit = f"your {lo} to {hi} months" if None not in (lo, hi) else f"at least {lo} months" if hi is None else f"at most {hi} months"
        return self._firm(stated(l, "rent.lease_months", now, self.stale_after_days), lambda n: (lo is None or n >= lo) and (hi is None or n <= hi),
                          lambda n: f"{n} month lease", limit, "Lease length", mine, "")

    def _size(self, l, least, now, mine):
        unit = l["size"]["area_unit"].replace("sqft", "sq ft").replace("sqm", "sq m")
        return self._firm(stated(l, "size.area", now, self.stale_after_days), lambda n: n >= least, lambda n: f"{n:,g} {unit}", f"at least {least:,g} {unit}", "Size", mine, l["size"]["area_unit"])

    def _firm(self, known, fits, say, limit, name, mine, unit):
        """A yes or no only from one current number that a source stated. Everything short of that is a question that says why."""
        def who(x):
            return f"{self.names.get(x['source_id'], x['source_id'] or 'this system')} on {text.city_date(x['observed_at'], self.zone)}"
        if mine:
            words = settled.explain(mine, unit, lambda id_: self.names.get(id_, id_ or "this system"))
            return (fits(mine["resolution"]["value"]), f"{words}. You need {limit}", "you") if mine["active"] else (None, f"{words}. You need {limit}")
        problem, value = known["problem"], known["value"]
        if problem == "unknown":
            return None, f"{name} not stated; you need {limit}"
        if problem == "unclear":
            return None, f"Not one clear number: “{known['words']}”, from {who(known)}. Ask, since you need {limit}"
        if problem == "disputed":
            said = "; ".join(f"{say(x['value'])} from {who(x)}" for x in [{**known}, *known["others"]])
            return None, f"Sources disagree: {said}. You need {limit}"
        words = f"{say(value)}, from {who(known)}"
        if problem == "derived":
            return None, f"{say(value)} was worked out, not stated. Ask, since you need {limit}"
        if problem == "other_rent":
            return None, f"{words}, went with a different rent. Ask, since you need {limit}"
        if problem == "stale":
            return None, f"{words}, {known['days']} days ago. Ask whether it still holds, since you need {limit}"
        ok = fits(value)
        return ok, f"{words}. You need {limit}"

    def _availability(self, l, now):
        if l["status"] in ENDED:
            return False, {"in_contract": "In contract", "rented": "Rented", "gone": "No longer listed"}[l["status"]]
        fresh = freshness(l, now, self.stale_after_days)
        failing = [h for h in (self.health.get(o["source_id"]) for o in l["observations"]) if h and h["status"] != "ok"]
        # The check failed, so the last good answer stands and only its age can cast doubt on it.
        also = ". The latest check of its source failed, which says nothing about the home" if failing else ""
        if l["status"] == "unconfirmed":
            return None, f"Not confirmed. {fresh['text']}{also}"
        return (None, f"{fresh['text']}, so ask whether it is still available{also}") if fresh["stale"] else (True, f"Listed. {fresh['text']}{also}")


def _as_answered(l, mine):
    """The home with the person's own answers in place, for the score only. The listing itself is never changed."""
    for field, answer in mine.items():
        if answer["active"]:
            parent, leaf = field.split(".")
            l = {**l, parent: {**l[parent], leaf: answer["resolution"]["value"]}}
    return l


def travel_day(preferences, today):
    """The day trips are judged for: the end of the move-in window, when the person will be travelling from the new home."""
    window = preferences["move_in"]
    return max(today, window["latest"] or today)


# ---- gates -----------------------------------------------------------------------------

def _budget(l, budget):
    rent, limit, before = l["rent"], budget["hard_max"], lapsed_terms(l)

    def words(n):
        return text.money_text(n, budget["currency"])
    cost = rules.monthly_cost(l, budget)
    if cost is None:
        net = rent["net_effective"]
        if net is not None and net > limit:     # the listed rent is never below the net rent
            return False, f"{words(net)} net is already over your {words(limit)} limit"
        return None, "Listed rent not stated" + (f"; {words(net)} net" if net is not None else "")
    note = f"{words(cost)} a month against a {words(limit)} limit"
    if budget["basis"] == "net_effective" and rent["net_effective"] is None:
        note += "; listed rent, net not stated"
        if cost > limit:
            if "rent.concession" in before or "rent.net_effective" in before:
                return None, note + "; ask whether the earlier offer still applies"
            return None if rent["concession"] else False, note
    if budget["include_required_fees"] and rent["required_fees"] is None:
        note += "; required fees not stated"
        fee = before.get("rent.required_fees")
        if fee:
            note += f", {words(fee)} with an earlier rent"
            if cost <= limit < cost + fee:
                return None, note
    return cost <= limit, note


def _qualify(l, budget):
    gross, net, limit = l["rent"]["gross"], l["rent"]["net_effective"], budget["qualify_max"]
    if gross is not None:
        words = f"Listed at {text.money_text(gross, budget['currency'])}"
        return gross <= limit, words if gross <= limit else f"{words}, above the {text.money_text(limit, budget['currency'])} you expect to qualify for"
    if net is not None and net > limit:
        return False, "Even the net rent is above what you expect to qualify for"
    return None, "Listed rent not stated"


def _move_in(l, window, today):
    when, lo, hi = l["available_from"], window["earliest"], window["latest"]
    if when is None:
        return None, "Date not stated"
    start = today if when == "now" else max(when, today)
    words = "Available now" if start == today else f"Available {when}"
    if hi and start > hi:
        return False, f"{words}, after your window" if start != today else "Your move-in window has passed"
    if lo and start < lo:
        return None, f"{words}. Ask whether the lease can start on {lo}"
    return True, words


def _area(l, areas):
    hood = l["building"]["neighborhood_id"]
    if hood is None:
        return None, "Neighborhood not stated"
    if hood in areas["exclude"]:
        return False, "In a neighborhood you ruled out"
    if areas["only"] and hood not in areas["only"]:
        return False, "Outside the neighborhoods you chose"
    return True, "In a neighborhood you accept"


def _excluded(l, homes):
    for x in sorted((x for x in homes if x["building_id"] == l["building"]["id"]), key=lambda x: x["unit"] is not None):     # whole buildings first
        if x["unit"] is None or l["unit"] and text.unit_key(x["unit"]) == text.unit_key(l["unit"]):
            return False, "You ruled this out" + (f": {x['reason']}" if x["reason"] else "")
        if l["unit"] is None:
            return None, f"You ruled out {x['unit']} here, and this unit's number is not known"
    return True, "Not one you ruled out"


def _feature(l, want):
    value, name = l["features"][want["feature"]], NAMES[want["feature"]]
    return (None, f"{name}: not stated") if value is None else (value in want["accept"], f"{name}: {value.replace('_', ' ')}")


def _beds(n):
    return "Bedrooms not stated" if n is None else "Studio" if n == 0 else f"{n} bedroom{'s' * (n != 1)}"


# ---- score -------------------------------------------------------------------------------

def _ramp(value, good, bad, top=1.0, bottom=0.0):
    """`top` at or before good, `bottom` at or after bad, straight in between."""
    t = min(1, max(0, (value - good) / (bad - good))) if bad != good else float(value > good)
    return top + (bottom - top) * t


def _score(l, prefs, judged, today):
    weights = prefs["weights"]
    total = sum(weights.values())
    found = {"cost": _cost_part(l, prefs["budget"]), "commute": _commute_part(prefs, judged), "features": _feature_part(l, prefs["wants"]),
             "space": _space_part(l, prefs), "timing": _timing_part(l, prefs, today), "area": _area_part(l, prefs)}
    parts = []
    for key, (share, note) in found.items():
        most = round(100 * weights[key] / total, 1) if total else 0
        parts.append({"key": key, "label": LABELS[key], "points": min(most, round(most * share, 1)), "max": most, "note": note})
    if l["status"] == "unconfirmed":
        parts.append({"key": "unconfirmed", "label": "Not confirmed", "points": UNCONFIRMED, "max": 0, "note": "Check that it is available before spending time on it"})
    return parts


def _cost_part(l, budget):
    cost = rules.monthly_cost(l, budget)
    if cost is None:
        return UNKNOWN, "Not known, so counted halfway"
    limit = budget["hard_max"]
    comfort = budget["comfort_max"] if budget["comfort_max"] is not None else limit * 0.75
    share = _ramp(cost, comfort, limit, 1, 0.4) if cost <= limit else _ramp(cost, limit, limit * 1.1, 0.25, 0)
    return share, f"{text.money_text(cost, budget['currency'])} a month" + ("; fees not stated" if budget["include_required_fees"] and l["rent"]["required_fees"] is None else "")


def _commute_part(prefs, judged):
    if not prefs["destinations"]:
        return 1, "No places to travel to"
    shares, notes = [], []
    for d in prefs["destinations"]:
        found, limit = judged[d["id"]], d["max_typical_minutes"] or 45
        if found["answer"] is False:
            share = 0
        elif found["option"] is None:
            share = UNKNOWN
        else:
            time = found["option"]["door_to_door"]
            share = _ramp(time["typical"], limit / 3, limit, 1, 0.5)
            if time["typical"] > limit:
                share = 0.25        # too slow this way, but another accepted way has not been measured
            elif found["answer"] is None:
                share *= 0.8
        shares.append(share)
        notes.append(f"{d['label']}: {found['note']}")
    return sum(shares) / len(shares), ". ".join(notes)


def _feature_part(l, wants):
    if not wants:
        return 1, "Nothing asked for"
    share, notes = [], []
    for want in wants:
        result, note = _feature(l, want)
        share.append({True: 1, False: 0, None: UNKNOWN}[result])
        notes.append(note)
    return sum(share) / len(share), "; ".join(notes)


def _space_part(l, prefs):
    beds, area, least = l["size"]["bedrooms"], l["size"]["area"], prefs["min_area"]
    fits = rules.both([None if beds is None else beds >= prefs["bedrooms"]["min"] and rules.within(beds, prefs["bedrooms"]["max"]),
                       True if least is None else None if area is None else area >= least])
    size = "size not stated" if area is None else f"{area:,g} {l['size']['area_unit']}"
    return {True: 1, False: 0, None: UNKNOWN}[fits], f"{_beds(beds)}, {size}" + (f" against at least {least:,g}" if least is not None else "")


def _timing_part(l, prefs, today):
    when = _move_in(l, prefs["move_in"], today) if any(prefs["move_in"].values()) else (True, "Any date works")
    lease, lo, hi = l["rent"]["lease_months"], prefs["lease_months"]["min"], prefs["lease_months"]["max"]
    answers, note = [when[0]], when[1]
    if lo is not None or hi is not None:
        answers.append(None if lease is None else (lo is None or lease >= lo) and rules.within(lease, hi))
        note += "; lease length not stated" if lease is None else f"; {lease} month lease" + ("" if answers[1] else ", outside what you asked for")
    return sum({True: 1, False: 0, None: UNKNOWN}[a] for a in answers) / len(answers), note


def _area_part(l, prefs):
    hood, areas = l["building"]["neighborhood_id"], prefs["areas"]
    if l["building"]["id"] in prefs["preferred_buildings"]:
        return 1, "A building you like"
    if not any(areas.values()):
        return 1, "No neighborhoods chosen"
    if hood is None:
        return UNKNOWN, "Neighborhood not stated"
    if hood in areas["prefer"]:
        return 1, "A neighborhood you like"
    if hood in areas["avoid"] or _area(l, areas)[0] is False:
        return 0, "A neighborhood you would rather avoid"
    return 0.6, "Neither liked nor avoided"
