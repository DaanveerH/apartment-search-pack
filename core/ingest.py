"""Turns a file the person exported, or facts they typed, into source records. Reads local files only."""
import csv
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from aptsearch import contracts
from aptsearch.ports import FetchResult, NeedsSetup, SourceError

from . import text

MAX_BYTES, MAX_ROWS = 10_000_000, 5_000
CLAIMS = contracts.schema("common")["$defs"]["claims"]["properties"]
EXTRA = ("lat", "lng", "url", "source_key", "building_id", "status", "observed_at", "note", "contact.name", "contact.role", "contact.email",
         "contact.phone", "contact.url")
FIELDS = (*CLAIMS, *EXTRA)
# Common column headings. A mapping passed by the caller is used first.
ALIASES = {
    "unit": "unit apt apartment unit_number apartment_number", "building.name": "building building_name property property_name",
    "building.address": "address street street_address full_address location_address", "building.neighborhood_id": "neighborhood neighbourhood area district",
    "rent.gross": "rent price gross_rent listed_rent monthly_rent asking_rent", "rent.net_effective": "net_rent net_effective net_effective_rent",
    "rent.required_fees": "fees monthly_fees required_fees", "rent.fees_note": "fees_note fee_details", "rent.lease_note": "lease_note lease_details", "size.area_note": "area_note size_note", "rent.concession": "concession concessions special specials",
    "rent.lease_months": "lease lease_months lease_term lease_length", "size.bedrooms": "beds bedrooms bed br", "size.bathrooms": "baths bathrooms bath ba",
    "size.area": "sqft sq_ft square_feet sqm size floor_area", "floor": "floor", "available_from": "available available_from availability available_date move_in_date",
    "features.outdoor": "outdoor outdoor_space balcony", "features.laundry": "laundry washer_dryer", "features.view": "view views",
    "features.elevator": "elevator lift", "features.step_free": "step_free wheelchair_accessible", "features.pets": "pets pet_policy",
    "features.furnished": "furnished", "features.cooling": "cooling ac air_conditioning", "features.dishwasher": "dishwasher", "features.parking": "parking",
    "lat": "lat latitude", "lng": "lng lon long longitude", "url": "url link listing_url", "source_key": "id listing_id source_key reference",
    "building_id": "building_id", "status": "status listing_status", "observed_at": "observed_at last_seen seen_at checked_at saved_at exported_at",
    "note": "note notes comment comments", "contact.name": "contact contact_name agent agent_name", "contact.role": "contact_role",
    "contact.email": "contact_email agent_email email", "contact.phone": "contact_phone agent_phone phone", "contact.url": "contact_url",
}
HEADINGS = {alias: field for field, names in ALIASES.items() for alias in names.split()}
STATUS = {"active": "active", "available": "active", "for rent": "active", "in contract": "in_contract", "in_contract": "in_contract", "pending": "in_contract",
          "application pending": "in_contract", "under contract": "in_contract", "rented": "rented", "leased": "rented", "let": "rented", "let agreed": "in_contract"}


def user_source(source_id, name, city, method="user_export", basis=None):
    """A source document for the person's own file or typing. Pass a directory entry instead when one exists."""
    if method not in ("user_export", "manual_entry"):
        raise ValueError("A personal source is a user_export or a manual_entry")
    basis = basis or ("Typed in by the person." if method == "manual_entry" else "The person exported this file themselves and chose it here.")
    return contracts.require("source", {
        "schema_version": "1.0", "id": source_id, "name": name, "city_ids": [city["id"]], "kind": "user", "homepage": None,
        "access": {"method": method, "permission": "permitted", "automated": False, "basis": basis, "docs_url": None, "terms_url": None, "reviewed_on": None},
        "requires_env": [], "limits": {"min_interval_minutes": None, "max_requests_per_day": None, "retention": None},
        "coverage": {"complete": False, "building_ids": [], "note": "A home missing from this file means nothing."}, "attribution": None})


def allowed(source, method):
    """Why this source must not be read this way, or None."""
    access = source["access"]
    if method == "manual_entry":
        return None         # a person may always write down what they saw
    if access["method"] == "link_only":
        return f"{source['name']} may only be opened by a person."
    if access["method"] != method:
        return f"{source['name']} is read by {access['method']}, not {method}."
    # Only software reading on its own needs clearance; a person's own export is theirs to bring.
    if method != "user_export" and access["permission"] != "permitted":
        return f"{source['name']} is not cleared for reading: {access['basis']}"
    return None


def _claims(row, city):
    """(claims, problems) from {field: raw value}."""
    out, problems = {}, []
    currency, locale = city["currency"], city["locale"]

    def put(name, result):
        value, problem = result
        if problem:
            problems.append(f"{name}: {problem}")
        elif value is not None:
            out[name] = value

    unit = None
    if not text.blank(row.get("building.address")):
        out["building.address"], unit = text.split_address(row["building.address"])
        if not out["building.address"]:
            del out["building.address"]
    if not text.blank(row.get("unit")):
        unit = text.unit_label(row["unit"]) or unit     # a bare "Unit" or "#" says nothing about the one in the address
    if unit:
        out["unit"] = unit
    for name in ("building.name", "rent.concession", "rent.fees_note", "rent.lease_note", "size.area_note"):
        if not text.blank(row.get(name)):
            out[name] = text.clean(row[name])
    put("rent.gross", text.money(row.get("rent.gross"), currency, locale))
    put("rent.net_effective", text.money(row.get("rent.net_effective"), currency, locale))
    put("rent.required_fees", text.fees(row.get("rent.required_fees"), currency, locale))
    def one_number(name, words, result):
        """What is not one number is kept in the source's words, so that it replaces an older number. A range or an estimate is an
        answer; anything else is also reported as something to look at."""
        said = text.clean(row.get(name))
        if result[1]:
            out[words] = f"{out[words]}; {said}" if words in out else said
        if not result[1] or not text.loose_words(row.get(name), lease=name == "rent.lease_months"):
            put(name, result)
    one_number("rent.lease_months", "rent.lease_note", text.lease_months(row.get("rent.lease_months")))
    put("size.bedrooms", text.bedrooms(row.get("size.bedrooms")))
    put("size.bathrooms", text.count(row.get("size.bathrooms"), "ba|bath|baths|bathroom|bathrooms", "a bathroom count", locale=locale))
    one_number("size.area", "size.area_note", text.area(row.get("size.area"), city["area_unit"], locale))
    put("floor", text.count(row.get("floor"), "st|nd|rd|th|floor", "a floor number", whole=True))
    put("available_from", text.availability(row.get("available_from"), locale))
    for field in (f for f in CLAIMS if f.startswith("features.")):
        name = field.removeprefix("features.")
        put(field, text.feature(name, row.get(field), CLAIMS[field]["enum"]))
        words = text.clean(row.get(f"feature_details.{name}") or row.get(field))
        # Keep the source's own words when they say more than the value does, or could not be turned into one.
        if not text.blank(words) and text.plain(words).replace(" ", "_") not in {*text.YES, *text.NO, *CLAIMS[field]["enum"]}:
            out[f"feature_details.{name}"] = words
    if not text.blank(row.get("building.neighborhood_id")):
        said = text.clean(row["building.neighborhood_id"])
        found = [n["id"] for n in city["neighborhoods"] if text.plain(said) in (n["id"], text.plain(n["name"]))]
        put("building.neighborhood_id", (found[0], None) if found else (None, f"{said!r} is not a neighborhood in this city pack"))
    point = row.get("building.location")
    point = point if isinstance(point, dict) else {"lat": row.get("lat"), "lng": row.get("lng")}
    if not (text.blank(point.get("lat")) and text.blank(point.get("lng"))):
        put("building.location", _point(point, city))
    return out, problems


def _point(point, city):
    try:
        lat, lng = float(point["lat"]), float(point["lng"])
    except (KeyError, TypeError, ValueError):
        return None, "needs both a latitude and a longitude"
    b = city["bounds"]
    if not (b["south"] <= lat <= b["north"] and b["west"] <= lng <= b["east"]):
        return None, f"{lat}, {lng} is outside {city['name']}"
    return {"lat": lat, "lng": lng}, None


def make_record(row, source, city, method, observed_at, key=None):
    """One source record from {field: raw value}. Returns (record or None, problems)."""
    odd = [k for k, v in row.items() if isinstance(v, (dict, list)) and k != "building.location"
           or k == "building.location" and not isinstance(v, dict) and not text.blank(v)]
    claims, problems = _claims({k: v for k, v in row.items() if k not in odd}, city)
    row = {k: v for k, v in row.items() if k not in odd}
    problems += [f"{k}: is not a single value" if k != "building.location" else f"{k}: use latitude and longitude columns" for k in odd]
    link, problem = text.url(row.get("url"))
    if problem:
        problems.append(f"url: {problem}")
    building_id = text.clean(row.get("building_id"))
    if building_id and contracts.check("source-record", {**_BARE, "building_id": building_id}):
        problems.append(f"building_id: {building_id!r} is not an id")
        building_id = None
    if building_id is None and "building.address" not in claims:
        return None, [*problems, "no address, so the home cannot be placed"]
    hint = None
    if not text.blank(row.get("status")):
        hint = STATUS.get(text.plain(text.clean(row["status"])))
        if hint is None:
            problems.append(f"status: {text.clean(row['status'])!r} is not a status this reads")
    source_key = text.clean(row.get("source_key"))
    note = text.clean(row.get("note"))
    # The id comes from the content, so importing the same file twice changes nothing.
    typed = ("typed",) if method == "manual_entry" else ()      # a person's own look is not the same evidence as a row in their file
    id_ = text.make_id(source["id"], text.short_hash(*typed, observed_at, key or "", source_key, link, note, json.dumps(claims, sort_keys=True)))
    contact, contact_problems = _contact(row, id_)
    record = {"schema_version": "1.0", "building_id": building_id, "status_hint": hint, "contact": contact,
              "observation": {"id": id_, "source_id": source["id"], "source_key": source_key, "method": method, "observed_at": observed_at,
                              "url": link, "claims": claims, "note": note}}
    bad = contracts.check("source-record", record)
    return (None, bad) if bad else (record, problems + contact_problems)


_BARE = {"schema_version": "1.0", "status_hint": None, "contact": None,
         "observation": {"id": "x", "source_id": "x", "source_key": None, "method": "manual_entry", "observed_at": "2000-01-01T00:00:00+00:00",
                         "url": None, "claims": {}, "note": None}}


def _contact(row, observation_id):
    said = {k: None if text.blank(row.get(f"contact.{k}")) else text.clean(row[f"contact.{k}"]) for k in ("name", "role", "email", "phone", "url")}
    problems = []
    if said["email"] and not re.fullmatch(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+", said["email"]):
        problems.append(f"contact.email: {said['email']!r} is not an email address")
        said["email"] = None
    said["url"], problem = text.url(said["url"])
    if problem:
        problems.append(f"contact.url: {problem}")
    return ({**said, "observation_id": observation_id} if any(said.values()) else None), problems


# ---- typed by hand -----------------------------------------------------------------

def manual_entry(fields, source, city, now, seen_at=None):
    """A FetchResult with one record. `fields` uses the names in FIELDS or common headings such as "rent" and "beds".

    seen_at is when the person looked at the listing; leave it out only if that is now. Problems raise ValueError,
    because the person is there to correct them.
    """
    row, unknown = _rename(fields, {})
    if unknown:
        raise ValueError(f"Unknown field: {', '.join(unknown)}")
    when, problem = text.moment(seen_at if seen_at is not None else row.pop("observed_at", None), city["timezone"], city["locale"])
    if problem:
        raise ValueError(problem)
    when = when or text.stamp(now, city)
    if datetime.fromisoformat(when) > text.aware(now) + timedelta(minutes=5):
        raise ValueError("That date is in the future")
    record, problems = make_record(row, source, city, "manual_entry", when)
    if problems:
        raise ValueError("; ".join(problems))
    return FetchResult([record], note="1 home added by hand.")


# ---- exported files -------------------------------------------------------------------

def _rename(row, mapping):
    out, unknown = {}, []
    for heading, value in row.items():
        name = mapping.get(heading)
        if name is None and heading not in mapping:
            name = heading if heading in FIELDS else HEADINGS.get(re.sub(r"[^a-z0-9]+", "_", text.plain(heading or "")).strip("_"))
            if name is None:
                unknown.append(str(heading))
        if name and (name not in out or text.blank(out[name])):
            out[name] = value
    return out, unknown


def column_fields(path, mapping=None):
    """[{"heading", "field"}] for every column in the file, in order. field is None for a column that would not be used."""
    headings = list(dict.fromkeys(str(h) for _, row in read_rows(path) if isinstance(row, dict) for h in row if h is not None))
    out = []
    for h in headings:
        named, _ = _rename({h: "x"}, mapping or {})
        out.append({"heading": h, "field": next(iter(named), None)})
    return out


def read_rows(path, holds="listings"):
    """[(row number, {heading: value})] from a CSV or JSON file. A JSON file is a list, or an object with the list under `holds`."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            raise SourceError(f"{path.name} is larger than {MAX_BYTES // 1_000_000} MB.")
        body = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise SourceError(f"{path.name} could not be opened.") from exc
    except UnicodeDecodeError as exc:
        raise SourceError(f"{path.name} is not UTF-8 text. Export it again as UTF-8 CSV or JSON.") from exc
    if path.suffix.lower() == ".json":
        try:
            rows = json.loads(body)
        except (ValueError, RecursionError) as exc:
            raise SourceError(f"{path.name} is not valid JSON.") from exc
        rows = rows.get(holds) if isinstance(rows, dict) else rows
        if not isinstance(rows, list):
            raise SourceError(f"{path.name} should hold a list of {'homes' if holds == 'listings' else holds}.")
        return list(enumerate(rows, 1))
    first = body.split("\n", 1)[0]
    delimiter = max((",", ";", "\t"), key=first.count)
    try:
        reader = csv.DictReader(io.StringIO(body, newline=""), delimiter=delimiter, strict=True)
        rows = [(reader.line_num, r) for r in reader]
    except csv.Error as exc:
        raise SourceError(f"{path.name} is not a readable CSV file: {exc}.") from exc
    headings = [h for h in reader.fieldnames or [] if h]
    if len(headings) != len(set(headings)):
        raise SourceError(f"{path.name} has the same column heading twice.")
    return rows


class ExportFile:
    """SourceAdapter for a CSV or JSON file the person exported.

    exported_at says when the file's facts were true. It is asked for rather than guessed, because a file's own date
    changes when it is copied and an old export must not look fresh. A column such as "last seen" wins, row by row.
    mapping: {"Column heading": field name from FIELDS, or None to ignore the column}.
    """

    def __init__(self, source, exported_at=None, mapping=None):
        self.source, self.exported_at, self.mapping = contracts.require("source", source), exported_at, mapping or {}
        wrong = sorted({str(v) for v in self.mapping.values() if v is not None and v not in FIELDS})
        if wrong:
            raise ValueError(f"Unknown field in mapping: {', '.join(wrong)}")

    def fetch(self, context):
        refusal = allowed(self.source, "user_export")
        if refusal:
            raise SourceError(refusal)
        if not context.files:
            raise NeedsSetup("Choose a file to import.")
        out = FetchResult([])
        for path in context.files:
            self._read(path, context, out)
        out.note = f"{len(out.records)} home(s) read, {len(out.skipped)} thing(s) to look at."
        return out

    def _read(self, path, context, out):
        city, name = context.city, Path(path).name
        default, problem = text.moment(self.exported_at, city["timezone"], city["locale"])
        if problem:
            raise NeedsSetup(f"Export date: {problem}.")
        rows, ignored = read_rows(path), []
        if len(rows) > MAX_ROWS:
            raise SourceError(f"{name} has more than {MAX_ROWS:,} rows.")
        for line, raw in rows:
            where = f"{name} row {line}"
            if not isinstance(raw, dict) or None in raw or None in raw.values() and not name.lower().endswith(".json"):
                out.skipped.append(f"{where}: does not match the column headings")
                continue
            row, unknown = _rename(raw, self.mapping)
            ignored += [u for u in unknown if u not in ignored]
            if all(text.blank(v) for v in row.values()):
                continue
            when, problem = text.moment(row.pop("observed_at", None), city["timezone"], city["locale"])
            if problem:
                out.skipped.append(f"{where}: last seen: {problem}")
                continue
            when = when or default
            if when is None:
                raise NeedsSetup(f"Say when {name} was exported. Its rows do not carry a date.")
            if datetime.fromisoformat(when) > context.now + timedelta(minutes=5):
                out.skipped.append(f"{where}: dated in the future ({when})")
                continue
            record, problems = make_record(row, self.source, city, "user_export", when)
            if record:
                out.records.append(record)
            out.skipped += [f"{where}: {p}" for p in problems]
        if ignored:
            out.skipped.append(f"{name}: columns not used: {', '.join(ignored)}")
