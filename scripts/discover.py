#!/usr/bin/env python3
"""Verify your credentials end to end.

Set NEURIPS_BUNDLE_FILE (or the individual env vars) first — see docs/AUTH.md —
then run:

    uv run python scripts/discover.py

It checks the attendee directory (Algolia) and the notifications API (Django),
and prints a short, non-sensitive summary.
"""

from __future__ import annotations

import sys

from neurips_mcp.algolia import AlgoliaClient
from neurips_mcp.config import Config
from neurips_mcp.directory import AttendeeDirectory
from neurips_mcp.neurips_api import NeuripsAPI


def main() -> int:
    cfg = Config()
    print("directory configured:", cfg.has_directory)
    print("rest configured:     ", cfg.has_rest)

    if cfg.has_directory:
        client = AlgoliaClient(cfg.algolia_app_id, cfg.algolia_attendees_key)
        directory = AttendeeDirectory(client, cfg.algolia_attendees_index, cfg.max_results)
        try:
            total = directory.total()
            print(f"\nAttendee index '{cfg.algolia_attendees_index}': {total} visible profiles")
            sample = directory.search(limit=3)
            for p in sample:
                print(f"  - {p['name']} | {p['affiliation']}")
        except Exception as e:  # noqa: BLE001
            print(f"directory error: {e}", file=sys.stderr)
    else:
        print("\nNo Algolia attendee key — set NEURIPS_BUNDLE_FILE (see docs/AUTH.md).")

    if cfg.has_rest:
        api = NeuripsAPI(cfg.drf_token, user_agent=cfg.user_agent)
        try:
            notifs = api.notifications()
            print(f"\nNotifications: {notifs.get('count', '?')} total, "
                  f"{notifs.get('unread_count', '?')} unread")
        except Exception as e:  # noqa: BLE001
            print(f"rest error: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
