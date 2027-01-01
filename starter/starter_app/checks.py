"""What this computer has, and what each setup level still needs. The result is a setup-report document."""
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from aptsearch.contracts import check_bundle, read, require

ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLE = ROOT / "starter" / "sample"


def city_packs(workspace):
    """Real cities only; the synthetic ones are for trying things out."""
    found = {}
    for place in (ROOT / "cities", Path(workspace) / "cities"):
        for path in sorted(place.glob("*/city.json")):
            try:
                city = read(path)
                if not city["synthetic"]:
                    found[city["id"]] = (path.parent, city)
            except (ValueError, KeyError, OSError):
                continue
    return found


def writable(folder):
    here = Path(folder)
    while not here.exists():
        here = here.parent
    return os.access(here, os.W_OK)


def report(bridge, workspace, search=None, level="barebones"):
    checks = []

    def add(id_, needed_for, ok, yes, no, fix):
        checks.append({"id": id_, "needed_for": needed_for, "ok": ok, "message": yes if ok else no, "fix": None if ok else fix})

    add("python", "barebones", sys.version_info >= (3, 11), f"Python {platform.python_version()} is new enough.", f"Python {platform.python_version()} is too old.", "Install Python 3.11 or newer from python.org.")
    bad = check_bundle(SAMPLE)
    add("sample", "barebones", not bad, "The sample city is complete.", f"The sample city has {len(bad)} problem(s). The first: {bad[0] if bad else ''}", "Run python3 starter/sample/build.py")
    add("workspace", "barebones", writable(workspace), f"Your marks and answers are kept in {workspace}", f"{workspace} cannot be written to.", "Pick another folder with --workspace FOLDER")
    for name, label in (("shortlist", "Ranking"), ("preferences", "Saving preferences"), ("draft", "Writing message drafts"), ("scene", "Building the map")):
        add(name, "barebones", bridge.has(name), f"{label} works.", f"{label} is not available. {bridge.why(name)}", "Use a complete copy of this project.")
    add("map", "barebones", bridge.has("map"), "The 3D view is included.", f"The 3D view is not available. {bridge.why('map')}", "Use a complete copy of this project. Everything else works without it.")

    packs = city_packs(workspace)
    add("city-pack", "full", bool(packs), f"City pack found: {', '.join(c['name'] for _, c in packs.values())}.", "No pack for a real city yet.", "Create workspace/cities/CITY-ID/city.json. The README lists what goes in it.")
    own = search is not None and not search.sample
    add("own-search", "full", own, "Your own search is open.", "The sample is open, not your own search.", "Begin one with: python3 starter/start.py --new NAME --city ID --most AMOUNT")
    data = {d["kind"] for folder, c in packs.values() for d in c["datasets"] if d["path"] and (folder / d["path"]).exists()}
    add("streets-and-timetables", "full", {"street_graph", "timetable"} <= data, "Street and timetable data are in place.", "No street or timetable data for a real city.",
        "Nothing here reads them yet, so you can leave this and enter trips yourself. They are for working routes out later, listed under datasets in city.json.")
    add("measured-trips", "full", bool(own and search.docs["commutes"]), "This search has measured trips.", "No trips have been measured for a search of your own.", "Look a trip up and enter it under Trips on a home's page, or add a file of them with --search NAME --add-trips FILE.csv. starter/README.md shows the columns.")
    ready = lambda *levels: all(c["ok"] is True for c in checks if c["needed_for"] in levels)
    return require("setup-report", {"schema_version": "1.0", "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "requested_level": level,
                                    "ready": {"barebones": ready("barebones"), "full": ready("barebones", "full")}, "checks": checks})


def lines(doc):
    """The report as plain text for the terminal."""
    out = []
    for level, title in (("barebones", "To try it with the sample city"), ("full", "To run your own search")):
        out.append(f"{title}: {'ready' if doc['ready'][level] else 'not ready'}")
        for c in doc["checks"]:
            if c["needed_for"] == level:
                out.append(f"  [{'ok' if c['ok'] else '--'}] {c['message']}")
                if c["fix"]:
                    out.append(f"       {c['fix']}")
    return out
