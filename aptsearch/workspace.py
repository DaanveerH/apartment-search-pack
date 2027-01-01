"""The person's own data: preferences, saved listings, drafts and local city data. Never part of the repository."""
import os
from pathlib import Path

FOLDERS = ("cities", "imports", "drafts")


def open_workspace(path=None):
    """Create the folder if needed and return it. It ignores itself, so Git never picks it up."""
    root = Path(path or os.environ.get("APTSEARCH_WORKSPACE") or Path(__file__).resolve().parent.parent / "workspace")
    root.mkdir(parents=True, exist_ok=True)
    guard = root / ".gitignore"
    if not guard.exists():
        guard.write_text("*\n", encoding="utf-8")
    for name in FOLDERS:
        (root / name).mkdir(exist_ok=True)
    return root


def city_folder(city_id, workspace=None):
    """A private city pack in the workspace wins over the one shipped in cities/."""
    places = [Path(workspace) / "cities"] if workspace else []
    places.append(Path(__file__).resolve().parent.parent / "cities")
    for place in places:
        if (place / city_id / "city.json").exists():
            return place / city_id
    raise FileNotFoundError(f"No city pack called {city_id!r}")
