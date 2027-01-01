"""The preference interview: a question script, the answers so far, and the preferences they add up to.

Answers are {section id: {question id: answer}}, or a list of those for a section that repeats:

    {"budget": {"hard-max": "3,300"}, "commute": [{"label": "Clinic", "place": "clocktower", "typical": 35, ...}]}

A question left out or answered None was skipped. Skipping never invents a limit: it leaves the field open, and any
value that had to be filled in is listed in preferences["assumptions"] for the person to confirm.
"""
import copy
import re
from datetime import datetime, timezone
from pathlib import Path

from aptsearch import contracts

from . import text
from .commute import EBIKE, NAMES, TRANSIT, store_modes

SCRIPT = Path(__file__).resolve().parent / "data" / "interview.json"
ANY_TRANSIT = "transit"
CLAIMS = contracts.schema("common")["$defs"]["claims"]["properties"]
# What a wish means when the person names a feature and no more.
USUAL = {"outdoor": ["private"], "laundry": ["in_unit"], "pets": ["allowed", "limited"], "furnished": ["yes"], "cooling": ["central", "unit"],
         "parking": ["included", "available"], "view": ["yes"], "elevator": ["yes"], "step_free": ["yes"], "dishwasher": ["yes"]}
WEIGHTS = {"cost": 8, "commute": 8, "features": 6, "space": 3, "timing": 4, "area": 3}


class Incomplete(ValueError):
    """Answers are missing or could not be read. problems: [{"section", "item", "question", "prompt", "problem"}]."""

    def __init__(self, problems):
        super().__init__("; ".join(f"{p['prompt']} {p['problem']}" for p in problems))
        self.problems = problems


def script_for(city):
    """The default script with this city's neighborhoods and ways of travelling as its choices. A valid interview document."""
    script = contracts.read(SCRIPT)
    hoods = [{"value": n["id"], "label": n["name"]} for n in city["neighborhoods"]]
    has = city["travel_modes"]
    modes = [{"value": m, "label": {"bike": "My own bike"}.get(m, NAMES.get(m, m).capitalize())} for m in has if m not in TRANSIT]
    if "bike" in has and EBIKE not in has:
        modes.append({"value": EBIKE, "label": "My own e-bike"})
    if any(m in TRANSIT for m in has):
        modes += [{"value": ANY_TRANSIT, "label": "Any public transit"}, *({"value": m, "label": m.capitalize()} for m in has if m in TRANSIT)]
    fill = {"{neighborhoods}": hoods, "{modes}": modes}
    for section in script["sections"]:
        for q in section["questions"]:
            if q["choices"] and q["choices"][0]["value"] in fill:
                q["choices"] = fill[q["choices"][0]["value"]]
        section["questions"] = [q for q in section["questions"] if q["choices"] or q["answer"] not in ("choice", "multi_choice")]
    script["sections"] = [s for s in script["sections"] if s["questions"]]
    return contracts.require("interview", script)


def remaining(script, answers, city):
    """What still stands in the way, in script order: open required questions, unreadable answers, then limits that
    contradict each other (those have no single question). Empty means to_preferences will accept the answers."""
    return _build(script, answers, city, datetime(2000, 1, 1, tzinfo=timezone.utc), "check")[1]


def _collect(script, answers, city):
    values, problems = [], []
    if not isinstance(answers, dict):
        raise ValueError("Answers are a set of sections")
    unknown = set(answers) - {s["id"] for s in script["sections"]}
    if unknown:
        raise ValueError(f"Unknown section: {', '.join(sorted(unknown))}")
    for section in script["sections"]:
        given = answers.get(section["id"])
        items = (given if given is not None else [{}] if section["repeat_for"] == "people" else []) if section["repeat_for"] else [given or {}]
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise ValueError(f"{section['id']}: answers have the wrong shape")
        for n, item in enumerate(items):
            asked = {q["id"] for q in section["questions"]}
            if set(item) - asked:
                raise ValueError(f"{section['id']}: unknown question {', '.join(sorted(set(item) - asked))}")
            for q in section["questions"]:
                raw, value, problem = item.get(q["id"]), None, None
                if raw is None or isinstance(raw, str) and not raw.strip():
                    problem = "needs an answer." if q["required"] else None
                else:
                    value, problem = read_answer(q, raw, city)
                    if value == [] and q["required"]:
                        value, problem = None, "needs an answer"
                    problem = problem and f"{problem}."
                if problem:
                    problems.append({"section": section["id"], "item": n if section["repeat_for"] else None, "question": q["id"], "prompt": q["prompt"], "problem": problem})
                values.append((section, n, q, value))
    return values, problems


def read_answer(question, raw, city):
    """(value, problem) for one answer. Accepts typed text as well as finished values."""
    kind, choices = question["answer"], [c["value"] for c in question["choices"]]
    if kind == "text":
        return text.clean(raw), None
    if kind == "money":
        value, problem = text.money(raw, city["currency"], city["locale"])
        return value, problem or (None if value else "needs an amount above zero")
    if kind == "integer":
        # Only the unit the question asks in: "2 months" is no answer to a question about minutes.
        field = question["writes"]
        unit = r"min(ute)?s?" if "minutes" in field else r"months?" if "lease" in field else r"days?" if "days" in field else r"bed(room)?s?" if "bed" in field else "$"
        if field == "min_area":
            value, problem = text.area(raw, city["area_unit"], city["locale"])
            return (int(value), None) if value and float(value).is_integer() else (None, problem or f"{raw!r} is not a whole number above zero")
        value = text.number(re.sub(rf"\s*{unit}\.?$", "", raw.strip(), flags=re.I) if isinstance(raw, str) else raw, city["locale"])
        return (int(value), None) if value is not None and value >= 0 and float(value).is_integer() else (None, f"{raw!r} is not a whole number")
    if kind == "date":
        return text.day(raw, city["locale"])
    if kind == "clock":
        found = re.fullmatch(r"(\d{1,2})(?:[:.](\d\d))?\s*(am|pm|a\.m\.|p\.m\.)?", str(raw).strip().lower())
        if found:
            hour, minute, half = int(found[1]), int(found[2] or 0), (found[3] or "")[:1]
            if half:
                hour = hour % 12 + 12 * (half == "p") if 1 <= hour <= 12 else 99
            if (found[2] or half) and hour < 24 and minute < 60:
                return f"{hour:02d}:{minute:02d}", None
        return None, f"{raw!r} is not a time such as 08:30"
    if kind == "boolean":
        said = raw if isinstance(raw, bool) else {**dict.fromkeys(text.YES, True), **dict.fromkeys(text.NO, False)}.get(str(raw).strip().lower())
        return said, None if said is not None else f"{raw!r} is not yes or no"
    if kind == "choice":
        return (raw, None) if isinstance(raw, str) and raw in choices else (None, f"{raw!r} is not one of the choices")
    if kind == "multi_choice":
        if not isinstance(raw, (str, list, tuple)):
            return None, f"{raw!r} is not a list of choices"
        picked = [p.strip() for p in raw.split(",") if p.strip()] if isinstance(raw, str) else list(raw)
        wrong = [str(p) for p in picked if p not in choices]
        return (list(dict.fromkeys(picked)), None) if not wrong else (None, f"{', '.join(wrong)} is not one of the choices")
    return place(raw, city)


def place(raw, city):
    """A point from coordinates, or from a landmark or neighborhood in the city pack. Addresses are not looked up offline."""
    if isinstance(raw, dict):
        lat, lng = raw.get("lat"), raw.get("lng")
    else:
        for p in (*city["landmarks"], *city["neighborhoods"]):
            if text.plain(raw) in (p["id"], text.plain(p["name"])):
                return dict(p["location"]), None
        pair = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*", str(raw))
        if not pair:
            return None, "could not be placed offline. Give its latitude and longitude, or a landmark from the city pack"
        lat, lng = float(pair[1]), float(pair[2])
    b = city["bounds"]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lat, lng)):
        return None, "needs a latitude and a longitude"
    if not (b["south"] <= lat <= b["north"] and b["west"] <= lng <= b["east"]):
        return None, f"{lat}, {lng} is outside {city['name']}"
    return {"lat": lat, "lng": lng}, None


def to_preferences(script, answers, city, now, id="my-search"):
    """A preferences document. Raises Incomplete when a required answer is missing or any answer cannot be read."""
    prefs, problems = _build(script, answers, city, now, id)
    if problems:
        raise Incomplete(problems)
    return prefs


def _build(script, answers, city, now, id):
    """(preferences or None, problems)"""
    contracts.require("interview", script)
    values, problems = _collect(script, answers, city)
    if problems:
        return None, problems
    prefs = _empty(city, now, id)
    items, skipped, written = {"people": {}, "destinations": {}, "wants": {}}, [], set()
    for section, n, q, value in values:
        target = items[section["repeat_for"]].setdefault(n, {}) if section["repeat_for"] else prefs
        if value is None:
            if q["if_skipped"]:
                skipped.append((section["repeat_for"], n, q["writes"], q["if_skipped"]))
            continue
        written.add(q["writes"] if not section["repeat_for"] else (section["repeat_for"], n, q["writes"]))
        *parents, leaf = q["writes"].split(".")
        for step in parents:
            target = target.setdefault(step, {})
        target[leaf] = value

    def assume(field, note):
        prefs["assumptions"].append({"field": field, "note": note})
    prefs["people"] = [_person(n, p) for n, p in sorted(items["people"].items())] or [_person(0, {})]
    _unique_ids(prefs["people"])
    places = [{**d, "label": d.get("label") or f"Place {n + 1}"} for n, d in sorted(items["destinations"].items())]
    for d in places:
        d["id"] = d.get("id") or text.make_id(d["label"])
    _unique_ids(places)     # before any assumption names one
    prefs["destinations"] = [_destination(d, prefs, city, assume) for d in places]
    for d in prefs["destinations"]:
        d["allowed_modes"], notes = store_modes(d["allowed_modes"], f"destinations.{d['id']}")
        prefs["assumptions"] += notes
    for n, given in sorted(items["wants"].items()):
        want = {"accept": USUAL[given["feature"]], "strength": "prefer", **given}
        allowed = CLAIMS[f"features.{want['feature']}"]["enum"]
        want["accept"] = [a for a in want["accept"] if a in allowed] or list(USUAL[want["feature"]])
        if want["accept"] != given.get("accept"):
            assume(f"wants.{want['feature']}.accept", f"Taken to mean {' or '.join(want['accept']).replace('_', ' ')}.")
        if "strength" not in given:
            assume(f"wants.{want['feature']}.strength", "Treated as a preference, not a must.")
        prefs["wants"].append(want)
    for group, n, field, note in skipped:
        where = f"{group}.{prefs[group][n].get('id') or prefs[group][n]['feature']}.{field}" if group else field
        if all(a["field"] != where for a in prefs["assumptions"]):
            assume(where, note)
    for field, note in _FILLED.items():
        if field not in written and all(a["field"] != field for a in prefs["assumptions"]):
            assume(field, note)
    return prefs, [{"section": None, "item": None, "question": None, "prompt": "These answers do not fit together:", "problem": p}
                   for p in contracts.check("preferences", prefs)]


# Filled in even when the script does not ask. A script's own wording for a skipped question wins.
_FILLED = {"budget.basis": "Listed rents are compared, since that is what most months cost.",
           "budget.over_limit": "Homes over your rent limits are marked, not ruled out.",
           "budget.include_required_fees": "Required monthly fees are counted when they are known.",
           "bedrooms.min": "Studios are included.", "weights": "Cost and commute count most, then features, timing, space and area.",
           "show_unconfirmed": "Homes that need a check are shown and marked.", "contact.drafts_enabled": "Drafts stay off."}


def _empty(city, now, id_):
    return {"schema_version": "1.0", "id": id_, "city_id": city["id"], "updated_at": text.stamp(now, city), "people": [],
            "budget": {"currency": city["currency"], "comfort_max": None, "hard_max": None, "over_limit": "flag", "qualify_max": None, "basis": "gross", "include_required_fees": True},
            "move_in": {"earliest": None, "latest": None}, "lease_months": {"min": None, "max": None}, "bedrooms": {"min": 0, "max": None}, "min_area": None,
            "areas": {"only": [], "prefer": [], "avoid": [], "exclude": []}, "wants": [], "destinations": [], "preferred_buildings": [], "excluded_homes": [],
            "weights": dict(WEIGHTS), "show_unconfirmed": True, "contact": {"drafts_enabled": False, "signature": None, "follow_up_after_days": None},
            "assumptions": []}


def _person(n, given):
    label = given.get("label") or f"Person {n + 1}"
    return {"id": given.get("id") or text.make_id(label), "label": label}


def _unique_ids(items):
    taken = {i["id"] for i in items}
    seen = set()
    for item in items:
        id_, n = item["id"], 2
        while item["id"] in seen or item["id"] != id_ and item["id"] in taken:
            item["id"], n = f"{id_}-{n}", n + 1
        seen.add(item["id"])


def _destination(given, prefs, city, assume):
    given = copy.deepcopy(given)
    id_, people = given["id"], prefs["people"]
    who = given.pop("person_id", None)
    named = [p for p in people if who and text.plain(who) == text.plain(p["label"])] or [p for p in people if who and text.plain(who) == p["id"]]
    person = (named or people)[0]
    if len(named) != 1:
        why = f"More than one person is called {who}, so this" if named else f"Nobody here is called {who}, so this" if who else "This"
        assume(f"destinations.{id_}.person_id", f"{why} is taken to be {person['label']}'s trip ({person['id']}).")
    modes = list(given.get("allowed_modes") or ())
    if ANY_TRANSIT in modes:
        modes = [m for m in modes if m != ANY_TRANSIT] + [m for m in city["travel_modes"] if m in TRANSIT]
    if not modes:
        modes = list(city["travel_modes"])
        assume(f"destinations.{id_}.allowed_modes", "Every way of travelling in this city is accepted.")
    blank = {"arrive_by": None, "days": [], "strength": "prefer", "max_typical_minutes": None, "max_worst_case_minutes": None, "allow_mixed": False,
             "max_transfers": None, "max_walk_minutes": None}
    return {**blank, **given, "id": id_, "person_id": person["id"], "allowed_modes": list(dict.fromkeys(modes))}
