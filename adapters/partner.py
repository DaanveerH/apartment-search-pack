"""A single-snapshot inventory feed for partners that agree to the format in README.md."""
import json
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from aptsearch import contracts
from aptsearch.ports import FetchResult, NeedsSetup

from .base import SourceAdapter, https_url


class PartnerFeed(SourceAdapter):
    def __init__(self, source: dict, *, endpoint: str):
        super().__init__(source, endpoint=endpoint)
        if (source["access"]["method"] != "partner_feed" or not source["homepage"]
                or not source["coverage"]["building_ids"] or len(source["requires_env"]) > 1):
            raise NeedsSetup("Supply a partner agreement, homepage, building scope and at most one key.")
        feed = https_url(endpoint)
        if (feed.netloc != https_url(source["homepage"]).netloc or feed.query
                or feed.path in ("", "/")):
            raise NeedsSetup("Use the approved feed path on the partner's HTTPS origin.")

    def _headers(self, credentials):
        if not credentials:
            return {}
        return {"Authorization": "Bearer " + next(iter(credentials.values()))}

    def _record(self, row, now):
        if not isinstance(row, dict) or set(row) - {"key", "building_id", "claims", "status", "url"}:
            raise ValueError
        if row["building_id"] not in self._source["coverage"]["building_ids"]:
            raise ValueError
        unit = row["claims"]["unit"]
        if not all(isinstance(value, str) and value.strip() for value in (row["key"], unit)):
            raise ValueError
        if row.get("url") is not None:
            https_url(row["url"])
        identity = json.dumps([self._source["id"], row["key"], now.isoformat()])
        return contracts.require("source-record", {
            "schema_version": "1.0",
            "building_id": row["building_id"],
            "observation": {
                "id": str(uuid5(NAMESPACE_URL, identity)),
                "source_id": self._source["id"],
                "source_key": row["key"],
                "method": "partner_feed",
                "observed_at": now.isoformat(),
                "url": row.get("url"),
                "claims": row["claims"],
                "note": None,
            },
            "status_hint": row.get("status"),
            "contact": None,
        })

    def _parse(self, data, now: datetime) -> FetchResult:
        if (not isinstance(data, dict) or set(data) != {"complete", "units"}
                or not isinstance(data["complete"], bool) or not isinstance(data["units"], list)):
            raise ValueError
        result = FetchResult([], complete=data["complete"])
        seen = set()
        for index, row in enumerate(data["units"], 1):
            try:
                record = self._record(row, now)
                if row["key"] in seen:
                    raise ValueError
            except (KeyError, ValueError, TypeError, OverflowError):
                result.skipped.append(f"Row {index} is invalid, duplicated or outside the agreement.")
                continue
            seen.add(row["key"])
            result.records.append(record)
        return result
