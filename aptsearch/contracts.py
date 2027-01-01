"""Loads the JSON Schemas in contracts/ and checks documents against them.

    check("listing", doc)      -> list of problems, empty when valid
    require("listing", doc)    -> doc, or raises ContractError
    check_bundle(folder)       -> problems across a folder of documents that refer to each other

The validator covers the part of JSON Schema 2020-12 the contracts use. A keyword it does not know is an error,
so a schema can never ask for something that is silently skipped.
"""
import json
import math
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "contracts"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
NOTES = {"$schema", "$id", "$defs", "title", "description"}
RULES = {"$ref", "type", "enum", "const", "anyOf", "properties", "required", "additionalProperties", "items", "minItems",
         "maxItems", "uniqueItems", "minLength", "maxLength", "pattern", "format", "minimum", "maximum", "exclusiveMinimum"}
AUTOMATED = ("documented_api", "public_feed", "partner_feed")
# Bundle file -> (contract, whether the file holds a list)
BUNDLE = {"city": ("city", False), "sources": ("source", True), "source-records": ("source-record", True), "listings": ("listing", True),
          "preferences": ("preferences", False), "interview": ("interview", False), "commutes": ("commute", True), "building-checks": ("building-check", True),
          "shortlist": ("shortlist", False), "drafts": ("draft", True), "resolutions": ("resolution", True), "map-scene": ("map-scene", False),
          "setup-report": ("setup-report", False)}


class ContractError(ValueError):
    def __init__(self, name, problems):
        super().__init__(f"{name}: " + "; ".join(problems))
        self.problems = problems


@lru_cache(None)
def schema(name):
    return json.loads((ROOT / f"{name}.schema.json").read_text(encoding="utf-8"))


def names():
    return sorted(p.name.removesuffix(".schema.json") for p in ROOT.glob("*.schema.json") if p.name != "common.schema.json")


def read(path):
    """Strict JSON: NaN and Infinity are refused, and so is a key given twice."""
    def refuse(word):
        raise ValueError(f"{word} is not valid JSON")

    def once(pairs):
        out = dict(pairs)
        if len(out) != len(pairs):
            raise ValueError("the same key appears twice in one object")
        return out
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse, object_pairs_hook=once)


def check(name, doc):
    out = []
    _walk(schema(name), doc, "", name, out)
    if not out and name in SEMANTIC:
        SEMANTIC[name](doc, lambda at, text: out.append(f"{at}: {text}"))
    return out


def require(name, doc):
    problems = check(name, doc)
    if problems:
        raise ContractError(name, problems)
    return doc


# ---- JSON Schema ------------------------------------------------------------

def _resolve(ref, here):
    file, _, pointer = ref.partition("#")
    name = file.removesuffix(".schema.json") or here
    node = schema(name)
    for step in pointer.strip("/").split("/") if pointer.strip("/") else []:
        node = node[step]
    return node, name


def _same(a, b):
    """JSON equality: 1 and 1.0 match, 1 and true do not."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def _is(kind, v):
    if kind in ("number", "integer"):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and (kind == "number" or float(v).is_integer())
    return isinstance(v, TYPES[kind])


def _format(kind, v):
    try:
        if kind == "date":
            return bool(re.fullmatch(r"\d{4}-\d\d-\d\d", v)) and bool(date.fromisoformat(v))
        if kind == "date-time":
            return bool(re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", v)) and datetime.fromisoformat(v).tzinfo is not None
    except ValueError:
        return False
    raise ValueError(f"Unknown format in a contract: {kind}")


def _walk(s, v, at, here, out):
    unknown = set(s) - NOTES - RULES
    if unknown:
        raise ValueError(f"Unsupported schema keyword in {here}: {', '.join(sorted(unknown))}")
    where = at or "document"

    def bad(text):
        out.append(f"{where}: {text}")
    if "$ref" in s:
        node, name = _resolve(s["$ref"], here)
        _walk(node, v, at, name, out)
    if "anyOf" in s:
        tries = []
        for option in s["anyOf"]:
            found = []
            _walk(option, v, at, here, found)
            if not found:
                break
            tries.append(found)
        else:
            # Report the closest option; "must be null" on its own would hide the real problem.
            out.extend(max(tries, key=lambda f: max(len(p.split(":")[0]) for p in f)) if v is not None else tries[0])
            return
    if "type" in s:
        kinds = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(_is(k, v) for k in kinds):
            bad(f"must be {' or '.join(kinds)}")
            return
    if "const" in s and not _same(v, s["const"]):
        bad(f"must be {s['const']!r}")
    if "enum" in s and not any(_same(v, x) for x in s["enum"]):
        bad(f"must be one of {', '.join(map(str, s['enum']))}")
    if isinstance(v, str):
        if len(v) < s.get("minLength", 0):
            bad("must not be empty")
        if len(v) > s.get("maxLength", len(v)):
            bad(f"must be at most {s['maxLength']} characters")
        if "pattern" in s and not re.search(s["pattern"], v):
            bad(f"{v!r} does not match {s['pattern']}")
        if "format" in s and not _format(s["format"], v):
            bad(f"{v!r} is not a valid {s['format']}")
    elif _is("number", v):
        if "minimum" in s and v < s["minimum"]:
            bad(f"must be at least {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            bad(f"must be at most {s['maximum']}")
        if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]:
            bad(f"must be more than {s['exclusiveMinimum']}")
    elif isinstance(v, list):
        if len(v) < s.get("minItems", 0):
            bad(f"needs at least {s['minItems']} item(s)")
        if len(v) > s.get("maxItems", len(v)):
            bad(f"takes at most {s['maxItems']} item(s)")
        if s.get("uniqueItems") and any(_same(a, b) for i, a in enumerate(v) for b in v[:i]):
            bad("has a repeated item")
        if "items" in s:
            for i, x in enumerate(v):
                _walk(s["items"], x, f"{at}[{i}]", here, out)
    elif isinstance(v, dict):
        props = s.get("properties", {})
        for k in s.get("required", ()):
            if k not in v:
                bad(f"is missing {k!r}")
        for k, x in v.items():
            path = f"{at}.{k}" if at else k
            if k in props:
                _walk(props[k], x, path, here, out)
            elif s.get("additionalProperties") is False:
                bad(f"has an unknown field {k!r}")
            elif isinstance(s.get("additionalProperties"), dict):
                _walk(s["additionalProperties"], x, path, here, out)


# ---- rules a schema cannot say ------------------------------------------------

def field(doc, path):
    """field(listing, "rent.gross"); None when any step is missing."""
    for step in path.split("."):
        doc = doc.get(step) if isinstance(doc, dict) else None
    return doc


def claimable():
    """Listing fields that must name the observation they came from."""
    return list(schema("common")["$defs"]["claims"]["properties"])


def _unique(items, key, at, bad):
    seen = set()
    for i, x in enumerate(items):
        if x[key] in seen:
            bad(f"{at}[{i}].{key}", f"{x[key]!r} is used twice")
        seen.add(x[key])


def _observation(o, at, bad):
    if (o["method"] == "derived") != (o["source_id"] is None):
        bad(at, "source_id is null exactly when the method is 'derived'")
    reads = [moment(t) for t in (*o.get("earlier_reads", ()), o["observed_at"])]
    if any(a >= b for a, b in zip(reads, reads[1:])):
        bad(f"{at}.earlier_reads", "run from oldest to newest and end before observed_at")


def _source(d, bad):
    a = d["access"]
    if a["automated"]:
        if a["method"] not in AUTOMATED:
            bad("access.automated", f"only {', '.join(AUTOMATED)} may be read automatically")
        if a["permission"] != "permitted":
            bad("access.automated", "needs permission 'permitted'")
        # A partner feed rests on a permission recorded in 'basis', so it has no public pages to cite.
        for k in ("reviewed_on",) if a["method"] == "partner_feed" else ("docs_url", "terms_url", "reviewed_on"):
            if a[k] is None:
                bad(f"access.{k}", "is required for automated reading")
        if d["limits"]["min_interval_minutes"] is None:
            bad("limits.min_interval_minutes", "is required for automated reading")
    if a["permission"] == "not_permitted" and a["method"] in AUTOMATED:
        bad("access.method", "a source that forbids access can only be link_only, manual_entry, email_alert or user_export")
    if d["coverage"]["complete"] and not d["coverage"]["building_ids"]:
        bad("coverage.building_ids", "is required when coverage is complete")


def _record(d, bad):
    o = d["observation"]
    if o["method"] == "derived":
        bad("observation.method", "an adapter reports what a source said; only the pipeline derives")
    _observation(o, "observation", bad)
    if d["building_id"] is None and "building.address" not in o["claims"]:
        bad("building_id", "needs a building id or a claimed address")


def _listing(d, bad):
    _unique(d["observations"], "id", "observations", bad)
    obs = {o["id"]: o for o in d["observations"]}
    for i, o in enumerate(d["observations"]):
        _observation(o, f"observations[{i}]", bad)
    known = claimable()
    for path in known:
        value, source = field(d, path), d["field_sources"].get(path)
        if value is None and source:
            bad(f"field_sources.{path}", "points at a field that is null")
        elif value is not None and not source:
            bad(path, "has a value but no source; add it to field_sources")
        elif value is not None and source not in obs:
            bad(f"field_sources.{path}", f"unknown observation {source!r}")
        elif value is not None and not _same(obs[source]["claims"].get(path), value):
            bad(path, f"does not match what {source!r} claimed")
    for path in set(d["field_sources"]) - set(known):
        bad(f"field_sources.{path}", "is not a sourced field")
    for i, c in enumerate(d["conflicts"]):
        if c["field"] not in known:
            bad(f"conflicts[{i}].field", "is not a sourced field")
        for o in c["observation_ids"]:
            if c["field"] not in obs.get(o, {"claims": {}})["claims"]:
                bad(f"conflicts[{i}]", f"{o!r} makes no claim about {c['field']}")
    for i, p in enumerate(d["price_history"]):
        if p["observation_id"] not in obs:
            bad(f"price_history[{i}]", "unknown observation")
    if d["contact"] and d["contact"]["observation_id"] not in obs:
        bad("contact.observation_id", "a contact must name the observation that published it")
    if moment(d["first_seen_at"]) > moment(d["last_checked_at"]):
        bad("first_seen_at", "is after last_checked_at")


def moment(text):
    return datetime.fromisoformat(text)


def _ordered(lo, hi, at, bad):
    if lo is not None and hi is not None and lo > hi:
        bad(at, f"{lo} is after or above {hi}")


def _preferences(d, bad):
    for k in ("people", "destinations"):
        _unique(d[k], "id", k, bad)
    b = d["budget"]
    _ordered(b["comfort_max"], b["hard_max"], "budget", bad)
    _ordered(d["move_in"]["earliest"], d["move_in"]["latest"], "move_in", bad)
    _ordered(d["lease_months"]["min"], d["lease_months"]["max"], "lease_months", bad)
    _ordered(d["bedrooms"]["min"], d["bedrooms"]["max"], "bedrooms", bad)
    if d["lease_months"].get("strength") == "must" and d["lease_months"]["min"] is None and d["lease_months"]["max"] is None:
        bad("lease_months", "a firm lease length needs a shortest or a longest number of months")
    if d.get("min_area_strength") == "must" and not d["min_area"]:
        bad("min_area", "a firm size needs a number above zero")
    people = {p["id"] for p in d["people"]}
    for i, x in enumerate(d["destinations"]):
        at = f"destinations[{i}]"
        if x["person_id"] not in people:
            bad(f"{at}.person_id", f"unknown person {x['person_id']!r}")
        _ordered(x["max_typical_minutes"], x["max_worst_case_minutes"], at, bad)
    _unique(d["wants"], "feature", "wants", bad)
    allowed = schema("common")["$defs"]["claims"]["properties"]
    for i, w in enumerate(d["wants"]):
        for v in w["accept"]:
            if v not in allowed[f"features.{w['feature']}"]["enum"]:
                bad(f"wants[{i}].accept", f"{v!r} is not a value of {w['feature']}")
    a = d["areas"]
    for x in set(a["only"] + a["prefer"]) & set(a["exclude"] + a["avoid"]):
        bad("areas", f"{x!r} is both wanted and unwanted")


def _interview(d, bad):
    prefs = schema("preferences")
    for i, s in enumerate(d["sections"]):
        _unique(s["questions"], "id", f"sections[{i}].questions", bad)
        base = prefs["properties"][s["repeat_for"]]["items"] if s["repeat_for"] else prefs
        for j, q in enumerate(s["questions"]):
            at, node = f"sections[{i}].questions[{j}]", base
            for step in q["writes"].split("."):
                node = node.get("properties", {}).get(step)
                if node is None:
                    bad(f"{at}.writes", f"{q['writes']!r} is not a preferences field")
                    break
            if (q["answer"] in ("choice", "multi_choice")) != bool(q["choices"]):
                bad(f"{at}.choices", "are given exactly when the answer is a choice")


def _commute(d, bad):
    _unique(d["options"], "id", "options", bad)
    for i, o in enumerate(d["options"]):
        at, t = f"options[{i}]", o["door_to_door"]
        for where, m in ((at, t), *((f"{at}.legs[{j}]", g["minutes"]) for j, g in enumerate(o["legs"]))):
            _ordered(m["best"], m["typical"], where, bad)
            _ordered(m["typical"], m["worst"], where, bad)
        if (t["worst"] is None) != (o["worst_basis"] == "unknown"):
            bad(f"{at}.worst_basis", "is 'unknown' exactly when the slowest time is null")
        for k in ("typical", "worst"):
            legs = [g["minutes"][k] for g in o["legs"]]
            # One minute of slack per leg, because each leg is rounded on its own.
            if t[k] is not None and None not in legs and sum(legs) > t[k] + len(legs):
                bad(f"{at}.door_to_door.{k}", "is shorter than its legs together")


def _building_check(d, bad):
    if d["match"]["confidence"] == "rejected" and d["finding"] != "unknown":
        bad("finding", "is 'unknown' when the record belongs to another building")


def _shortlist(d, bad):
    _unique(d["entries"], "listing_id", "entries", bad)
    if sorted(e["rank"] for e in d["entries"]) != list(range(1, len(d["entries"]) + 1)):
        bad("entries", "ranks must run 1, 2, 3 with no gap or tie")
    elif [e["listing_id"] for e in sorted(d["entries"], key=lambda e: e["rank"])] != [e["listing_id"] for e in sorted(d["entries"], key=rank_key)]:
        bad("entries", "rank order is fit, check, miss, then higher score, then listing id")
    for i, e in enumerate(d["entries"]):
        at = f"entries[{i}]"
        _unique(e["gates"], "key", f"{at}.gates", bad)
        _unique(e.get("over_limits", []), "key", f"{at}.over_limits", bad)
        if {x["key"] for x in e.get("over_limits", [])} & {g["key"] for g in e["gates"]}:
            bad(f"{at}.over_limits", "a limit is either a gate or a mark, not both")
        if e["verdict"] != verdict(e["gates"]):
            bad(f"{at}.verdict", f"should be {verdict(e['gates'])!r} given its gates")
        if e["score"] != max(0, min(100, round(sum(p["points"] for p in e["score_parts"])))):
            bad(f"{at}.score", "does not add up from score_parts")
        for p in e["score_parts"]:
            if p["points"] > p["max"]:
                bad(f"{at}.score_parts", f"{p['key']!r} is over its maximum")


def verdict(gates):
    results = [g["result"] for g in gates]
    return "miss" if False in results else "check" if None in results else "fit"


def rank_key(entry):
    return ("fit", "check", "miss").index(entry["verdict"]), -entry["score"], entry["listing_id"]


def _draft(d, bad):
    if (d["status"] == "sent_by_user") != (d["marked_sent_at"] is not None):
        bad("marked_sent_at", "is set exactly when the person says they sent it")
    if (d["kind"] == "follow_up") != (d["follows"] is not None):
        bad("follows", "is set exactly for a follow-up")
    if d["channel"] == "email" and d["subject"] is None:
        bad("subject", "is required for an email")


def _resolution(d, bad):
    lease = d["field"] == "rent.lease_months"
    if lease and not (float(d["value"]).is_integer() and d["value"] <= 600):
        bad("value", "a lease length is a whole number of months, at most 600")
    if not lease and d["value"] > 100_000:
        bad("value", "is too large for a floor area")
    if d["rent"] is not None and not lease:
        bad("rent", "is kept only with a lease length")
    if moment(f"{d['learned_on']}T00:00:00+14:00") > moment(d["decided_at"]):
        bad("learned_on", "is after decided_at")
    said = [(e["source_id"], e["value"], e["words"]) for e in d["evidence"]]
    if len(said) != len(set(said)):
        bad("evidence", "lists the same statement twice")
    if any(e["value"] is None and e["words"] is None for e in d["evidence"]):
        bad("evidence", "a statement has a value, words or both")
    latest = [e["source_id"] for e in d["evidence"] if e["latest"]]
    if sorted(map(str, latest)) != sorted({str(e["source_id"]) for e in d["evidence"]}):
        bad("evidence", "each source has exactly one latest statement")


def _city(d, bad):
    b, c = d["bounds"], d["center"]
    if not (b["south"] < b["north"] and b["west"] < b["east"]):
        bad("bounds", "south must be below north and west left of east")
    elif not (b["south"] <= c["lat"] <= b["north"] and b["west"] <= c["lng"] <= b["east"]):
        bad("center", "is outside bounds")
    for k in ("neighborhoods", "landmarks", "datasets", "disruptions"):
        _unique(d[k], "id", k, bad)
    for i, x in enumerate(d["disruptions"]):
        _ordered(x["from"], x["until"], f"disruptions[{i}]", bad)


def _scene(d, bad):
    _unique(d["buildings"], "building_id", "buildings", bad)
    s = d["surroundings"]
    if (s["height_scale"] < 1) != (s["scale_note"] is not None):
        bad("surroundings.scale_note", "is given exactly when surroundings are drawn below true height")
    if (s["style"] == "scaled") != (s["height_scale"] < 1):
        bad("surroundings.height_scale", "is below 1 exactly when the style is 'scaled'")
    if sum(b["emphasis"] == "focus" for b in d["buildings"]) > 1:
        bad("buildings", "only one building can be in focus")
    known = {b["building_id"] for b in d["buildings"]}
    for i, b in enumerate(d["buildings"]):
        if (b["height_m"] is None) != (b["height_basis"] == "unknown"):
            bad(f"buildings[{i}].height_basis", "is 'unknown' exactly when height_m is null")
        shapes = [] if b["footprint"] is None else [b["footprint"]["coordinates"]] if b["footprint"]["type"] == "Polygon" else b["footprint"]["coordinates"]
        if any(ring[0] != ring[-1] for shape in shapes for ring in shape):
            bad(f"buildings[{i}].footprint", "every ring must end where it starts")
    for i, r in enumerate(d["routes"]):
        if r["building_id"] not in known:
            bad(f"routes[{i}]", f"unknown building {r['building_id']!r}")


def _setup(d, bad):
    need = {"barebones": ("barebones",), "full": ("barebones", "full")}
    for level, kinds in need.items():
        ready = all(c["ok"] is True for c in d["checks"] if c["needed_for"] in kinds)
        if d["ready"][level] != ready:
            bad(f"ready.{level}", "does not agree with the checks")


SEMANTIC = {"source": _source, "source-record": _record, "listing": _listing, "preferences": _preferences, "interview": _interview,
            "commute": _commute, "building-check": _building_check, "shortlist": _shortlist, "draft": _draft, "resolution": _resolution, "city": _city, "map-scene": _scene, "setup-report": _setup}


# ---- documents that refer to each other -----------------------------------------

def load_bundle(folder):
    """{file name: parsed JSON} for the bundle files present in a folder."""
    return {k: read(p) for k in BUNDLE if (p := Path(folder) / f"{k}.json").exists()}


def check_bundle(folder):
    try:
        docs = load_bundle(folder)
    except ValueError as exc:
        return [f"{folder}: {exc}"]
    if not docs:
        return [f"{folder}: no contract files here"]
    out = []
    for k, doc in docs.items():
        name, many = BUNDLE[k]
        if many and not isinstance(doc, list):
            out.append(f"{k}.json: must be a list")
            continue
        for i, item in enumerate(doc if many else [doc]):
            out += [f"{k}.json{f'[{i}]' if many else ''} {p}" for p in check(name, item)]
    return out or _links(docs)


def _links(docs):
    out = []

    def need(ok, text):
        if not ok:
            out.append(text)
    city, prefs, listings = docs.get("city"), docs.get("preferences"), docs.get("listings", [])
    sources = {s["id"]: s for s in docs.get("sources", [])}
    homes, buildings = {l["id"]: l for l in listings}, {l["building"]["id"] for l in listings}
    for k in ("sources", "listings", "drafts"):
        ids = [x["id"] for x in docs.get(k, [])]
        need(len(ids) == len(set(ids)), f"{k}.json: an id is used twice")
    if city:
        hoods, modes = {n["id"] for n in city["neighborhoods"]}, set(city["travel_modes"])
        for k in ("preferences", "shortlist", "map-scene"):
            need(k not in docs or docs[k]["city_id"] == city["id"], f"{k}.json: belongs to another city")
        for s in sources.values():
            need(city["id"] in s["city_ids"], f"source {s['id']}: does not cover {city['id']}")
        for l in listings:
            need(l["city_id"] == city["id"], f"listing {l['id']}: belongs to another city")
            need(l["rent"]["currency"] == city["currency"], f"listing {l['id']}: currency differs from the city's")
            need(l["size"]["area_unit"] == city["area_unit"], f"listing {l['id']}: area unit differs from the city's")
            need(l["building"]["neighborhood_id"] in hoods | {None}, f"listing {l['id']}: unknown neighborhood")
        if prefs:
            need(prefs["budget"]["currency"] == city["currency"], "preferences: currency differs from the city's")
            need(set(sum(prefs["areas"].values(), [])) <= hoods, "preferences: unknown neighborhood in areas")
            for x in prefs["destinations"]:
                need(set(x["allowed_modes"]) <= modes, f"destination {x['id']}: a travel mode the city does not have")
    if "sources" in docs:
        seen = [(f"listing {l['id']}", o) for l in listings for o in l["observations"]]
        for where, o in seen + [("source-records.json", r["observation"]) for r in docs.get("source-records", [])]:
            if o["source_id"] is None:
                continue
            src = sources.get(o["source_id"])
            need(src, f"{where}: unknown source {o['source_id']!r}")
            if src:
                need(o["method"] in (src["access"]["method"], "manual_entry"), f"{where}: {o['id']} used {o['method']}, but {src['id']} allows {src['access']['method']}")
                need(o["method"] not in AUTOMATED or src["access"]["permission"] == "permitted", f"{where}: {src['id']} is not cleared for reading")
    goals = {x["id"] for x in prefs["destinations"]} if prefs else set()
    pairs = [(c["building_id"], c["destination_id"]) for c in docs.get("commutes", [])]
    need(len(pairs) == len(set(pairs)), "commutes.json: the same building and destination appear twice")
    for c in docs.get("commutes", []):
        need(not prefs or c["destination_id"] in goals, f"commute from {c['building_id']}: unknown destination {c['destination_id']!r}")
        need(not city or c["city_id"] == city["id"], f"commute from {c['building_id']}: belongs to another city")
        need(not listings or c["building_id"] in buildings, f"commute: unknown building {c['building_id']!r}")
    for c in docs.get("building-checks", []):
        need(not listings or c["building_id"] in buildings, f"building check: unknown building {c['building_id']!r}")
        need(not city or c["city_id"] == city["id"], f"building check for {c['building_id']}: belongs to another city")
        need(not city or c["dataset_id"] in {d["id"] for d in city["datasets"]}, f"building check for {c['building_id']}: unknown dataset {c['dataset_id']!r}")
    if "shortlist" in docs:
        s = docs["shortlist"]
        need(not prefs or s["preferences_id"] == prefs["id"], "shortlist.json: made for other preferences")
        for e in s["entries"]:
            need(e["listing_id"] in homes, f"shortlist: unknown listing {e['listing_id']!r}")
        for c in s["changes"]:
            need(c["listing_id"] in homes or c["listing_id"] is None, f"shortlist: change {c['id']} names an unknown listing")
    drafts = {d["id"]: d for d in docs.get("drafts", [])}
    # Drafts written before they were turned off are history; one written after that should not exist.
    need(not prefs or prefs["contact"]["drafts_enabled"] or all(moment(d["created_at"]) <= moment(prefs["updated_at"]) for d in drafts.values()),
         "drafts.json: a draft was written while the person had not turned them on")
    for d in drafts.values():
        l = homes.get(d["listing_id"])
        need(l, f"draft {d['id']}: unknown listing")
        # Newer facts may have come in since; drafts.changed_since says so. What was stated must still be traceable.
        said = {o["id"]: o["claims"] for o in l["observations"]} if l else {}
        for f in d["facts_used"] if l else []:
            need(f["field"] in said.get(f["observation_id"], {}), f"draft {d['id']}: {f['observation_id']} does not state {f['field']}")
        if d["follows"]:
            before = drafts.get(d["follows"])
            need(before and before["status"] == "sent_by_user" and before["listing_id"] == d["listing_id"],
                 f"draft {d['id']}: follows a message that was not marked as sent for this listing")
    settled = [(r["listing_id"], r["field"]) for r in docs.get("resolutions", [])]
    need(len(settled) == len(set(settled)), "resolutions.json: the same fact about a home is settled twice")
    for id_, field in settled:
        need(id_ in homes, f"resolution of {field}: unknown listing {id_!r}")
    if "map-scene" in docs:
        for b in docs["map-scene"]["buildings"]:
            need(b["building_id"] in buildings, f"map-scene: unknown building {b['building_id']!r}")
            for h in b["homes"]:
                need(h["listing_id"] in homes and homes[h["listing_id"]]["building"]["id"] == b["building_id"], f"map-scene: {h['listing_id']} is not in {b['building_id']}")
        for r in docs["map-scene"]["routes"]:
            need(not prefs or r["destination_id"] in goals, f"map-scene: unknown destination {r['destination_id']!r}")
    return out
