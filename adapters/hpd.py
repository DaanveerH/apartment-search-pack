"""A citywide identifier check. This dataset makes no claims about vacant units."""
import re
from collections import defaultdict
from pathlib import Path
from typing import Mapping

from aptsearch import contracts
from aptsearch.ports import FetchContext, NeedsSetup, SourceError

from .base import GuardedSource


def hpd_source() -> dict:
    return contracts.require("source", contracts.read(Path(__file__).with_name("hpd-buildings.json")))


class HpdBuildings(GuardedSource):
    # One projection for the whole area. Never put a local identifier in the request.
    ENDPOINT = "https://data.cityofnewyork.us/resource/kj4p-ruqc.json?$select=bin,buildingid&$limit=1000000"

    def __init__(self, source: dict):
        super().__init__(source, endpoint=self.ENDPOINT)
        reviewed = hpd_source()
        if (any(source[k] != reviewed[k] for k in ("id", "kind", "city_ids", "homepage", "requires_env"))
                or source["access"]["method"] != "documented_api" or not source["attribution"]):
            raise NeedsSetup("Use the reviewed public Buildings dataset entry.")

    def check(self, context: FetchContext, buildings: Mapping[str, str]) -> list[dict]:
        """Map local building IDs to verified BINs. The city pack supplies the dataset vintage."""
        dataset = next((d for d in context.city["datasets"] if d["url"] == self._source["homepage"]), None)
        if not dataset or not dataset["as_of"]:
            raise NeedsSetup("Include the dated Buildings dataset in the city pack.")
        if not buildings or any(not isinstance(b, str) or not re.fullmatch(r"[1-9][0-9]{6}", b)
                                for b in buildings.values()):
            raise NeedsSetup("Supply a verified seven-digit BIN for each building.")
        rows = self._read(context)
        if not isinstance(rows, list):
            raise SourceError("Expected a list of building identifiers.")
        wanted = set(buildings.values())
        matches = defaultdict(set)
        for row in rows:
            if not isinstance(row, dict) or row.keys() - {"bin", "buildingid"}:
                raise SourceError("Unexpected fields in the building data.")
            number = str(row.get("bin"))
            if number in wanted:
                identifier = str(row.get("buildingid"))
                if not re.fullmatch(r"[1-9][0-9]*", identifier):
                    raise SourceError("A matching row has no usable building identifier.")
                matches[number].add(identifier)
        return [self._check(context, dataset, building, len(matches[number]))
                for building, number in buildings.items()]

    def _check(self, context, dataset, building, count):
        if count == 1:
            summary = "One HPD building identifier matches the supplied BIN."
        elif count:
            summary = "Several HPD building identifiers match. Verify the building."
        else:
            summary = "No match in the returned rows. Coverage may be incomplete."
        return contracts.require("building-check", {
            "schema_version": "1.0",
            "city_id": context.city["id"],
            "building_id": building,
            "kind": "building_facts",
            "dataset_id": dataset["id"],
            "as_of": dataset["as_of"],
            "match": {"method": "official_id", "confidence": "confirmed" if count == 1 else "rejected",
                      "note": "Compared the BIN locally."},
            "finding": "information" if count == 1 else "unknown",
            "summary": summary,
            "caveat": (f"Retrieved {context.now.date().isoformat()}. A match cannot establish unit identity, "
                       f"availability or building condition. {self.notice}"),
            "url": self._source["homepage"],
        })
