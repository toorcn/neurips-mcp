"""Configuration for the NeurIPS MCP server.

All values can be overridden with environment variables (see .env.example).

The Firebase values below are the *public client* identifiers that ship inside
the NeurIPS mobile app binary. They are not secrets: any copy of the app, on any
device, carries the same values, and Firebase enforces all access server-side
through Security Rules. They are included as defaults only so the tool works out
of the box. Your personal credentials (refresh token, DRF token) are NOT stored
here — they come from the environment at runtime and never belong in the repo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Config:
    # --- Public Firebase client config (from the app; not secret) ---
    firebase_api_key: str = field(
        default_factory=lambda: _env(
            "NEURIPS_FIREBASE_API_KEY", "AIzaSyBijjVAMaIfaEfqYutnx3pypqx74U086ZI"
        )
    )
    firebase_project_id: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_PROJECT_ID", "neurips-e8ba7")
    )
    storage_bucket: str = field(
        default_factory=lambda: _env(
            "NEURIPS_STORAGE_BUCKET", "neurips-e8ba7.firebasestorage.app"
        )
    )

    # --- Your personal credentials (keep out of version control) ---
    # A Firebase refresh token for your attendee account. The server exchanges it
    # for short-lived ID tokens as needed. See docs/AUTH.md for how to obtain it.
    firebase_refresh_token: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_REFRESH_TOKEN")
    )
    # Alternatively, a one-shot Firebase custom token (from the app's backend).
    firebase_custom_token: str = field(
        default_factory=lambda: _env("NEURIPS_FIREBASE_CUSTOM_TOKEN")
    )
    # Optional: email + password, if your account was provisioned with one.
    email: str = field(default_factory=lambda: _env("NEURIPS_EMAIL"))
    password: str = field(default_factory=lambda: _env("NEURIPS_PASSWORD"))

    # The Django REST (neurips.cc) token: "Authorization: Token <...>".
    # If omitted, the server tries to obtain one via the request-tokens endpoint.
    drf_token: str = field(default_factory=lambda: _env("NEURIPS_DRF_TOKEN"))

    # --- Behaviour / safety ---
    conference_year: str = field(
        default_factory=lambda: _env("NEURIPS_YEAR", "2026")
    )
    # Firestore collection that holds attendee profiles. Empty = auto-discover.
    directory_collection: str = field(
        default_factory=lambda: _env("NEURIPS_DIRECTORY_COLLECTION")
    )
    # Hard cap on how many directory rows any single call may return.
    max_results: int = field(
        default_factory=lambda: int(_env("NEURIPS_MAX_RESULTS", "50") or "50")
    )
    # Minimum seconds between outbound upstream requests (basic politeness).
    min_request_interval: float = field(
        default_factory=lambda: float(_env("NEURIPS_MIN_REQUEST_INTERVAL", "0.3") or "0.3")
    )
    # Where to cache tokens + the public schedule between runs.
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
    def has_firebase_auth(self) -> bool:
        return bool(
            self.firebase_refresh_token
            or self.firebase_custom_token
            or (self.email and self.password)
        )

    def candidate_collections(self) -> list[str]:
        """Collection names to probe when directory_collection is unset."""
        if self.directory_collection:
            return [self.directory_collection]
        return [
            "users",
            "attendees",
            "profiles",
            "user_profiles",
            "userProfiles",
            "directory",
            "people",
            "attendee_profiles",
        ]
