#!/usr/bin/env python3
"""Build a workspace override of this city pack with local datasets registered.

The pack in cities/ holds only metadata and source entries. Large or
non-republishable datasets are downloaded by the person into
workspace/cities/new-york-city/ and recorded here, so `path` is relative to
the workspace copy and Git never sees the files.

    python3 cities/new-york-city/local_pack.py --out workspace/cities/new-york-city
    python3 cities/new-york-city/local_pack.py --out workspace/cities/new-york-city \
        --dataset building-footprints=footprints.geojson \
        --dataset street-graph-osm=ny-new-york.osm.pbf \
        --dataset mta-subway-timetable=gtfs_subway.zip \
        --valid-until mta-subway-timetable=2027-03-31

This script never downloads anything. Put each file inside --out first.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from aptsearch.contracts import require, read  # noqa: E402


def register(out, datasets=(), valid_untils=(), pack=HERE):
    """Copy the pack into out and apply local dataset paths and timetable end dates.

    datasets and valid_untils are iterables of (dataset_id, value). Returns the
    city document written to out/city.json.
    """
    pack, out = Path(pack).resolve(), Path(out).resolve()
    if out == pack:
        raise ValueError("Choose an output folder outside cities/, such as workspace/cities/new-york-city")
    out.mkdir(parents=True, exist_ok=True)

    city_path = out / "city.json"
    if city_path.exists():
        city = read(city_path)
    else:
        city = read(pack / "city.json")
    sources_path = out / "sources.json"
    if not sources_path.exists():
        sources_path.write_text((pack / "sources.json").read_text(encoding="utf-8"), encoding="utf-8")

    known = {d["id"]: d for d in city["datasets"]}

    for dataset_id, rel in datasets:
        if dataset_id not in known:
            raise ValueError(f"Unknown dataset {dataset_id!r}. Known ids: {', '.join(sorted(known))}")
        if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError(f"Dataset path for {dataset_id!r} must be relative to {out} and stay inside it")
        target = (out / rel).resolve()
        if not target.is_file() or out not in target.parents:
            raise ValueError(f"Dataset file for {dataset_id!r} was not found inside {out}: {rel}")
        known[dataset_id]["path"] = Path(rel).as_posix()

    for dataset_id, when in valid_untils:
        if dataset_id not in known:
            raise ValueError(f"Unknown dataset {dataset_id!r}. Known ids: {', '.join(sorted(known))}")
        if known[dataset_id]["kind"] != "timetable":
            raise ValueError(f"{dataset_id!r} is not a timetable dataset")
        try:
            date.fromisoformat(when)
        except ValueError:
            raise ValueError(f"valid_until for {dataset_id!r} must be a date like 2027-03-31") from None
        known[dataset_id]["valid_until"] = when

    require("city", city)
    city_path.write_text(json.dumps(city, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return city


def pairs(items, flag):
    out = []
    for item in items:
        if "=" not in item:
            raise ValueError(f"{flag} looks like ID=VALUE, got {item!r}")
        key, _, value = item.partition("=")
        out.append((key, value))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Copy the NYC city pack into a workspace folder and register local dataset files.")
    parser.add_argument("--out", type=Path, default=Path("workspace/cities/new-york-city"), help="workspace override folder (default: workspace/cities/new-york-city)")
    parser.add_argument("--dataset", action="append", default=[], metavar="ID=PATH", help="register a local dataset file, relative to --out")
    parser.add_argument("--valid-until", action="append", default=[], metavar="ID=YYYY-MM-DD", help="set a timetable dataset's last service date")
    parser.add_argument("--list", action="store_true", help="list dataset ids and exit")
    args = parser.parse_args(argv)

    if args.list:
        city = read(HERE / "city.json")
        for d in city["datasets"]:
            print(f"{d['id']:<30} {d['kind']:<20} {d['name']}")
        return 0
    try:
        city = register(args.out, pairs(args.dataset, "--dataset"), pairs(args.valid_until, "--valid-until"))
    except ValueError as exc:
        print(f"Not written: {exc}")
        return 1
    registered = [d["id"] for d in city["datasets"] if d["path"]]
    print(f"Wrote {args.out / 'city.json'}")
    print(f"Local datasets: {', '.join(registered) if registered else 'none yet'}")
    print("Begin a search with: python3 starter/start.py --new NAME --city new-york-city --most AMOUNT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
