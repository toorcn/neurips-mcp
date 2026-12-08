"""MCP server exposing NeurIPS conference data as tools.

Transports:
  * stdio (default)            — for local MCP clients (Claude Desktop, etc.)
  * streamable-http / sse      — for self-hosting (Docker); pass --transport http

Public tools (no credentials): search_papers, get_paper, programme_stats.
Authenticated tools (need a Firebase session): search_attendees, get_attendee,
list_notifications, whoami.
"""

from __future__ import annotations

import argparse
import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import __version__
from .config import Config
from .directory import AttendeeDirectory
from .firebase import FirebaseAuth, FirebaseError
from .firestore import FirestoreClient
from .neurips_api import NeuripsAPI
from .schedule import Schedule


class Services:
    """Lazily constructed clients, so public tools work without credentials."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.schedule = Schedule(cfg.conference_year, cfg.cache_dir, cfg.user_agent)
        self._auth: FirebaseAuth | None = None
        self._fs: FirestoreClient | None = None
        self._dir: AttendeeDirectory | None = None
        self._api: NeuripsAPI | None = None

    def auth(self) -> FirebaseAuth:
        if self._auth is None:
            if not self.cfg.has_firebase_auth:
                raise FirebaseError(
                    "This tool needs a signed-in attendee. Configure "
                    "NEURIPS_FIREBASE_REFRESH_TOKEN (see docs/AUTH.md)."
                )
            a = FirebaseAuth(self.cfg.firebase_api_key)
            if self.cfg.firebase_refresh_token:
                a.with_refresh_token(self.cfg.firebase_refresh_token)
            elif self.cfg.firebase_custom_token:
                a.with_custom_token(self.cfg.firebase_custom_token)
            else:
                a.with_password(self.cfg.email, self.cfg.password)
            a.id_token()  # validate up front
            self._auth = a
        return self._auth

    def firestore(self) -> FirestoreClient:
        if self._fs is None:
            self._fs = FirestoreClient(
                self.cfg.firebase_project_id,
                lambda: self.auth().id_token(),
                min_interval=self.cfg.min_request_interval,
            )
        return self._fs

    def directory(self) -> AttendeeDirectory:
        if self._dir is None:
            fs = self.firestore()
            coll = self.cfg.directory_collection or fs.discover_collection(
                self.cfg.candidate_collections()
            )
            if not coll:
                raise RuntimeError(
                    "Could not find a readable attendee collection. Set "
                    "NEURIPS_DIRECTORY_COLLECTION to the correct Firestore collection."
                )
            self._dir = AttendeeDirectory(fs, coll, self.cfg.max_results)
        return self._dir

    def api(self) -> NeuripsAPI:
        if self._api is None:
            api = NeuripsAPI(
                self.cfg.drf_token,
                user_agent=self.cfg.user_agent,
                min_interval=self.cfg.min_request_interval,
            )
            if not api.authenticated and self.cfg.has_firebase_auth:
                api.exchange_firebase_token(self.auth().id_token())
            self._api = api
        return self._api


def build(cfg: Config | None = None) -> MCPServer:
    cfg = cfg or Config()
    svc = Services(cfg)
    mcp = MCPServer("neurips", version=__version__)

    # ---- public programme tools ----------------------------------------
    @mcp.tool()
    def search_papers(query: str, limit: int = 20) -> list[dict]:
        """Search NeurIPS papers/posters by title, author, abstract or topic.

        No login required. Returns matching programme entries."""
        return svc.schedule.search(query, limit=min(limit, 50))

    @mcp.tool()
    def get_paper(paper_id: str) -> dict:
        """Fetch one programme entry by its id. No login required."""
        item = svc.schedule.get(paper_id)
        if not item:
            return {"error": f"No paper with id {paper_id}"}
        return item

    @mcp.tool()
    def programme_stats() -> dict:
        """How many programme entries are loaded, and for which year."""
        return {"year": cfg.conference_year, "entries": svc.schedule.count()}

    # ---- authenticated tools -------------------------------------------
    @mcp.tool()
    def whoami() -> dict:
        """Show the signed-in attendee's identity and which backends are reachable."""
        out: dict[str, Any] = {"authenticated": cfg.has_firebase_auth}
        try:
            out["firebase_uid"] = svc.auth().local_id
        except Exception as e:  # noqa: BLE001
            out["firebase_error"] = str(e)
        try:
            out["neurips_profile"] = svc.api().profile()
        except Exception as e:  # noqa: BLE001
            out["neurips_api_error"] = str(e)
        return out

    @mcp.tool()
    def search_attendees(
        query: str = "", affiliation: str = "", limit: int = 25
    ) -> list[dict]:
        """Search the attendee directory by name/bio and/or affiliation.

        Only visible profiles the signed-in attendee is allowed to see are
        returned. Capped by NEURIPS_MAX_RESULTS."""
        return svc.directory().search(query or None, affiliation or None, limit=limit)

    @mcp.tool()
    def get_attendee(attendee_id: str) -> dict:
        """Fetch a single attendee profile by id."""
        person = svc.directory().get(attendee_id)
        return person or {"error": f"No attendee {attendee_id} (or not visible to you)."}

    @mcp.tool()
    def list_notifications(page: int = 1) -> dict:
        """List your conference notifications/announcements."""
        return svc.api().notifications(page=page)

    @mcp.tool()
    def directory_collection() -> dict:
        """Report which Firestore collection is serving the attendee directory."""
        return {"collection": svc.directory().collection}

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="NeurIPS MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http", "sse"],
        default=os.environ.get("NEURIPS_TRANSPORT", "stdio"),
    )
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()

    cfg = Config()
    mcp = build(cfg)

    if args.transport == "stdio":
        mcp.run()
    else:
        transport = "streamable-http" if args.transport == "http" else "sse"
        mcp.run(transport=transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
