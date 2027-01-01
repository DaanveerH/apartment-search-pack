"""The seams between workstreams. Documents crossing them are plain dicts that satisfy the named contract."""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Mapping, Protocol, Sequence


class SourceError(Exception):
    """The source could not be read. The message is a plain sentence for the person."""
    status = "error"


class Blocked(SourceError):
    """The source refused or throttled us. Stop and back off; never try another way in."""
    status = "blocked"


class NeedsSetup(SourceError):
    """A key or file is missing."""
    status = "needs_setup"


class Http(Protocol):
    def get(self, url: str, headers: Mapping[str, str] | None = None, timeout: float = 20) -> bytes:
        """Raises Blocked on 401, 403 and 429, and SourceError on any other failure."""


@dataclass(frozen=True)
class FetchContext:
    now: datetime                       # timezone aware
    city: dict                          # city
    env: Mapping[str, str]              # only the names in the source's requires_env
    http: Http | None = None            # None for sources that are not automated
    files: Sequence[Path] = ()          # exports or saved alerts the person chose


@dataclass
class FetchResult:
    records: list[dict]                 # source-record
    complete: bool = False              # this read listed every available unit it covers
    note: str = ""
    skipped: list[str] = field(default_factory=list)   # rows that could not be read, and why


class SourceAdapter(Protocol):
    source: dict                        # source

    def fetch(self, context: FetchContext) -> FetchResult: ...


class CommuteProvider(Protocol):
    id: str

    def compare(self, city: dict, building: dict, destination: dict) -> dict:
        """building is listing["building"]; destination is one of preferences["destinations"]. Returns a commute."""


class Pipeline(Protocol):
    def merge(self, listings: list[dict], result: FetchResult, source: dict, now: datetime) -> tuple[list[dict], list[dict]]:
        """Returns (listings, shortlist changes). Does not modify its inputs."""


class Ranker(Protocol):
    def shortlist(self, city: dict, preferences: dict, listings: list[dict], commutes: list[dict],
                  decisions: Mapping[str, dict], now: datetime) -> dict:
        """decisions: {listing_id: {"interest", "note"}}. Returns a shortlist."""


class DraftWriter(Protocol):
    def write(self, kind: str, preferences: dict, listing: dict, now: datetime, follows: dict | None = None) -> dict:
        """Returns a draft. Raises PermissionError unless preferences["contact"]["drafts_enabled"]."""


class SceneBuilder(Protocol):
    def build(self, city: dict, listings: list[dict], shortlist: dict, commutes: list[dict],
              footprints: dict | None, selected: str | None, now: datetime) -> dict:
        """selected is a building id. Returns a map-scene."""
