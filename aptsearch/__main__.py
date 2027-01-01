"""python3 -m aptsearch validate FOLDER...   Checks folders of contract files."""
import argparse
import sys

from aptsearch.contracts import check_bundle


def main(argv=None):
    parser = argparse.ArgumentParser(prog="aptsearch", description="Check contract files.")
    parser.add_argument("command", choices=["validate"])
    parser.add_argument("folders", nargs="+")
    args = parser.parse_args(argv)
    failed = False
    for folder in args.folders:
        problems = check_bundle(folder)
        failed = failed or bool(problems)
        print(f"{folder}: " + ("valid" if not problems else f"{len(problems)} problem(s)"))
        for p in problems:
            print(f"  {p}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
