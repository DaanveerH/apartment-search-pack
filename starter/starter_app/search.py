"""One search on disk: a folder of contract documents, plus the person's own marks on them.

The file names are the ones `python3 -m aptsearch validate FOLDER` reads. More files are the starter's own:
decisions.json (what you marked), changes.json (what moved) and sample.json (the sample's fixed date). A search may also have
trips.json (trips you looked up, with the day) and set-aside.json (trips to a place that has since moved or left the preferences).
"""
import json
import os
import re
import shutil
import tempfile
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from aptsearch.contracts import BUNDLE, check, check_bundle, read
from aptsearch.workspace import city_folder

SAMPLE = Path(__file__).resolve().parent.parent / "sample"
KEEP = ("city", "sources", "listings", "preferences", "commutes", "changes", "footprints", "ground", "surroundings", "sample")
INTEREST = ("none", "interested", "favorite", "visiting", "passed")


class Refused(Exception):
    """Something the person can fix. The message is shown to them as written."""

    def __init__(self, message, code=400, problems=()):
        super().__init__(message)
        self.code, self.problems = code, list(problems)


@contextmanager
def explained():
    """Core refuses with a sentence meant for the person. Pass it on as one."""
    try:
        yield
    except PermissionError as exc:
        raise Refused(str(exc), 403) from exc
    except ValueError as exc:
        raise Refused(str(exc), 409) from exc


def write_all(folder, docs):
    """Replace several files as one step. Every new file is complete before the first is swapped in, and a failure puts the old ones back."""
    paths = {name: Path(folder) / f"{name}.json" for name in docs}
    parts, done = {name: path.with_suffix(".part") for name, path in paths.items()}, []
    try:
        for name, doc in docs.items():
            parts[name].write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        for name, path in paths.items():
            old = path.read_bytes() if path.exists() else None
            os.replace(parts[name], path)
            done.append((path, old))
    except BaseException:
        for path, old in reversed(done):
            path.unlink() if old is None else path.write_bytes(old)
        raise
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


def write_json(path, doc):
    write_all(path.parent, {path.stem: doc})


def copy_sample(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for name in KEEP:
        shutil.copyfile(SAMPLE / f"{name}.json", folder / f"{name}.json")


def own_folder(root, name):
    """A search is named, not pointed at, so personal data cannot end up outside the workspace."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name or ""):
        raise Refused("Name a search with small letters, numbers and dashes, such as spring-move.")
    return Path(root) / "searches" / name


def new_search(root, name, city_id, most, bridge, over_limit=None):
    """An empty search in a city that has a pack. The page's questions fill in the rest."""
    folder = own_folder(root, name)
    if folder.exists():
        raise Refused(f"There is already a search called {name}. Open it with --search {name}")
    try:
        pack = city_folder(city_id, root)
    except FileNotFoundError:
        raise Refused(f"There is no city pack called {city_id} yet. It belongs in {Path(root) / 'cities' / city_id / 'city.json'}. starter/README.md says what goes in it.") from None
    city = read(pack / "city.json")
    problems = check("city", city)
    if problems:
        raise Refused(f"{pack / 'city.json'} is not a valid city pack.", problems=problems)
    with explained():
        preferences = bridge.first_preferences(city, most, name, datetime.now(timezone.utc), over_limit)
    docs = {"city": city, "preferences": preferences, "listings": [], "sources": read(pack / "sources.json") if (pack / "sources.json").exists() else []}
    for shapes in ("footprints", "ground", "surroundings"):
        if (pack / f"{shapes}.json").exists():
            docs[shapes] = read(pack / f"{shapes}.json")
    folder.mkdir(parents=True)
    for k, doc in docs.items():
        write_json(folder / f"{k}.json", doc)
    return folder


class Search:
    def __init__(self, folder, bridge):
        self.folder, self.bridge, self.lock = Path(folder), bridge, threading.RLock()
        problems = check_bundle(self.folder)
        missing = [k for k in ("city", "listings", "preferences") if not (self.folder / f"{k}.json").exists()]
        if missing or problems:
            raise Refused(f"{self.folder} is not ready to open.", problems=[f"{k}.json is missing" for k in missing] + problems)
        self.docs = {k: self._load(k, [] if BUNDLE.get(k, ("", True))[1] else None) for k in (*BUNDLE, "changes")}
        self.docs["interview"] = self.docs["interview"] or bridge.interview(self.docs["city"])
        self.decisions = self._load("decisions", {})
        self.saved_trips = self._load("trips", [])
        self.footprints = self._load("footprints", None)
        self.sample = self._load("sample", None)

    def _load(self, name, default):
        path = self.folder / f"{name}.json"
        return read(path) if path.exists() else default

    def _keep(self, **docs):
        """Saves, and only then changes what the app holds, so a full disk never leaves the page showing something that was not kept."""
        write_all(self.folder, {name.replace("_", "-"): doc for name, doc in docs.items()})
        for name, doc in docs.items():
            if name in ("decisions", "trips"):
                setattr(self, {"trips": "saved_trips"}.get(name, name), doc)
            elif name in self.docs:
                self.docs[name] = doc

    def now(self):
        """The sample is frozen on its own day, so its dates and closures keep making sense."""
        return datetime.fromisoformat(self.sample["now"]) if self.sample else datetime.now(timezone.utc).astimezone()

    # ---- reading ----------------------------------------------------------------

    def listing(self, id_):
        for l in self.docs["listings"]:
            if l["id"] == id_:
                return l
        raise Refused("That home is no longer in this search.", 404)

    def shortlist(self):
        if not self.bridge.has("shortlist"):
            return None
        d = self.docs
        return self.bridge.shortlist(d["city"], d["preferences"], d["listings"], d["commutes"], self.decisions, d["changes"], self.now(), d["sources"], d["resolutions"])

    def trips(self):
        """{building: {destination: the verdict on that trip}}, for every home, measured or not."""
        if not (self.bridge.has("trips") and self.bridge.has("shortlist")):
            return {}
        d, prefs = self.docs, self.docs["preferences"]
        day = self.bridge.travel_day(prefs, self.now().date().isoformat())
        known = {(c["building_id"], c["destination_id"]): c for c in d["commutes"]}
        buildings = {l["building"]["id"]: l["building"] for l in d["listings"]}
        told = {b: {g["id"]: {**self.bridge.trip(known.get((b, g["id"])), g, prefs, building, day), "mine": {}} for g in prefs["destinations"]} for b, building in buildings.items()}
        for t in self.saved_trips if self.bridge.has("lookups") else ():
            if t["destination_id"] in told.get(t["building_id"], {}):
                told[t["building_id"]][t["destination_id"]]["mine"][t["option_id"]] = self.bridge.trip_age(t["looked_up_on"], d["city"], self.now())
        return told

    def state(self):
        with self.lock:
            d = self.docs
            return {"now": self.now().isoformat(), "sample": self.sample, "city": d["city"], "sources": d["sources"], "listings": d["listings"], "preferences": d["preferences"],
                    "interview": d["interview"], "commutes": d["commutes"], "trips": self.trips(),
                    "facts": self.bridge.facts(d["listings"], d["sources"]), "freshness": self.bridge.freshness(d["listings"], self.now()), "provisional": self.bridge.provisional(d["listings"], self.now()),
                    "disputes": self.bridge.disputes(d["listings"], d["sources"], d["resolutions"], d["city"], self.now()), "shortlist": self.shortlist(), "decisions": self.decisions,
                    "changes": d["changes"], "drafts": d["drafts"], "due": self.bridge.due(d["drafts"], d["listings"], d["preferences"], d["city"], self.now()), "can": self.bridge.report()}

    def scene(self, selected=None, theme="day"):
        with self.lock:
            if not self.bridge.has("scene"):
                raise Refused(self.bridge.why("scene"), 409)
            d = self.docs
            return self.bridge.scene(d["city"], d["preferences"], d["listings"], self.shortlist(), d["commutes"], self.footprints, selected or None, theme, self.now())

    def shapes(self):
        """The rest of the city as local outlines, when the search has them. The map draws a plain floor otherwise."""
        return {"ground": self._load("ground", None), "surroundings": self._load("surroundings", None)}

    # ---- changing ---------------------------------------------------------------

    @staticmethod
    def _require(kind, doc):
        problems = check(kind, doc)
        if problems:
            raise Refused("Some answers need another look.", 422, problems)

    def decide(self, id_, change):
        with self.lock:
            self.listing(id_)
            mark = {"interest": "none", "note": None, **self.decisions.get(id_, {}), **change}
            if set(mark) != {"interest", "note"} or mark["interest"] not in INTEREST or not isinstance(mark["note"], (str, type(None))):
                raise Refused("A mark has an interest and a note, and nothing else.")
            mark["note"] = (mark["note"] or "").strip()[:2000] or None
            self._keep(decisions={**self.decisions, id_: mark})

    def set_preferences(self, new):
        with self.lock:
            old = self.docs["preferences"]
            if new.get("id") != old["id"] or new.get("city_id") != old["city_id"]:
                raise Refused("These answers belong to another search.", 409)
            new = {**new, "updated_at": self.now().isoformat()}
            self._require("preferences", new)
            hoods, modes = {n["id"] for n in self.docs["city"]["neighborhoods"]}, set(self.docs["city"]["travel_modes"])
            if not set(sum(new["areas"].values(), [])) <= hoods or any(not set(g["allowed_modes"]) <= modes for g in new["destinations"]):
                raise Refused("The answers name an area or a way to travel this city does not have.", 422)
            self._keep(preferences=new, **self._follow_places(old, new))

    def _follow_places(self, old, new):
        """Trips to a place that moved or left the preferences no longer answer the question. They are set aside, and come back if the place does.
        Returns the files that change."""
        was, places = ({g["id"]: g["location"] for g in p["destinations"]} for p in (old, new))
        if was == places:
            return {}
        aside, back = self._load("set-aside", []), []
        lost = [id_ for id_, at in was.items() if places.get(id_) != at]
        for id_ in lost:
            held = {"destination_id": id_, "location": was[id_], "commutes": [c for c in self.docs["commutes"] if c["destination_id"] == id_],
                    "trips": [t for t in self.saved_trips if t["destination_id"] == id_]}
            if held["commutes"] or held["trips"]:
                aside.append(held)
        commutes, trips = ([x for x in found if x["destination_id"] not in lost] for found in (self.docs["commutes"], self.saved_trips))
        for held in aside:
            if held["destination_id"] not in {x["destination_id"] for x in back} and held["location"] == places.get(held["destination_id"]) and was.get(held["destination_id"]) != held["location"]:
                back.append(held)
        if not lost and not back:
            return {}
        for held in back:
            commutes, trips = commutes + held["commutes"], trips + held["trips"]
        return {"set_aside": [x for x in aside if not any(x is y for y in back)], "trips": trips, "commutes": commutes}

    def _file(self, doc, act, folder=None):
        """Hands a chosen file's text to act(path). It is kept under imports/ only when folder says so and act accepts it."""
        name = Path(doc["name"].replace("\\", "/")).name
        suffix = Path(name).suffix.lower()
        if suffix not in (".csv", ".json"):
            raise Refused("Choose a .csv or .json file.")
        with tempfile.TemporaryDirectory(dir=self.folder, prefix=".reading-") as scratch:
            path = Path(scratch) / (re.sub(r"[^\w .()-]", "_", name)[-100:].lstrip(".") or f"file{suffix}")       # its own name, since messages quote it
            path.write_text(doc["text"], encoding="utf-8")
            with explained():
                found = act(path)
            if folder:
                keep = self.folder / "imports"
                keep.mkdir(exist_ok=True)
                stem, n = f"{self.now():%Y%m%d-%H%M%S}-{folder}", 1
                while (keep / f"{stem}-{n}{suffix}").exists():
                    n += 1
                os.replace(path, keep / f"{stem}-{n}{suffix}")
        return found

    def add_homes(self, doc):
        """Homes typed in or read from a file the person exported. Everything keeps its source and date. A preview saves nothing."""
        with self.lock:
            if not self.bridge.has("import"):
                raise Refused(self.bridge.why("import"), 409)
            d, preview, mapping = self.docs, doc.get("preview", False), doc.get("mapping") or {}
            if set(doc) == {"home"} and isinstance(doc["home"], dict):
                with explained():
                    found = self.bridge.typed(doc["home"], d["city"], d["sources"], d["listings"], self.now())
            elif {"name", "text", "exported_at"} <= set(doc) <= {"name", "text", "exported_at", "mapping", "preview"} and all(isinstance(doc[k], str) for k in ("name", "text", "exported_at")) \
                    and isinstance(preview, bool) and isinstance(mapping, dict) and all(isinstance(v, (str, type(None))) for v in mapping.values()):
                def act(path):
                    # The columns come first: a wrong or missing date must not hide them.
                    columns = self.bridge.columns(path, mapping) if preview else None
                    return {**self.bridge.export(path, doc["exported_at"], d["city"], d["sources"], d["listings"], self.now(), mapping), "columns": columns}
                found = self._file(doc, act, None if preview else "homes")
            else:
                raise Refused("Send one home, or one file with the day it was exported.")
            before = {l["id"] for l in d["listings"]}
            added = [l["id"] for l in found["listings"] if l["id"] not in before]
            if preview:
                columns, fields = found["columns"]
                return {"read": found["read"], "new": len(added), "known": max(0, found["read"] - found["left_out"] - len(added)), "skipped": found["skipped"], "columns": columns, "fields": fields}
            self._keep(listings=found["listings"], sources=found["sources"], changes=[*found["changes"], *d["changes"]][:200])
            return {"added": added, "read": found["read"], "skipped": found["skipped"]}

    def add_trips(self, doc):
        """Trips the person looked up: one from the form, or a file of them. Nothing here works out a route."""
        with self.lock:
            if not self.bridge.has("lookups"):
                raise Refused(self.bridge.why("lookups"), 409)
            d, now = self.docs, self.now()
            if set(doc) == {"trip"} and isinstance(doc["trip"], dict):
                with explained():
                    new, skipped = [self.bridge.typed_trip(doc["trip"], d["city"], d["preferences"], d["listings"], now)], []
            elif set(doc) == {"name", "text"} and all(isinstance(v, str) for v in doc.values()):
                new, skipped = self._file(doc, lambda path: self.bridge.trip_file(path, d["city"], d["preferences"], d["listings"], now), "trips")
            else:
                raise Refused("Send one trip, or one file of trips.")
            if new:
                trips, commutes = self.bridge.add_trips(self.saved_trips, d["commutes"], new, d["city"], d["preferences"], now)
                self._keep(trips=trips, commutes=commutes)
            return {"added": [{k: t[k] for k in ("building_id", "destination_id", "option_id")} for t in new], "read": len(new), "skipped": skipped}

    def remove_trip(self, doc):
        which = ("building_id", "destination_id", "option_id")
        with self.lock:
            if set(doc) != set(which) or not all(isinstance(v, str) for v in doc.values()):
                raise Refused("Name the building, the destination and the trip.")
            if not self.bridge.has("lookups"):
                raise Refused(self.bridge.why("lookups"), 409)
            d = self.docs
            with explained():
                trips, commutes = self.bridge.remove_trip(self.saved_trips, d["commutes"], [doc[k] for k in which], d["city"], d["preferences"], self.now())
            self._keep(trips=trips, commutes=commutes)

    def settle(self, doc):
        """The person's own answer for one fact about one home. What sources said stays exactly as it was."""
        with self.lock:
            if not self.bridge.has("answers"):
                raise Refused(self.bridge.why("answers"), 409)
            if not {"listing_id", "field", "value", "basis", "learned_on"} <= set(doc) <= {"listing_id", "field", "value", "basis", "learned_on", "note"} \
                    or not all(isinstance(doc[k], str) for k in ("listing_id", "field", "basis", "learned_on")) or not isinstance(doc["value"], (str, int, float)) or not isinstance(doc.get("note"), (str, type(None))):
                raise Refused("Give the home, the fact, your answer, how you know and the day you learned it.")
            with explained():
                new = self.bridge.settle(self.listing(doc["listing_id"]), doc, self.docs["city"], self.now())
            self._keep(resolutions=self.bridge.parts["answers"].keep_answer(self.docs["resolutions"], new))

    def unsettle(self, doc):
        with self.lock:
            if set(doc) != {"listing_id", "field"} or not all(isinstance(v, str) for v in doc.values()):
                raise Refused("Name the home and the fact.")
            if not self.bridge.has("answers"):
                raise Refused(self.bridge.why("answers"), 409)
            with explained():
                left = self.bridge.parts["answers"].remove_answer(self.docs["resolutions"], doc["listing_id"], doc["field"])
            self._keep(resolutions=left)

    @staticmethod
    def _answer_counts(disputes):
        mine = [f["answer"] for fields in disputes.values() for f in fields.values() if f["answer"]]
        return {"settled_by_you": sum(a["active"] for a in mine), "your_answers_open_again": sum(not a["active"] for a in mine)} if mine else {}

    def summary(self):
        """Counts only: no name, address, price or place, so it can be shown or pasted anywhere."""
        with self.lock:
            state, count = self.state(), lambda found: {k: sum(1 for x in found if x == k) for k in dict.fromkeys(found)}
            entries = (state["shortlist"] or {"entries": []})["entries"]
            trips = [t for goals in state["trips"].values() for t in goals.values()]
            return {"homes": len(state["listings"]), "buildings": len({l["building"]["id"] for l in state["listings"]}), "status": count([l["status"] for l in state["listings"]]),
                    "verdicts": count([e["verdict"] for e in entries]), "over_a_rent_limit_but_kept": sum(bool(e.get("over_limits")) for e in entries),
                    "provisional_from_saved_files": len(state["provisional"]), "fits_that_are_provisional": sum(e["verdict"] == "fit" and e["listing_id"] in state["provisional"] for e in entries),
                    "places_without_a_time_limit": sum(g["max_typical_minutes"] is None and g["max_worst_case_minutes"] is None for g in state["preferences"]["destinations"]), "open_questions": count([g["key"].split(":")[0] for e in entries if e["verdict"] == "check" for g in e["gates"] if g["result"] is None]),
                    "ruled_out_by": count([g["key"].split(":")[0] for e in entries for g in e["gates"] if g["result"] is False]),
                    "not_seen_lately": sum(f["stale"] for f in state["freshness"].values()), "conflicts": sum(bool(l["conflicts"]) for l in state["listings"]),
                    **self._answer_counts(state["disputes"]),
                    "without_location": sum(l["building"]["location"] is None for l in state["listings"]),
                    "trips": {"needed": len(trips), "measured": sum(t["best"] is not None for t in trips), "looked_up": len(self.saved_trips)}, "drafts": len(state["drafts"])}

    def add_draft(self, listing_id, kind, follows=None):
        with self.lock:
            prefs = self.docs["preferences"]
            if not prefs["contact"]["drafts_enabled"]:
                raise Refused("Message drafts are off. Turn them on under Preferences first.", 403)
            if not self.bridge.has("draft"):
                raise Refused(self.bridge.why("draft"), 409)
            before = next((x for x in self.docs["drafts"] if x["id"] == follows), None) if follows else None
            with explained():
                doc = self.bridge.draft(self.docs["city"], kind, prefs, self.listing(listing_id), self.now(), before, self.docs["resolutions"])
            taken = {x["id"] for x in self.docs["drafts"]}
            if doc["id"] in taken:
                doc["id"] = next(i for n in range(2, len(taken) + 3) if (i := f"{doc['id']}-{n}") not in taken)
            self._require("draft", doc)
            self._keep(drafts=[doc, *self.docs["drafts"]])
            return doc

    def edit_draft(self, id_, change):
        with self.lock:
            old = next((x for x in self.docs["drafts"] if x["id"] == id_), None)
            if not old:
                raise Refused("That draft is gone.", 404)
            if set(change) - {"subject", "body", "status"}:
                raise Refused("Only the subject, the text and the status can be changed.")
            if old["status"] == "sent_by_user" and set(change) & {"subject", "body"}:
                raise Refused("You marked this as sent, so its text stays as it was.", 409)
            new = {**old, **{k: v for k, v in change.items() if k != "status"}}
            if change.get("status", old["status"]) != old["status"]:
                home = next((l for l in self.docs["listings"] if l["id"] == old["listing_id"]), None)
                with explained():
                    new = self.bridge.move_draft(new, change["status"], home, self.docs["preferences"], self.docs["city"], self.now())
            self._require("draft", new)
            self._keep(drafts=[new if x["id"] == id_ else x for x in self.docs["drafts"]])

    def reset(self):
        """Back to the untouched sample. Never offered for a real search."""
        with self.lock:
            if not self.sample:
                raise Refused("Only the sample can be reset.", 409)
            copy_sample(self.folder)
            self.__init__(self.folder, self.bridge)
