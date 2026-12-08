"""Public conference programme (papers / schedule) — no authentication needed.

NeurIPS publishes the full orals+posters dataset as a static JSON file on
neurips.cc. This module downloads and caches it, and offers simple search.
This part of the server works for anyone, signed in or not.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx


class Schedule:
    def __init__(self, year: str, cache_dir: str, user_agent: str = "neurips-mcp"):
        self._year = year
        self._cache_dir = cache_dir
        self._ua = user_agent
        self._data: list[dict] | None = None
        os.makedirs(cache_dir, exist_ok=True)

    @property
    def _url(self) -> str:
        return f"https://neurips.cc/static/virtual/data/neurips-{self._year}-orals-posters.json"

    @property
    def _cache_path(self) -> str:
        return os.path.join(self._cache_dir, f"orals-posters-{self._year}.json")

    def _load(self) -> list[dict]:
        if self._data is not None:
            return self._data
        # Use cache if it is fresh (< 12h old).
        if os.path.exists(self._cache_path):
            age = time.time() - os.path.getmtime(self._cache_path)
            if age < 12 * 3600:
                with open(self._cache_path, "r", encoding="utf-8") as fh:
                    self._data = _normalise(json.load(fh))
                    return self._data
        with httpx.Client(timeout=120.0, headers={"User-Agent": self._ua}) as c:
            r = c.get(self._url)
            r.raise_for_status()
            raw = r.json()
        with open(self._cache_path, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)
        self._data = _normalise(raw)
        return self._data

    def search(self, query: str, limit: int = 20) -> list[dict]:
        q = query.lower().strip()
        if not q:
            return []
        terms = q.split()
        scored: list[tuple[int, dict]] = []
        for item in self._load():
            hay = item["_hay"]
            score = sum(hay.count(t) for t in terms)
            if all(t in hay for t in terms):
                score += 5
            if score:
                scored.append((score, item))
        scored.sort(key=lambda x: -x[0])
        return [_public(i) for _, i in scored[:limit]]

    def get(self, paper_id: str) -> dict | None:
        for item in self._load():
            if str(item.get("id")) == str(paper_id):
                return _public(item)
        return None

    def count(self) -> int:
        return len(self._load())


def _normalise(raw: Any) -> list[dict]:
    """Accept the various shapes the dataset has used and build a search string."""
    if isinstance(raw, dict):
        for key in ("results", "data", "papers", "items"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
        else:
            raw = list(raw.values()) if all(isinstance(v, dict) for v in raw.values()) else []
    items = []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        authors = it.get("authors") or it.get("author") or ""
        if isinstance(authors, list):
            authors = ", ".join(
                a.get("fullname") or a.get("name") or str(a) if isinstance(a, dict) else str(a)
                for a in authors
            )
        hay = " ".join(
            str(x)
            for x in (
                it.get("name") or it.get("title") or "",
                authors,
                it.get("abstract") or "",
                it.get("topic") or it.get("track") or "",
            )
        ).lower()
        it = dict(it)
        it["_hay"] = hay
        it["_authors"] = authors
        items.append(it)
    return items


def _public(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "title": item.get("name") or item.get("title"),
        "authors": item.get("_authors"),
        "type": item.get("eventtype") or item.get("type"),
        "session": item.get("session"),
        "poster_position": item.get("poster_position") or item.get("posterPosition"),
        "starttime": item.get("starttime") or item.get("start"),
        "abstract": (item.get("abstract") or "")[:1200],
    }
