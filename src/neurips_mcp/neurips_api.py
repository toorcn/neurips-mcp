"""Client for the NeurIPS mobile REST API (neurips.cc/api/mobile/...).

This is the Django REST backend the app uses for notifications, profile edits,
bookmarks, notes and scanned contacts. It authenticates with a DRF token:

    Authorization: Token <token>

Endpoints below were observed from the official app's own traffic. If a DRF
token is not supplied directly, `exchange_firebase_token` attempts the app's
token-exchange endpoint using a Firebase ID token. The exact request/response
shape of that exchange may vary; see docs/AUTH.md.
"""

from __future__ import annotations

import time
from typing import Any

import httpx


class NeuripsAPI:
    def __init__(
        self,
        drf_token: str | None = None,
        *,
        base: str = "https://neurips.cc",
        user_agent: str = "neurips-mcp",
        client: httpx.Client | None = None,
        min_interval: float = 0.3,
    ):
        self._base = base.rstrip("/")
        self._token = drf_token
        self._ua = user_agent
        self._client = client or httpx.Client(timeout=30.0)
        self._min_interval = min_interval
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self._min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _headers(self, auth: bool = True) -> dict:
        h = {"User-Agent": self._ua, "Accept": "application/json"}
        if auth and self._token:
            h["Authorization"] = f"Token {self._token}"
        return h

    @property
    def authenticated(self) -> bool:
        return bool(self._token)

    def exchange_firebase_token(self, id_token: str) -> str | None:
        """Exchange a Firebase ID token for a DRF token via request-tokens.

        Observed endpoint: POST /api/mobile/request-tokens. The precise payload
        shape is not fully documented; we send the ID token as a bearer and also
        in the body, and look for a token-like field in the response.
        """
        self._throttle()
        url = f"{self._base}/api/mobile/request-tokens"
        for payload in ({"id_token": id_token}, {"idToken": id_token}, {}):
            try:
                r = self._client.post(
                    url,
                    headers={
                        **self._headers(auth=False),
                        "Authorization": f"Bearer {id_token}",
                    },
                    json=payload,
                )
            except httpx.HTTPError:
                continue
            if r.status_code < 400:
                try:
                    data = r.json()
                except Exception:
                    continue
                for key in ("token", "drf_token", "auth_token", "key", "access_token"):
                    if isinstance(data, dict) and data.get(key):
                        self._token = data[key]
                        return self._token
        return None

    def _get(self, path: str, params: dict | None = None) -> Any:
        self._throttle()
        r = self._client.get(
            f"{self._base}{path}", headers=self._headers(), params=params or {}
        )
        r.raise_for_status()
        return r.json()

    # -- observed endpoints ----------------------------------------------
    def notifications(self, page: int = 1) -> dict:
        return self._get("/api/mobile/authenticated/notifications/history/", {"page": page})

    def signage_me(self) -> dict:
        return self._get("/api/signage/me/")

    def profile(self) -> dict:
        # The app exposes user-profile under authenticated/user-profile.
        return self._get("/api/mobile/authenticated/user-profile/")

    def contacts(self) -> Any:
        return self._get("/api/mobile/authenticated/contacts/")
