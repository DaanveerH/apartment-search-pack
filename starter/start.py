#!/usr/bin/env python3
"""Start the apartment search on this computer.

    python3 starter/start.py                    open the sample city in your browser
    python3 starter/start.py --check            say what is ready and what is missing, then stop
    python3 starter/start.py --new NAME --city ID --most 3000     begin your own search
    python3 starter/start.py --search NAME      open it again
    python3 starter/start.py --search NAME --add-homes FILE --exported-at DATE --add-trips FILE     read files, print counts, then stop
    python3 starter/start.py --search NAME --summary      print counts only, then stop
"""
import sys

if sys.version_info < (3, 11):
    sys.exit("This needs Python 3.11 or newer, and this is Python %d.%d. Newer versions are at https://www.python.org/downloads/" % sys.version_info[:2])

import argparse
import os
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parent), str(HERE)]

try:
    from aptsearch.workspace import open_workspace
    from starter_app import checks
    from starter_app.bridge import Bridge
    from starter_app.search import Refused, Search, copy_sample, new_search, own_folder
    from starter_app.server import Server
except ModuleNotFoundError as exc:
    sys.exit(f"Part of the project is missing ({exc.name}). Keep the starter folder inside a complete copy of apartment-search-system.")

PORTS = range(4750, 4760)


def parse(argv):
    p = argparse.ArgumentParser(description="Apartment search on this computer. Opens a sample city unless you name your own search.")
    p.add_argument("--search", metavar="NAME", help="open your own search from workspace/searches/NAME")
    p.add_argument("--new", metavar="NAME", help="begin a search of your own; needs --city and --most")
    p.add_argument("--city", metavar="ID", help="with --new: a city pack in workspace/cities/ or cities/")
    p.add_argument("--most", metavar="AMOUNT", help="with --new: the most you would pay a month. You can change it later")
    p.add_argument("--add-homes", metavar="FILE", type=Path, help="with --search or --new: read homes from a .csv or .json file you exported")
    p.add_argument("--exported-at", metavar="DATE", default="", help="with --add-homes: the day the file was exported, unless every row has its own date")
    p.add_argument("--column", metavar="HEADING=FIELD", action="append", default=[], help="with --add-homes: read a column as this field, or ignore it when FIELD is empty")
    p.add_argument("--add-trips", metavar="FILE", type=Path, help="with --search or --new: read trips you looked up from a .csv or .json file")
    p.add_argument("--summary", action="store_true", help="with --search or --new: print counts only, with no names, places or prices")
    p.add_argument("--rule-out-over-limit", action="store_true", help="with --new: leave out homes above --most. Otherwise they stay and are marked. You can change it later")
    p.add_argument("--workspace", metavar="FOLDER", type=Path, help="where your data is kept (default: workspace/ in this project, or APTSEARCH_WORKSPACE)")
    p.add_argument("--port", type=int, help=f"default: the first free one from {PORTS[0]}")
    p.add_argument("--no-open", action="store_true", help="do not open the browser")
    p.add_argument("--check", action="store_true", help="report what is ready, then stop")
    p.add_argument("--fresh", action="store_true", help="put the sample back to how it came")
    args = p.parse_args(argv)
    if args.new and not (args.city and args.most):
        p.error("--new needs --city and --most")
    if args.rule_out_over_limit and not args.new:
        p.error("--rule-out-over-limit goes with --new. For a search you already have, use the Preferences page")
    if args.new and (args.search or args.check):
        p.error("--new does not go with --search or --check")
    args.stop_after = bool(args.add_homes or args.add_trips or args.summary)
    if args.stop_after and (args.check or not (args.search or args.new)):
        p.error("--add-homes, --add-trips and --summary need --search or --new")
    if any("=" not in c for c in args.column):
        p.error("--column looks like: --column \"Asking price=rent.gross\"")
    return args


def listen(search, setup, port):
    for n in [port] if port is not None else PORTS:
        try:
            return Server(search, setup, n)
        except OSError:
            continue
    sys.exit(f"Port {port} is in use. Leave out --port to pick a free one." if port is not None else f"Ports {PORTS[0]} to {PORTS[-1]} are all in use. Name another with --port.")


def read_files(search, args):
    """Adds the files named on the command line. Prints how many rows could not be read; the rows themselves may be private."""
    def text(path):
        try:
            return {"name": path.name, "text": path.read_text(encoding="utf-8-sig")}
        except (OSError, UnicodeDecodeError):
            raise Refused(f"{path.name} could not be read as text.") from None
    if args.add_homes:
        mapping = {h.strip(): f.strip() or None for h, _, f in (c.rpartition("=") for c in args.column)}
        done = search.add_homes({**text(args.add_homes), "exported_at": args.exported_at, "mapping": mapping})
        print(f"Homes: {done['read']} read, {len(done['added'])} new, {len(done['skipped'])} thing(s) to look at.")
    if args.add_trips:
        done = search.add_trips(text(args.add_trips))
        print(f"Trips: {done['read']} read, {len(done['skipped'])} thing(s) to look at.")


def say_summary(counts):
    if counts["provisional_from_saved_files"]:
        print(f"Provisional: {counts['provisional_from_saved_files']} of {counts['homes']} homes are known only from files you saved. Nothing has checked them since.")
    for name, value in counts.items():
        words = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in value.items()) or "none" if isinstance(value, dict) else value
        print(f"  {name.replace('_', ' ')}: {words}")


def main(argv=None):
    args = parse(argv)
    bridge = Bridge()
    root = Path(args.workspace or os.environ.get("APTSEARCH_WORKSPACE") or HERE.parent / "workspace").resolve()
    try:
        if args.check:      # reads only: a check never creates the workspace
            search = Search(own_folder(root, args.search), bridge) if args.search else None
            report = checks.report(bridge, root, search, "full" if args.search else "barebones")
            print("\n".join(checks.lines(report)))
            return 0 if report["ready"][report["requested_level"]] else 1
        open_workspace(root)
        if args.new:
            folder = new_search(root, args.new, args.city, args.most, bridge, "rule_out" if args.rule_out_over_limit else None)
            print(f"Your search is kept in {folder}")
        elif args.search:
            folder = own_folder(root, args.search)
        else:
            folder = root / "sample-search"
            if args.fresh or not (folder / "city.json").exists():
                copy_sample(folder)
        search = Search(folder, bridge)
        if args.stop_after:
            read_files(search, args)
            say_summary(search.summary())
            return 0
    except Refused as exc:
        print(exc, *(f"  {p}" for p in exc.problems), sep="\n", file=sys.stderr)
        if not (args.search or args.new or args.check):
            print("Put the sample back with: python3 starter/start.py --fresh", file=sys.stderr)
        return 1
    server = listen(search, lambda: checks.report(bridge, root, search), args.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"{search.docs['city']['name']} is open at {url}\nIt runs only on this computer. Press Ctrl+C to stop.", flush=True)
    if not args.no_open:
        webbrowser.open(url + ("#/preferences" if args.new else ""))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
