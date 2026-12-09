"""Configuration for the NeurIPS MCP server.

All values can be overridden with environment variables (see .env.example).

The authenticated features are driven by the *token bundle* the app receives
from `POST neurips.cc/api/mobile/request-tokens` at sign-in. That single response
contains:

  * auth_token            -> Django REST token ("Authorization: Token ...")
  * algolia.app_id / attendees_search_key / attendees_index
  * algolia.events_* (bonus: event search)
  * firebase_token        -> (optional) Firebase custom token
  * streamchat_*          -> (optional) chat

The Algolia *search* key is a restricted, read-only key scoped to `visible:true`
and the attendees index — so it can only ever return attendees who opted to be
visible. Supply the bundle as a JSON file (NEURIPS_BUNDLE_FILE) or via individual
env vars. These are *your* credentials: keep them out of version control.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _load_bundle() -> dict:
    path = _env("NEURIPS_BUNDLE_FILE")
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}
    return {}


_BUNDLE = _load_bundle()


def _bundle(*keys: str, default: str = "") -> str:
    node = _BUNDLE
    for k in keys:
        if not isinstance(node, dict):
            return default
        node = node.get(k)
    return str(node) if node else default


@dataclass
class Config:
    # --- Django REST (neurips.cc) ---
    drf_token: str = field(
        default_factory=lambda: _env("NEURIPS_DRF_TOKEN") or _bundle("auth_token")
    )

    # --- Algolia (attendee + event search) ---
    algolia_app_id: str = field(
        default_factory=lambda: _env("NEURIPS_ALGOLIA_APP_ID")
        or _bundle("algolia", "app_id")
    )
    algolia_attendees_key: str = field(
        default_factory=lambda: _env("NEURIPS_ALGOLIA_ATTENDEES_KEY")
        or _bundle("algolia", "attendees_search_key")
    )
    algolia_attendees_index: str = field(
        default_factory=lambda: _env("NEURIPS_ALGOLIA_ATTENDEES_INDEX")
        or _bundle("algolia", "attendees_index")
        or "attendees-prod"
    )
    algolia_events_key: str = field(
        default_factory=lambda: _env("NEURIPS_ALGOLIA_EVENTS_KEY")
        or _bundle("algolia", "events_search_key")
    )
    algolia_events_index: str = field(
        default_factory=lambda: _env("NEURIPS_ALGOLIA_EVENTS_INDEX")
        or _bundle("algolia", "events_index")
        or "events-prod"
    )

    # --- Optional Firebase (only for Storage/Firestore extras; not required) ---
    firebase_api_key: str = field(
        default_factory=lambda: _env(
            "NEURIPS_FIREBASE_API_KEY", "AIzaSyBijjVAMaIfaEfqYutnx3pypqx74U086ZI"
        )
    )
    firebase_project_id: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_PROJECT_ID", "neurips-e8ba7")
    )
    firebase_custom_token: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_CUSTOM_TOKEN")
        or _bundle("firebase_token")
    )
    firebase_refresh_token: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_REFRESH_TOKEN")
    )

    # --- Stream Chat (messaging / direct messages) ----------------------
    streamchat_api_key: str = field(
        default_factory=lambda: _env("NEURIPS_STREAM_API_KEY", "dqbwayfyrxkv")
    )
    streamchat_token: str = field(
        default_factory=lambda: _env("NEURIPS_STREAM_TOKEN")
        or _bundle("streamchat_token")
    )
    streamchat_user_id: str = field(
        default_factory=lambda: _env("NEURIPS_STREAM_USER_ID")
        or _bundle("streamchat_user", "id")
    )

    # --- Behaviour / safety ---
    conference_year: str = field(default_factory=lambda: _env("NEURIPS_YEAR", "2026"))
    max_results: int = field(
        default_factory=lambda: int(_env("NEURIPS_MAX_RESULTS", "50") or "50")
    )
    min_request_interval: float = field(
        default_factory=lambda: float(
            _env("NEURIPS_MIN_REQUEST_INTERVAL", "0.3") or "0.3"
        )
    )
    cache_dir: str = field(
        default_factory=lambda: _env(
            "NEURIPS_CACHE_DIR",
            os.path.join(
                os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                "neurips-mcp",
            ),
        )
    )
    user_agent: str = field(
        default_factory=lambda: _env(
            "NEURIPS_USER_AGENT", "neurips-mcp (+https://github.com/toorcn/neurips-mcp)"
        )
    )

    @property
    def base_site(self) -> str:
        return "https://neurips.cc"

    @property
    def has_directory(self) -> bool:
        return bool(self.algolia_app_id and self.algolia_attendees_key)

    @property
    def has_rest(self) -> bool:
        return bool(self.drf_token)

    @property
    def has_chat(self) -> bool:
        return bool(self.streamchat_api_key and self.streamchat_token and self.streamchat_user_id)
