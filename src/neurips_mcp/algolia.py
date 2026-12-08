"""Minimal Algolia search client (read-only).

The NeurIPS app searches the attendee and event directories through Algolia with
a *restricted search key*. For attendees that key is scoped server-side to
`visible:true` and the attendees index, so this client can only ever return
attendees who chose to be visible — the restriction cannot be removed here.
"""

from __future__ import annotations

import time
from typing import Any

import httpx


class AlgoliaClient:
    def __init__(
        self,
        app_id: str,
        api_key: str,
        *,
        client: httpx.Client | None = None,
        min_interval: float = 0.3,
    ):
        if not (app_id and api_key):
            raise ValueError("Algolia app_id and api_key are required.")
        self._app = app_id
        self._key = api_key
        self._client = client or httpx.Client(timeout=20.0)
        self._min_interval = min_interval
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self._min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _headers(self) -> dict:
        return {
            "X-Algolia-API-Key": self._key,
            "X-Algolia-Application-Id": self._app,
            "Content-Type": "application/json",
        }

    def _url(self, index: str) -> str:
        return f"https://{self._app}-dsn.algolia.net/1/indexes/{index}/query"

    def query(
        self,
        index: str,
        query: str = "",
        *,
        hits_per_page: int = 20,
        page: int = 0,
        filters: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict:
        self._throttle()
        body: dict[str, Any] = {
            "query": query,
            "hitsPerPage": hits_per_page,
            "page": page,
        }
        if filters:
            body["filters"] = filters
        if extra:
            body.update(extra)
        r = self._client.post(self._url(index), headers=self._headers(), json=body)
        if r.status_code == 403:
            raise PermissionError("Algolia rejected the search key (expired or scoped out).")
        r.raise_for_status()
        return r.json()
