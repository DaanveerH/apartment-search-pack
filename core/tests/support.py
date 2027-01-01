import copy
from datetime import datetime, timedelta
from pathlib import Path

from aptsearch import contracts
from aptsearch.ports import FetchContext, FetchResult
from core import Listings, user_source
from core.text import make_id

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "core" / "fixtures"
CITY = contracts.read(ROOT / "examples" / "harbor-city" / "city.json")
NOW = datetime.fromisoformat("2030-01-10T09:00:00-02:00")
HOUR = timedelta(hours=1)


def example(city, name):
    return contracts.read(ROOT / "examples" / city / f"{name}.json")


def source(id_="tower-site", kind="official_building", complete=True, method="documented_api", interval=60):
    doc = copy.deepcopy(next(s for s in example("harbor-city", "sources") if s["id"] == "gull-tower-api"))
    doc.update(id=id_, name=id_.replace("-", " ").title(), kind=kind, requires_env=[])
    doc["access"]["method"] = method
    doc["limits"]["min_interval_minutes"] = interval
    doc["coverage"] = {"complete": complete, "building_ids": ["tower"] if complete else [], "note": None}
    return contracts.require("source", doc)


def record(src, unit="12C", at=NOW, building="tower", hint=None, key=None, url=None, **claims):
    claims = {k.replace("__", "."): v for k, v in claims.items()}
    claims = {"building.address": "1 Pier Street", "rent.gross": 3000, **({"unit": unit} if unit else {}), **claims}
    claims = {k: v for k, v in claims.items() if v is not None}
    return {"schema_version": "1.0", "building_id": building, "status_hint": hint, "contact": None,
            "observation": {"id": make_id(src["id"], unit or key or "x", f"{at:%m%d%H%M}"), "source_id": src["id"], "source_key": key,
                            "method": src["access"]["method"], "observed_at": at.isoformat(), "url": url, "claims": claims, "note": None}}


class Adapter:
    def __init__(self, src, answer):
        self.source, self.answer = src, answer

    def fetch(self, context):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def context(now=NOW, files=(), env=None, city=CITY):
    return FetchContext(now, city, env or {}, files=files)


def read(src, *records, complete=True, skipped=()):
    return FetchResult(list(records), complete, "", list(skipped))


def one(src=None, now=NOW, **claims):
    """A single active listing."""
    src = src or source()
    return Listings(CITY).merge([], read(src, record(src, at=now, **claims)), src, now)[0][0]


def export():
    return user_source("my-export", "Homes I saved", CITY)


def prefs(**changes):
    doc = copy.deepcopy(example("harbor-city", "preferences"))
    for path, value in changes.items():
        *parents, leaf = path.split("__")
        node = doc
        for step in parents:
            node = node[int(step)] if step.isdigit() else node[step]
        node[leaf] = value
    return contracts.require("preferences", doc)
