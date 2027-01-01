"""Trips the person looked up: typed into a form or read from a file, checked, and kept beside whatever a provider measured.

A saved trip is {"building_id", "destination_id", "option_id", "looked_up_on", "option"}. The option also goes into the commute
document for that building and destination, under an id that starts with "mine-", so it can be told apart, replaced and removed.
"""
import copy
import re
from datetime import date

from aptsearch import contracts

from . import text
from .commute import EBIKE, EVIDENCE, MODES, NAMES, make_commute, make_option
from .ingest import read_rows

MINE = "mine-"
STALE_AFTER_DAYS = 60       # timetables change with the seasons, so an older look deserves another
PROVIDER = {"id": "looked-up", "name": "Looked up by you", "data_as_of": None, "attribution": None}
ADDED = "Includes trips you looked up."
BASES = ("observed_range", "missed_connection", "frequency", "assumed_buffer")
KEYS = ("building_id", "destination_id", "looked_up_on", "evidence", "depart_at", "arrive_at", "legs", "waits", "slow_day", "worst_minutes", "worst_basis")
COLUMNS = {"building": "building building_id home address listing listing_id", "destination": "destination destination_id to place", "legs": "legs trip way route",
           "waits": "waits wait waiting wait_minutes", "worst_minutes": "slowest worst slowest_minutes worst_minutes bad_day", "worst_basis": "slowest_basis worst_basis basis",
           "evidence": "evidence", "looked_up_on": "looked_up_on looked_up date day", "depart_at": "depart_at depart leave", "arrive_at": "arrive_at arrive"}
HEADINGS = {alias: name for name, aliases in COLUMNS.items() for alias in aliases.split()}
WAYS = {**{m: m for m in (*MODES, EBIKE)}, **{text.plain(words).replace(" ", ""): mode for mode, words in NAMES.items() if mode != "transit"},
        "train": "rail", "metro": "subway", "underground": "subway", "bicycle": "bike", "cycle": "bike", "taxi": "rideshare", "drive": "car", "streetcar": "tram"}


def read_trip(trip, city, preferences, listings, now):
    """One saved trip from the arguments of make_option, plus worst_minutes and worst_basis for the whole trip. ValueError explains a bad value."""
    unknown = set(trip) - set(KEYS)
    if unknown:
        raise ValueError(f"Unknown field: {', '.join(sorted(map(str, unknown)))}")
    building = next((l["building"] for l in listings if l["building"]["id"] == trip.get("building_id")), None)
    destination = next((d for d in preferences["destinations"] if d["id"] == trip.get("destination_id")), None)
    if building is None:
        raise ValueError("No home in this search is in that building")
    if destination is None:
        raise ValueError("That is not one of the places you travel to")
    on = _day(trip.get("looked_up_on"), city, now)
    legs, worst, basis = trip.get("legs"), trip.get("worst_minutes"), trip.get("worst_basis")
    if not isinstance(legs, list) or not legs or not all(isinstance(g, dict) and "mode" in g and "minutes" in g for g in legs):
        raise ValueError("Give each part of the trip a way of travelling and its minutes")
    for g in legs:
        if ("bike" if g["mode"] == EBIKE else g["mode"]) not in city["travel_modes"]:
            raise ValueError(f"{g['mode']!r} is not a way to travel in {city['name']}")
        if any(g.get(k) is not None and not isinstance(g[k], str) for k in ("line", "from", "to")):
            raise ValueError("A line and a place are words")
    if (worst is None) != (basis is None):
        raise ValueError("Give the slowest time together with how you know it, or leave both out")
    if worst is not None and trip.get("slow_day"):
        raise ValueError("Give the slowest time once")
    if basis is not None and basis not in BASES:
        raise ValueError(f"How the slowest time is known is one of {', '.join(BASES)}")
    legs = [{k: (text.clean(v) if k in ("line", "from", "to") else v) for k, v in g.items()} for g in legs]
    option = make_option(legs, trip.get("evidence") or "estimated", trip.get("waits") or 0, trip.get("slow_day"), trip.get("depart_at"), trip.get("arrive_at"))
    if worst is not None:
        typical = option["door_to_door"]["typical"]
        if isinstance(worst, bool) or not isinstance(worst, (int, float)) or not 0 <= worst < 1440:
            raise ValueError("The slowest time is a number of minutes")
        if worst < typical:
            raise ValueError(f"The slowest time, {worst:g} min, is less than the usual {typical:g} min")
        option["door_to_door"]["worst"], option["worst_basis"] = worst, basis
    option["id"] = text.make_id(MINE.rstrip("-"), option["id"])
    make_commute(city, building["id"], destination, [option], PROVIDER, now)        # raises when any part breaks the contract
    return {"building_id": building["id"], "destination_id": destination["id"], "option_id": option["id"], "looked_up_on": on, "option": option}


def _day(value, city, now):
    """The day of the look, or None when not said. A future day is a mistake."""
    if text.blank(value):
        return None
    found, problem = text.day(value, city["locale"])
    if problem:
        raise ValueError(f"Day looked up: {problem}")
    if date.fromisoformat(found) > text.local_day(now, city):
        raise ValueError("The day you looked it up is in the future")
    return found


# ---- keeping them ---------------------------------------------------------------------------

def _key(t):
    return t["building_id"], t["destination_id"], t["option_id"]


def add_trips(saved, commutes, new, city, preferences, now):
    """(saved, commutes) with the new trips in place. The same way looked up again replaces the earlier look, unless that one is more recent."""
    kept = {_key(t): t for t in saved}
    for t in new:
        old = kept.get(_key(t))
        if old is None or (t["looked_up_on"] or "") >= (old["looked_up_on"] or ""):
            kept[_key(t)] = t
    out = list(kept.values())
    return out, _apply(out, commutes, {_key(t)[:2] for t in new}, city, preferences, now)


def remove_trip(saved, commutes, building_id, destination_id, option_id, city, preferences, now):
    """(saved, commutes) without one trip the person entered. Trips that came from a provider are not theirs to remove."""
    if not any(_key(t) == (building_id, destination_id, option_id) for t in saved):
        raise ValueError("That is not a trip you entered")
    out = [t for t in saved if _key(t) != (building_id, destination_id, option_id)]
    return out, _apply(out, commutes, {(building_id, destination_id)}, city, preferences, now)


def _apply(saved, commutes, pairs, city, preferences, now):
    """Rebuilds the commute documents of these pairs: the provider's own trips, then the person's."""
    goals, out, done = {d["id"]: d for d in preferences["destinations"]}, [], set()

    def built(pair, before):
        mine = [t for t in saved if (t["building_id"], t["destination_id"]) == pair]
        options = [copy.deepcopy(t["option"]) for t in mine]
        if before is None or before["provider"]["id"] == PROVIDER["id"]:
            days = [t["looked_up_on"] for t in mine]
            return make_commute(city, pair[0], goals[pair[1]], options, {**PROVIDER, "data_as_of": None if None in days else min(days)}, now) if mine else None
        doc = copy.deepcopy(before)
        doc["options"] = [o for o in doc["options"] if not o["id"].startswith(MINE)] + options
        note = (doc["note"] or "").removesuffix(ADDED).strip()
        doc["note"] = " ".join(x for x in (note, ADDED if mine else "") if x) or None
        return contracts.require("commute", doc)
    for c in commutes:
        pair = (c["building_id"], c["destination_id"])
        done.add(pair)
        doc = built(pair, c) if pair in pairs else c
        if doc:
            out.append(doc)
    return out + [doc for pair in sorted(pairs - done) if (doc := built(pair, None))]


def trip_freshness(looked_up_on, now, city, stale_after_days=STALE_AFTER_DAYS):
    if looked_up_on is None:
        return {"on": None, "days": None, "stale": True, "text": "Day looked up not recorded"}
    days = (text.local_day(now, city) - date.fromisoformat(looked_up_on)).days
    return {"on": looked_up_on, "days": days, "stale": days > stale_after_days,
            "text": "Looked up today" if days <= 0 else f"Looked up {days} day{'s' * (days != 1)} ago"}


# ---- reading a file -----------------------------------------------------------------------------

def read_trip_file(path, city, preferences, listings, now):
    """(trips, problems) from a CSV or JSON file, one way of making one trip to a row. A row that cannot be read is reported, not guessed."""
    out, problems = [], []
    for line, raw in read_rows(path, "trips"):
        where = f"Row {line}"
        try:
            if not isinstance(raw, dict) or None in raw:
                raise ValueError("does not match the column headings")
            if all(text.blank(v) for v in raw.values()):
                continue
            row = _row(raw)
            for name in ("building", "destination"):
                said = row.pop(name, None)
                if text.blank(row.get(f"{name}_id")):
                    row[f"{name}_id"] = (_building if name == "building" else _destination)(said, preferences, listings)
            out.append(read_trip({k: v for k, v in row.items() if not text.blank(v)}, city, preferences, listings, now))
        except (ValueError, TypeError, KeyError) as exc:
            problems.append(f"{where}: {exc if isinstance(exc, ValueError) else 'could not be read'}")
    return out, problems


def _row(raw):
    """Either the fields of read_trip as they are, or the plainer columns of a spreadsheet."""
    row, unknown = {}, []
    for heading, value in raw.items():
        if text.blank(heading) and text.blank(value):
            continue        # a stray separator at the end of the line
        name = heading if heading in KEYS else HEADINGS.get(re.sub(r"[^a-z0-9]+", "_", text.plain(heading)).strip("_"))
        if name is None:
            unknown.append(str(heading))
        else:
            row[name] = value
    if unknown:
        raise ValueError(f"column not known: {', '.join(unknown)}")
    if isinstance(row.get("legs"), str) and not text.blank(row["legs"]):
        row["legs"] = legs_from_text(row["legs"])
    for name in ("waits", "worst_minutes"):
        if isinstance(row.get(name), str) and not text.blank(row[name]):
            row[name] = _number(row[name])
    if isinstance(row.get("worst_basis"), str):
        row["worst_basis"] = text.plain(row["worst_basis"]).replace(" ", "_")
    if isinstance(row.get("evidence"), str):
        row["evidence"] = text.plain(row["evidence"])
    return row


def _number(said):
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:m|min|mins|minutes?)?\.?\s*", said)
    if not m:
        raise ValueError(f"{said.strip()!r} is not a number of minutes")
    n = float(m[1].replace(",", "."))
    return int(n) if n.is_integer() else n


def _way(words):
    return re.sub(r"[^a-z0-9]", "", text.plain("".join(words)))      # digits stay, so "subway 2" is a line and not a longer name for subway


def legs_from_text(said):
    """'walk 4 > subway 2 21 > walk 3': each part is a way to travel, its line if it has one, and the minutes last."""
    legs = []
    for part in said.split(">"):
        m = re.fullmatch(r"\s*(.*?\S)\s+(\d+(?:[.,]\d+)?)\s*(?:m|min|mins|minutes?)?\.?\s*", part)
        if not m:
            raise ValueError(f"{part.strip()!r} needs a way to travel and its minutes, such as 'walk 4'")
        words = m[1].split()
        # The longest start that names a way wins, so "bike share Pier 6" is bike share and not a bike.
        size = next((n for n in range(min(3, len(words)), 0, -1) if _way(words[:n]) in WAYS), None)
        if size is None:
            raise ValueError(f"{words[0]!r} is not a way of travelling this knows")
        legs.append({"mode": WAYS[_way(words[:size])], "line": " ".join(words[size:]) or None, "minutes": _number(m[2])})
    return legs


def _building(said, _preferences, listings):
    """By id, by a home's id, by name, or by address. More than one match is a question for the person."""
    said = text.clean(said)
    if not said:
        raise ValueError("no building given")
    homes = [l for l in listings if said in (l["building"]["id"], l["id"])] or [l for l in listings if l["building"]["name"] and text.plain(l["building"]["name"]) == text.plain(said)] \
        or [l for l in listings if l["building"]["address"] and text.same_address(l["building"]["address"], text.split_address(said)[0] or said)]
    found = {l["building"]["id"] for l in homes}
    if len(found) != 1:
        raise ValueError("no home in this search is in that building" if not found else "more than one building matches; use its building_id")
    return found.pop()


def _destination(said, preferences, _listings):
    said = text.clean(said)
    if not said:
        raise ValueError("no destination given")
    people = {p["id"]: p["label"] for p in preferences["people"]}
    names = {d["id"]: {d["id"], text.plain(d["label"]), text.plain(f"{people.get(d['person_id'], '')} to {d['label']}")} for d in preferences["destinations"]}
    found = [id_ for id_, known in names.items() if said in known or text.plain(said) in known]
    if len(found) != 1:
        raise ValueError("that destination is not in your preferences" if not found else "more than one person goes there; use the destination's id")
    return found[0]
