"""The one place that calls core/ and knows where the renderer lives.

Each part is looked for once. A part that is missing is reported with a reason, and the page says so instead of guessing.
"""
import importlib
from pathlib import Path

from aptsearch import rules
from aptsearch.ports import FetchContext, SourceError

ROOT = Path(__file__).resolve().parent.parent.parent
MAP_MODULE = ROOT / "visualization" / "src" / "index.js"
NEEDS = {  # what the app can do: (core module, name in it, how to call it to the person)
    "shortlist": ("shortlist", "Shortlist", "Ranking"),
    "trips": ("commute", "judge", "Judging trips"),
    "preferences": ("interview", "script_for", "The interview"),
    "draft": ("drafts", "Drafts", "Writing drafts"),
    "import": ("ingest", "ExportFile", "Adding homes"),
    "merge": ("listings", "Listings", "Adding homes"),
    "answers": ("resolutions", "settle", "Settling a fact"),
    "lookups": ("trips", "add_trips", "Adding trips"),
    "scene": ("scene", "Scenes", "Building the map"),
}


class Bridge:
    def __init__(self):
        self.parts, self.missing = {}, {}
        for part, (module, name, label) in NEEDS.items():
            try:
                self.parts[part] = importlib.import_module(f"core.{module}")
                getattr(self.parts[part], name)
            except (ImportError, AttributeError, SyntaxError) as exc:
                self.parts.pop(part, None)
                self.missing[part] = f"{label} needs core/{module}.py, which could not be loaded ({type(exc).__name__})."
        if not MAP_MODULE.exists():
            self.missing["map"] = "visualization/src/index.js is not in this copy of the project."
        if "merge" in self.missing:
            self.missing["import"] = self.missing["merge"]

    def has(self, part):
        return part not in self.missing

    def why(self, part):
        return self.missing.get(part, "")

    def report(self):
        return {p: {"ok": self.has(p), "why": self.why(p)} for p in ("shortlist", "trips", "lookups", "answers", "preferences", "draft", "import", "scene", "map")}

    # ---- calls ------------------------------------------------------------------

    def interview(self, city):
        return self.parts["preferences"].script_for(city) if self.has("preferences") else None

    def first_preferences(self, city, most, id_, now, over_limit=None):
        if not self.has("preferences"):
            raise ValueError(self.why("preferences"))
        core = self.parts["preferences"]
        return core.to_preferences(core.script_for(city), {"budget": {"hard-max": most, **({"over-limit": over_limit} if over_limit else {})}}, city, now, id=id_)

    def shortlist(self, city, preferences, listings, commutes, decisions, changes, now, sources=(), resolutions=()):
        return self.parts["shortlist"].Shortlist(sources=sources).shortlist(city, preferences, listings, commutes, decisions, now, changes, resolutions)

    def trip(self, commute, goal, preferences, building, day):
        """The answer for one home and one place, plus the shared rules' answer for every way on its own."""
        told = self.parts["trips"].judge(commute, goal, preferences, building, day)
        return {"answer": told["answer"], "best": told["option"] and told["option"]["id"], "note": told["note"], "not_measured": told["not_measured"],
                "judged": {o["id"]: rules.option_ok(o, goal, day) for o in (commute or {}).get("options", [])}}

    def travel_day(self, preferences, today):
        return self.parts["shortlist"].travel_day(preferences, today)

    def scene(self, city, preferences, listings, shortlist, commutes, footprints, selected, theme, now):
        return self.parts["scene"].Scenes(preferences, theme=theme).build(city, listings, shortlist, commutes, footprints, selected, now)

    # ---- drafts -----------------------------------------------------------------

    def draft(self, city, kind, preferences, listing, now, follows, resolutions=()):
        return self.parts["draft"].Drafts(city).write(kind, preferences, listing, now, follows, resolutions=resolutions)

    def move_draft(self, draft, status, listing, preferences, city, now):
        """Core decides what each step needs. Two steps back are the starter's own: undoing 'sent' and restoring a discarded draft."""
        drafts = self.parts["draft"]
        if status == "sent_by_user":
            return drafts.mark_sent(draft, preferences, city, now)
        if draft["status"] == "sent_by_user" and status == "draft":
            return {**draft, "status": "draft", "marked_sent_at": None, "follow_up_on": None}
        if status == "ready":
            return drafts.mark_ready(draft, listing)
        if status == "discarded":
            return drafts.discard(draft)
        return {**draft, "status": status}

    def due(self, drafts, listings, preferences, city, now):
        return [d["id"] for d in self.parts["draft"].due_follow_ups(drafts, listings, preferences, city, now)] if self.has("draft") else []

    # ---- where facts come from, and how old they are --------------------------------

    def facts(self, listings, sources):
        return {l["id"]: self.parts["merge"].field_provenance(l, sources) for l in listings} if self.has("merge") else {}

    def freshness(self, listings, now):
        return {l["id"]: self.parts["merge"].freshness(l, now) for l in listings} if self.has("merge") else {}

    def provisional(self, listings, now):
        found = {l["id"]: self.parts["merge"].provisional(l, now) for l in listings} if self.has("merge") else {}
        return {id_: p for id_, p in found.items() if p}

    # ---- the person's own answers to what sources leave open ---------------------------

    def disputes(self, listings, sources, resolutions, city, now):
        """{listing: {field: {"problem", "said", "answer"}}} for lease length and size: what each source says now, and the person's answer if any."""
        if not self.has("answers"):
            return {}
        own, names, unit = self.parts["answers"], {s["id"]: s["name"] for s in sources}, city["area_unit"]

        def name(id_):
            return names.get(id_, id_ or "this system")
        out = {}
        for l in listings:
            mine, out[l["id"]] = own.answers(l, resolutions, city, now), {}
            for field in own.FIELDS:
                answer = mine.get(field)
                out[l["id"]][field] = {
                    "problem": self.parts["merge"].stated(l, field, now)["problem"],
                    "said": [{"source": name(o["source_id"]), "text": own.say(field, value, words, unit), "observed_at": o["observed_at"]} for o, value, words in own.latest_statements(l, field)],
                    "answer": answer and {**{k: answer["resolution"][k] for k in ("value", "basis", "learned_on", "decided_at", "note")}, "active": answer["active"], "reason": answer["reason"],
                                          "says": own.say(field, answer["resolution"]["value"], None, unit), "text": own.explain(answer, unit, name)}}
        return out

    def settle(self, listing, doc, city, now):
        return self.parts["answers"].settle(listing, doc["field"], doc["value"], doc["basis"], doc["learned_on"], city, now, doc.get("note"))

    # ---- trips the person looked up ---------------------------------------------------

    def trip_age(self, looked_up_on, city, now):
        return self.parts["lookups"].trip_freshness(looked_up_on, now, city)

    def typed_trip(self, trip, city, preferences, listings, now):
        return self.parts["lookups"].read_trip(trip, city, preferences, listings, now)

    def trip_file(self, path, city, preferences, listings, now):
        try:
            return self.parts["lookups"].read_trip_file(path, city, preferences, listings, now)
        except SourceError as exc:
            raise ValueError(str(exc)) from exc

    def add_trips(self, saved, commutes, new, city, preferences, now):
        return self.parts["lookups"].add_trips(saved, commutes, new, city, preferences, now)

    def remove_trip(self, saved, commutes, which, city, preferences, now):
        return self.parts["lookups"].remove_trip(saved, commutes, *which, city, preferences, now)

    # ---- adding homes -------------------------------------------------------------

    def typed(self, home, city, sources, listings, now):
        source = self._own_source(sources, city, "added-by-hand", "Added by hand", "manual_entry")
        return self._merge(self.parts["import"].manual_entry(home, source, city, now), source, city, sources, listings, now)

    def columns(self, path, mapping):
        """(columns of the file and what each is read as, every field a column may be read as)"""
        try:
            return self.parts["import"].column_fields(path, mapping), list(self.parts["import"].FIELDS)
        except SourceError as exc:
            raise ValueError(str(exc)) from exc

    def export(self, path, exported_at, city, sources, listings, now, mapping=None):
        source = self._own_source(sources, city, "my-exports", "Files you exported", "user_export")
        try:
            result = self.parts["import"].ExportFile(source, exported_at, mapping).fetch(FetchContext(now=now, city=city, env={}, files=[path]))
        except SourceError as exc:
            raise ValueError(str(exc)) from exc
        return self._merge(result, source, city, sources, listings, now)

    def _own_source(self, sources, city, id_, name, method):
        return next((s for s in sources if s["id"] == id_), None) or self.parts["import"].user_source(id_, name, city, method)

    def _merge(self, result, source, city, sources, listings, now):
        merged, changes = self.parts["merge"].Listings(city, sources).merge(listings, result, source, now)
        return {"left_out": sum(c["type"] == "note" for c in changes), "listings": merged, "changes": changes, "sources": sources if source in sources else [*sources, source], "read": len(result.records),
                "skipped": result.skipped + [c["text"] for c in changes if c["type"] == "note"]}
