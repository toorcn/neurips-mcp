"""Minimal Firestore REST client scoped to an authenticated attendee.

Uses the public Firestore REST API (firestore.googleapis.com/v1) with the
attendee's Firebase ID token. Every read is subject to the project's Security
Rules exactly as it would be from the app, so this can only ever see what the
signed-in attendee is already allowed to see.

The mobile app talks to Firestore over native gRPC; the REST API exposes the
same documents and is far easier to consume from a server.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Iterator

import httpx

BASE = "https://firestore.googleapis.com/v1"


def _decode(value: dict) -> Any:
    """Convert a Firestore REST typed value into a plain Python value."""
    if "stringValue" in value:
        return value["stringValue"]
    if "integerValue" in value:
        return int(value["integerValue"])
    if "doubleValue" in value:
        return value["doubleValue"]
    if "booleanValue" in value:
        return value["booleanValue"]
    if "timestampValue" in value:
        return value["timestampValue"]
    if "nullValue" in value:
        return None
    if "mapValue" in value:
        return {k: _decode(v) for k, v in value["mapValue"].get("fields", {}).items()}
    if "arrayValue" in value:
        return [_decode(v) for v in value["arrayValue"].get("values", [])]
    if "referenceValue" in value:
        return value["referenceValue"]
    if "geoPointValue" in value:
        return value["geoPointValue"]
    return value


def document_to_dict(doc: dict) -> dict:
    out = {k: _decode(v) for k, v in doc.get("fields", {}).items()}
    name = doc.get("name", "")
    if name:
        out["_id"] = name.rsplit("/", 1)[-1]
        out["_path"] = name.split("/documents/", 1)[-1]
    return out


class FirestoreClient:
    def __init__(
        self,
        project_id: str,
        id_token_provider: Callable[[], str],
        *,
        client: httpx.Client | None = None,
        min_interval: float = 0.3,
    ):
        self._project = project_id
        self._token = id_token_provider
        self._client = client or httpx.Client(timeout=30.0)
        self._min_interval = min_interval
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self._min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token()}"}

    @property
    def _docs_root(self) -> str:
        return f"{BASE}/projects/{self._project}/databases/(default)/documents"

    def list_documents(
        self, collection: str, *, page_size: int = 50, max_docs: int = 50
    ) -> list[dict]:
        """List documents in a collection (subject to Security Rules)."""
        docs: list[dict] = []
        page_token = None
        while len(docs) < max_docs:
            self._throttle()
            params = {"pageSize": min(page_size, max_docs - len(docs))}
            if page_token:
                params["pageToken"] = page_token
            r = self._client.get(
                f"{self._docs_root}/{collection}", headers=self._headers(), params=params
            )
            if r.status_code == 403:
                raise PermissionError(f"Security Rules deny listing '{collection}'.")
            r.raise_for_status()
            body = r.json()
            for d in body.get("documents", []):
                docs.append(document_to_dict(d))
            page_token = body.get("nextPageToken")
            if not page_token:
                break
        return docs

    def run_query(
        self,
        collection: str,
        *,
        filters: list[tuple[str, str, Any]] | None = None,
        order_by: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """Run a structured query against a single collection."""
        self._throttle()
        structured: dict[str, Any] = {
            "from": [{"collectionId": collection}],
            "limit": limit,
        }
        if filters:
            clauses = []
            for field_path, op, value in filters:
                clauses.append(
                    {
                        "fieldFilter": {
                            "field": {"fieldPath": field_path},
                            "op": op,
                            "value": _encode(value),
                        }
                    }
                )
            structured["where"] = (
                clauses[0]
                if len(clauses) == 1
                else {"compositeFilter": {"op": "AND", "filters": clauses}}
            )
        if order_by:
            structured["orderBy"] = [
                {"field": {"fieldPath": order_by}, "direction": "ASCENDING"}
            ]
        r = self._client.post(
            f"{self._docs_root}:runQuery",
            headers=self._headers(),
            json={"structuredQuery": structured},
        )
        if r.status_code == 403:
            raise PermissionError(f"Security Rules deny querying '{collection}'.")
        r.raise_for_status()
        out = []
        for row in r.json():
            if "document" in row:
                out.append(document_to_dict(row["document"]))
        return out

    def get_document(self, path: str) -> dict | None:
        """Fetch a single document by its path (e.g. 'users/abc123')."""
        self._throttle()
        r = self._client.get(f"{self._docs_root}/{path}", headers=self._headers())
        if r.status_code == 404:
            return None
        if r.status_code == 403:
            raise PermissionError(f"Security Rules deny reading '{path}'.")
        r.raise_for_status()
        return document_to_dict(r.json())

    def discover_collection(self, candidates: list[str]) -> str | None:
        """Return the first candidate collection that yields readable documents."""
        for name in candidates:
            try:
                rows = self.list_documents(name, page_size=1, max_docs=1)
            except PermissionError:
                continue
            except httpx.HTTPStatusError:
                continue
            if rows:
                return name
        return None


def _encode(value: Any) -> dict:
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if value is None:
        return {"nullValue": None}
    return {"stringValue": str(value)}
