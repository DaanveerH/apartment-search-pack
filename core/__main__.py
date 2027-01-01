"""python3 -m core demo            the whole flow on invented data; saves nothing unless --out is given
python3 -m core check-file FILE   what an export would give, and every cell that could not be read
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from aptsearch import contracts
from aptsearch.ports import FetchContext, SourceError

from . import (Drafts, ExportFile, Listings, LookedUpTrips, Scenes, Shortlist, check_source, due_follow_ups, mark_sent, script_for, to_preferences, user_source)

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "fixtures"
HARBOR = HERE.parent / "examples" / "harbor-city" / "city.json"


def demo(out=None, say=print):
    """Runs every step on the sample files and returns the documents, keyed by bundle file name."""
    city = contracts.read(HARBOR)
    now = datetime.fromisoformat("2030-01-10T09:00:00-02:00")
    source = user_source("my-export", "Homes I saved", city)
    pipeline = Listings(city, [source])
    listings, changes, health = check_source(pipeline, [], ExportFile(source), FetchContext(now, city, {}, files=[SAMPLE / "saved-homes.csv"]))
    say(f"Import: {health['message']}")
    for line in health["skipped"]:
        say(f"  {line}")
    later = datetime.fromisoformat("2030-01-11T09:00:00-02:00")
    listings, more, _ = check_source(pipeline, listings, ExportFile(source), FetchContext(later, city, {}, files=[SAMPLE / "saved-homes-later.csv"]))
    changes = more + changes
    before = listings
    listings, _, health = check_source(pipeline, listings, ExportFile(source), FetchContext(later, city, {}, files=[SAMPLE / "missing.csv"]), health)
    say(f"A check that failed: {health['message']} Listings unchanged: {listings == before}.")

    script = script_for(city)
    preferences = to_preferences(script, contracts.read(SAMPLE / "answers.json"), city, now, "sample-search")
    say("Filled in without an answer:")
    for a in preferences["assumptions"]:
        say(f"  {a['field']}: {a['note']}")
    trips = LookedUpTrips(contracts.read(SAMPLE / "trips.json"), now)
    buildings = {l["building"]["id"]: l["building"] for l in listings}
    commutes = [c for b in buildings.values() for d in preferences["destinations"] if (c := trips.compare(city, b, d))]
    decisions = {"1-pier-st-12c": {"interest": "favorite", "note": None}}
    shortlist = Shortlist().shortlist(city, preferences, listings, commutes, decisions, later, changes)
    say("Shortlist:")
    for e in shortlist["entries"]:
        say(f"  {e['rank']}. {e['listing_id']}: {e['verdict']}, {e['score']} of 100")
        for g in e["gates"]:
            if g["result"] is not True:
                say(f"       {'no' if g['result'] is False else 'open'}  {g['key']}: {g['note']}")
    home = next(l for l in listings if l["id"] == "1-pier-st-12c")
    writer = Drafts(city)
    first = mark_sent(writer.write("tour_request", preferences, home, later, times=["Saturday morning"]), preferences, city, later)
    monday = datetime.fromisoformat("2030-01-14T09:00:00-02:00")
    drafts = [first] + [writer.write("follow_up", preferences, home, monday, follows=d) for d in due_follow_ups([first], listings, preferences, city, monday)]
    for d in drafts:
        say(f"\nDraft ({d['kind']}, nothing is sent):\n{d['body']}")
    scene = Scenes(preferences).build(city, listings, shortlist, commutes, contracts.read(SAMPLE / "footprints.json"), "1-pier-st", later)
    docs = {"city": city, "sources": [source], "listings": listings, "interview": script, "preferences": preferences, "commutes": commutes,
            "shortlist": shortlist, "drafts": drafts, "map-scene": scene}
    if out:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
        for name, doc in docs.items():
            (out / f"{name}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        say(f"\nSaved to {out}")
    return docs


def check_file(path, city_path, exported_at, say=print):
    city = contracts.require("city", contracts.read(city_path))
    source = user_source("my-export", "Homes I saved", city)
    try:
        result = ExportFile(source, exported_at).fetch(FetchContext(datetime.now().astimezone(), city, {}, files=[Path(path)]))
    except SourceError as exc:
        say(str(exc))
        return 1
    say(result.note)
    for line in result.skipped:
        say(f"  {line}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m core", description="Offline apartment search core.")
    commands = parser.add_subparsers(dest="command", required=True)
    d = commands.add_parser("demo", help="run the whole flow on invented data")
    d.add_argument("--out", help="a new folder to save the documents in")
    c = commands.add_parser("check-file", help="show what an exported file would give")
    c.add_argument("file")
    c.add_argument("--city", required=True, help="path to a city.json")
    c.add_argument("--exported-at", help="when the file was exported, such as 2030-01-09")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            demo(args.out)
            return 0
        return check_file(args.file, args.city, args.exported_at)
    except (OSError, ValueError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
