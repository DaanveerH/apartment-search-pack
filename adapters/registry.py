"""Explicit registration only. A source document never selects arbitrary Python code."""
from .base import GuardedSource


class Registry:
    def __init__(self):
        self._sources: dict[str, GuardedSource] = {}

    def register(self, adapter: GuardedSource) -> None:
        source_id = adapter.source["id"]
        if source_id in self._sources:
            raise ValueError("This source already has a registered adapter.")
        self._sources[source_id] = adapter

    def lookup(self, source_id: str) -> GuardedSource:
        return self._sources[source_id]

    def by_kind(self, kind: str) -> tuple[GuardedSource, ...]:
        return tuple(a for a in self._sources.values() if a.source["kind"] == kind)
