"""Attendee directory abstraction over Firestore.

The mobile app keeps the attendee directory in a Firestore collection and
subscribes to it with a real-time listener. Here we read the same collection
over the REST API as the signed-in attendee. Only visible profiles that the
Security Rules expose to you are returned.

Field names vary by deployment, so we map defensively across common spellings.
"""

from __future__ import annotations

from typing import Any

from .firestore import FirestoreClient


_NAME_FIELDS = ("name", "fullName", "full_name", "displayName", "display_name")
_FIRST = ("firstName", "first_name", "givenName", "given_name")
_LAST = ("lastName", "last_name", "familyName", "family_name", "surname")
_AFFIL = (
    "affiliation",
    "institution",
    "organization",
    "organisation",
    "company",
    "employer",
)
_BIO = ("bio", "biography", "about", "description")
_TITLE = ("title", "jobTitle", "job_title", "position", "role")
_VISIBLE = ("visible", "isVisible", "is_visible", "public", "profileVisible")


def _first(d: dict, keys) -> Any:
    for k in keys:
        if d.get(k):
            return d[k]
    return None


class AttendeeDirectory:
    def __init__(self, fs: FirestoreClient, collection: str, max_results: int = 50):
        self._fs = fs
        self._collection = collection
        self._max = max_results

    @property
    def collection(self) -> str:
        return self._collection

    def _normalise(self, doc: dict) -> dict:
        name = _first(doc, _NAME_FIELDS)
        if not name:
            fn, ln = _first(doc, _FIRST), _first(doc, _LAST)
            name = " ".join(x for x in (fn, ln) if x) or None
        return {
            "id": doc.get("_id"),
            "name": name,
            "title": _first(doc, _TITLE),
            "affiliation": _first(doc, _AFFIL),
            "bio": _first(doc, _BIO),
            "pronouns": doc.get("pronouns"),
            "visible": _first(doc, _VISIBLE),
            "raw_fields": sorted(k for k in doc if not k.startswith("_")),
        }

    def get(self, attendee_id: str) -> dict | None:
        doc = self._fs.get_document(f"{self._collection}/{attendee_id}")
        return self._normalise(doc) if doc else None

    def search(
        self, query: str | None = None, affiliation: str | None = None, limit: int = 25
    ) -> list[dict]:
        limit = min(limit, self._max)
        # Firestore has no substring search; pull a bounded page and filter here.
        rows = self._fs.list_documents(
            self._collection, page_size=min(100, self._max * 4), max_docs=self._max * 4
        )
        people = [self._normalise(r) for r in rows]
        q = (query or "").lower().strip()
        aff = (affiliation or "").lower().strip()
        out = []
        for p in people:
            if q and q not in (p["name"] or "").lower() and q not in (p["bio"] or "").lower():
                continue
            if aff and aff not in (p["affiliation"] or "").lower():
                continue
            out.append(p)
            if len(out) >= limit:
                break
        return out
