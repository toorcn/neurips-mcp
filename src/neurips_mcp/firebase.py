"""Firebase Auth client (public REST API, no Admin SDK / service account).

The NeurIPS app is a standard Firebase client: it signs the attendee in with
Firebase Authentication and then reads Firestore. This module reproduces the
client side of that using Google's public Identity Toolkit + Secure Token REST
endpoints — the same HTTP calls the app's SDK makes under the hood.

Supported ways to obtain a session, in priority order:
  1. refresh token  -> securetoken.googleapis.com (preferred: long-lived)
  2. custom token   -> accounts:signInWithCustomToken
  3. email/password -> accounts:signInWithPassword

An ID token is cached and only refreshed when it is within 60s of expiry.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import httpx

IDENTITY = "https://identitytoolkit.googleapis.com/v1"
SECURETOKEN = "https://securetoken.googleapis.com/v1"


class FirebaseError(RuntimeError):
    pass


@dataclass
class _Session:
    id_token: str
    refresh_token: str
    expires_at: float  # epoch seconds


class FirebaseAuth:
    def __init__(self, api_key: str, *, client: httpx.Client | None = None):
        if not api_key:
            raise FirebaseError("A Firebase API key is required.")
        self._api_key = api_key
        self._client = client or httpx.Client(timeout=20.0)
        self._session: _Session | None = None
        self._lock = threading.Lock()

        # One of these is set by the configure_* helpers.
        self._refresh_token: str | None = None
        self._custom_token: str | None = None
        self._email: str | None = None
        self._password: str | None = None

    # -- configuration ----------------------------------------------------
    def with_refresh_token(self, token: str) -> "FirebaseAuth":
        self._refresh_token = token
        return self

    def with_custom_token(self, token: str) -> "FirebaseAuth":
        self._custom_token = token
        return self

    def with_password(self, email: str, password: str) -> "FirebaseAuth":
        self._email, self._password = email, password
        return self

    # -- public -----------------------------------------------------------
    def id_token(self) -> str:
        """Return a valid ID token, refreshing/minting one if necessary."""
        with self._lock:
            s = self._session
            if s and s.expires_at - time.time() > 60:
                return s.id_token
            self._session = self._establish()
            return self._session.id_token

    @property
    def local_id(self) -> str | None:
        """The Firebase UID, if known from a sign-in response."""
        return getattr(self, "_local_id", None)

    # -- internals --------------------------------------------------------
    def _establish(self) -> _Session:
        if self._session and self._session.refresh_token:
            return self._exchange_refresh_token(self._session.refresh_token)
        if self._refresh_token:
            return self._exchange_refresh_token(self._refresh_token)
        if self._custom_token:
            return self._sign_in_custom_token(self._custom_token)
        if self._email and self._password:
            return self._sign_in_password(self._email, self._password)
        raise FirebaseError(
            "No Firebase credentials configured. Set NEURIPS_FIREBASE_REFRESH_TOKEN, "
            "NEURIPS_FIREBASE_CUSTOM_TOKEN, or NEURIPS_EMAIL + NEURIPS_PASSWORD."
        )

    def _post(self, url: str, payload: dict) -> dict:
        r = self._client.post(
            url, params={"key": self._api_key}, json=payload
        )
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message", r.text)
            except Exception:
                msg = r.text
            raise FirebaseError(f"{url.rsplit('/', 1)[-1]} failed: {msg}")
        return r.json()

    def _exchange_refresh_token(self, refresh_token: str) -> _Session:
        data = self._client.post(
            f"{SECURETOKEN}/token",
            params={"key": self._api_key},
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        )
        if data.status_code >= 400:
            raise FirebaseError(f"token refresh failed: {data.text}")
        j = data.json()
        self._local_id = j.get("user_id")
        return _Session(
            id_token=j["id_token"],
            refresh_token=j.get("refresh_token", refresh_token),
            expires_at=time.time() + int(j.get("expires_in", "3600")),
        )

    def _sign_in_custom_token(self, custom_token: str) -> _Session:
        j = self._post(
            f"{IDENTITY}/accounts:signInWithCustomToken",
            {"token": custom_token, "returnSecureToken": True},
        )
        self._local_id = j.get("localId")
        return _Session(
            id_token=j["idToken"],
            refresh_token=j["refreshToken"],
            expires_at=time.time() + int(j.get("expiresIn", "3600")),
        )

    def _sign_in_password(self, email: str, password: str) -> _Session:
        j = self._post(
            f"{IDENTITY}/accounts:signInWithPassword",
            {"email": email, "password": password, "returnSecureToken": True},
        )
        self._local_id = j.get("localId")
        return _Session(
            id_token=j["idToken"],
            refresh_token=j["refreshToken"],
            expires_at=time.time() + int(j.get("expiresIn", "3600")),
        )
