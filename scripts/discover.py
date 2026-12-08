#!/usr/bin/env python3
"""One-shot helper: authenticate, then probe the Firebase backend.

Run this after setting your credentials (see docs/AUTH.md) to confirm that your
session works and to discover which Firestore collection holds the directory and
what fields it has. It prints a small, non-sensitive summary.

    uv run python scripts/discover.py
"""

from __future__ import annotations

import json
import sys

from neurips_mcp.config import Config
from neurips_mcp.firebase import FirebaseAuth, FirebaseError
from neurips_mcp.firestore import FirestoreClient


def main() -> int:
    cfg = Config()
    if not cfg.has_firebase_auth:
        print("No credentials set. See docs/AUTH.md.", file=sys.stderr)
        return 2

    auth = FirebaseAuth(cfg.firebase_api_key)
    if cfg.firebase_refresh_token:
        auth.with_refresh_token(cfg.firebase_refresh_token)
    elif cfg.firebase_custom_token:
        auth.with_custom_token(cfg.firebase_custom_token)
    else:
        auth.with_password(cfg.email, cfg.password)

    try:
        token = auth.id_token()
    except FirebaseError as e:
        print(f"Sign-in failed: {e}", file=sys.stderr)
        return 1
    print(f"Signed in. Firebase UID: {auth.local_id}")

    fs = FirestoreClient(cfg.firebase_project_id, lambda: token)
    candidates = cfg.candidate_collections()
    print(f"Probing collections: {candidates}")
    found = fs.discover_collection(candidates)
    if not found:
        print("No readable attendee collection found among candidates.")
        print("Set NEURIPS_DIRECTORY_COLLECTION if you know the name.")
        return 0

    print(f"\nDirectory collection: {found}")
    sample = fs.list_documents(found, page_size=3, max_docs=3)
    fields: set[str] = set()
    for row in sample:
        fields.update(k for k in row if not k.startswith("_"))
    print(f"Fields seen: {sorted(fields)}")
    if sample:
        redacted = {
            k: ("<...>" if k not in ("_id", "pronouns") else v)
            for k, v in sample[0].items()
        }
        print("Example document shape:")
        print(json.dumps(redacted, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
