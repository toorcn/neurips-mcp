"""Attendee directory, backed by Algolia (the app's own search backend).

The attendees index is searched with a restricted key scoped to `visible:true`,
so only attendees who opted to be visible are ever returned. Results are capped
by `max_results` and affiliation is matched client-side (the index does not
expose institution as a filterable facet).
"""

from __future__ import annotations

from typing import Any

from .algolia import AlgoliaClient


def _normalise(hit: dict) -> dict:
    return {
        "id": hit.get("objectID") or hit.get("user_id"),
        "name": hit.get("full_name") or hit.get("badge_name"),
        "affiliation": hit.get("institution"),
        "affiliation_type": hit.get("affiliation_type"),
        "country": hit.get("country"),
        "pronoun": hit.get("pronoun"),
        "authorships": hit.get("authorships"),
        "visible": hit.get("visible"),
        "user_id": hit.get("user_id"),
        "firebase_user_id": hit.get("firebase_user_id"),
        "streamchat_user_id": hit.get("streamchat_user_id"),
        "linkedin_username": hit.get("linkedin_username"),
        "path": hit.get("path"),
    }


class AttendeeDirectory:
    def __init__(
        self,
        algolia: AlgoliaClient,
        index: str,
        max_results: int = 50,
    ):
        self._algolia = algolia
        self._index = index
        self._max = max_results

    @property
    def index(self) -> str:
        return self._index

    def total(self) -> int:
        res = self._algolia.query(self._index, "", hits_per_page=0)
        return res.get("nbHits", 0)

    def search(
        self,
        query: str | None = None,
        affiliation: str | None = None,
        limit: int = 25,
    ) -> list[dict]:
        limit = min(limit, self._max)
        # If filtering by affiliation we may need to over-fetch and filter client-side.
        want = limit if not affiliation else min(self._max, limit * 6)
        res = self._algolia.query(
            self._index, query or "", hits_per_page=min(want, 100)
        )
        people = [_normalise(h) for h in res.get("hits", [])]
        if affiliation:
            aff = affiliation.lower()
            people = [p for p in people if aff in (p["affiliation"] or "").lower()]
        return people[:limit]

    def get(self, attendee_id: str) -> dict | None:
        # objectID lookup via a filtered query.
        res = self._algolia.query(
            self._index, "", hits_per_page=1, filters=f'objectID:"{attendee_id}"'
        )
        hits = res.get("hits", [])
        if not hits:
            # Fall back to user_id.
            res = self._algolia.query(
                self._index, "", hits_per_page=1, filters=f'user_id:"{attendee_id}"'
            )
            hits = res.get("hits", [])
        return _normalise(hits[0]) if hits else None

    def stream_id_for(self, attendee_id: str) -> str | None:
        """Resolve an attendee's Stream chat user id (for DMs).

        Accepts an objectID / user_id. Returns the ``streamchat_user_id`` of the
        matching *visible* attendee, or None. A value that already looks like a
        Stream slug (contains a hyphen, not purely numeric) is returned as-is."""
        if attendee_id and "-" in attendee_id and not attendee_id.isdigit():
            return attendee_id
        person = self.get(attendee_id)
        return person.get("streamchat_user_id") if person else None
