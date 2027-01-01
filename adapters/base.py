"""One permitted request per read. Transport and time come from FetchContext."""
import json
from abc import ABC, abstractmethod
from collections import deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import unquote, unquote_plus, urlsplit

from aptsearch import contracts
from aptsearch.ports import Blocked, FetchContext, FetchResult, NeedsSetup, SourceError


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return result


def _invalid_number(value):
    raise ValueError("Invalid JSON number.")


def _contains_key(value, keys):
    """Check decoded strings too, including escaped JSON and URL-encoded echoes."""
    if isinstance(value, str):
        for decode in (unquote, unquote_plus):
            text = value
            for _ in range(3):
                if any(key in text for key in keys):
                    return True
                decoded = decode(text)
                if text == decoded:
                    break
                text = decoded
    elif isinstance(value, dict):
        return any(_contains_key(k, keys) or _contains_key(v, keys) for k, v in value.items())
    elif isinstance(value, list):
        return any(_contains_key(v, keys) for v in value)
    return False


def https_url(url):
    if not isinstance(url, str):
        raise ValueError("Expected a URL.")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or "\\" in url or any(c.isspace() or not c.isprintable() for c in url)):
        raise ValueError("Use an HTTPS URL without embedded credentials.")
    return parts


class GuardedSource:
    """A reviewed source and its in-memory request budget. Reuse across refreshes."""

    def __init__(self, source: dict, *, endpoint: str):
        # Contract errors can quote arbitrary input. Never forward them to a log.
        if contracts.check("source", source) or not source["access"]["automated"]:
            raise NeedsSetup("A valid source with permission for automated reads is required.")
        if source["limits"]["retention"] not in (None, "Do not store raw responses."):
            raise NeedsSetup("This adapter cannot enforce the requested retention policy.")
        try:
            if https_url(endpoint).fragment:
                raise ValueError
            for url in (source["homepage"], source["access"]["docs_url"], source["access"]["terms_url"]):
                if url and (https_url(url).query or "#" in url):
                    raise ValueError
        except (ValueError, TypeError):
            raise NeedsSetup("Check the source and endpoint URLs for unsafe components.") from None
        self._source = deepcopy(source)
        self._endpoint = endpoint
        self._lock = Lock()
        self._requests = deque()
        self._backoff = timedelta()
        self._retry_at: datetime | None = None

    @property
    def retry_at(self) -> datetime | None:
        return self._retry_at

    @property
    def source(self) -> dict:
        return deepcopy(self._source)

    @property
    def notice(self) -> str:
        return " ".join(filter(None, (self._source["attribution"], self._source["limits"]["retention"])))

    def _headers(self, credentials: dict[str, str]) -> dict[str, str]:
        if credentials:
            raise NeedsSetup("This source does not support credentials.")
        return {}

    def _request(self, context: FetchContext, headers: dict) -> bytes:
        """Reserve the attempt before I/O. A refused request never triggers a retry."""
        limits = self._source["limits"]
        interval = timedelta(minutes=limits["min_interval_minutes"])
        cap = limits["max_requests_per_day"]
        now = context.now.astimezone(timezone.utc)
        with self._lock:
            if self.retry_at and now < self.retry_at:
                raise Blocked(f"Wait until {self.retry_at.isoformat()} before reading this source.")
            while self._requests and self._requests[0] <= now - timedelta(days=1):
                self._requests.popleft()
            self._requests.append(now)
            self._retry_at = now + interval
            if cap and len(self._requests) >= cap:
                self._retry_at = max(self.retry_at, self._requests[0] + timedelta(days=1))
            try:
                body = context.http.get(self._endpoint, headers=headers)
            except Blocked:
                refused = True
            except HTTPError as exc:
                refused = exc.code in (401, 403, 429)
            except Exception:
                # Even an unexpected transport error may contain headers or a URL.
                refused = False
            else:
                self._backoff = timedelta()
                return body
            if refused:
                # A tighter rolling budget must not mask consecutive refusals.
                ceiling = max(timedelta(days=30), 4 * interval)
                delay = min(2 * max(interval, self._backoff), ceiling)
                self._backoff = max(self.retry_at - now, delay)
                self._retry_at = now + self._backoff
                raise Blocked(f"Source refused the request. Wait until {self.retry_at.isoformat()}.")
            raise SourceError("The request failed. Check the source and try again later.")

    def _read(self, context: FetchContext):
        if context.now.utcoffset() is None or context.city.get("id") not in self._source["city_ids"]:
            raise NeedsSetup("Supply an aware clock and a city covered by this source.")
        if context.http is None:
            raise NeedsSetup("Supply an HTTP transport for this source.")
        credentials = {name: context.env.get(name) for name in self._source["requires_env"]}
        keys = tuple(credentials.values())
        if any(not key or not key.strip() or not key.isprintable() for key in keys):
            raise NeedsSetup("Set the required source credentials.")
        if keys and (_contains_key(self._source, keys) or _contains_key(self._endpoint, keys)):
            raise NeedsSetup("Remove credentials from the source configuration.")
        body = self._request(context, self._headers(credentials))
        try:
            data = json.loads(body, object_pairs_hook=_object, parse_constant=_invalid_number)
            if not keys or not _contains_key(data, keys):
                return data
        except (ValueError, TypeError, RecursionError):
            pass
        raise SourceError("The response is invalid or contains credentials.")


class SourceAdapter(GuardedSource, ABC):
    """Listing port. Parsers see JSON and a timestamp, never an HTTP client or keys."""

    @abstractmethod
    def _parse(self, data, now: datetime) -> FetchResult:
        """Translate the documented response without retaining raw data."""

    def fetch(self, context: FetchContext) -> FetchResult:
        data = self._read(context)
        try:
            result = self._parse(data, context.now)
            for record in result.records:
                contracts.require("source-record", record)
                observation = record["observation"]
                if (observation["source_id"] != self._source["id"]
                        or observation["method"] != self._source["access"]["method"]):
                    raise ValueError
                if observation["url"]:
                    url = https_url(observation["url"])
                    observation["url"] = url._replace(query="", fragment="").geturl()
                if self.notice:
                    observation["note"] = " ".join(filter(None, (observation["note"], self.notice)))
            result.complete = bool(self._source["coverage"]["complete"] and result.complete
                                   and result.records and not result.skipped)
            result.note = " ".join(filter(None, (result.note, self.notice)))
            return result
        except (ValueError, TypeError, KeyError, OverflowError):
            pass
        raise SourceError("The response does not match the listing feed contract.")
