"""MCP server exposing NeurIPS conference data as tools.

Transports:
  * stdio (default)            — for local MCP clients (Claude Desktop, etc.)
  * streamable-http / sse      — for self-hosting (Docker); pass --transport http

Public tools (no credentials): search_papers, get_paper, programme_stats.
Authenticated tools (need the app's token bundle): search_attendees,
get_attendee, directory_stats, search_events, list_notifications, whoami.
"""

from __future__ import annotations

import argparse
import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import __version__
from .algolia import AlgoliaClient
from .config import Config
from .directory import AttendeeDirectory
from .neurips_api import NeuripsAPI
from .schedule import Schedule
from .stream_chat import StreamChatClient


class Services:
    """Lazily constructed clients, so public tools work without credentials."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.schedule = Schedule(cfg.conference_year, cfg.cache_dir, cfg.user_agent)
        self._dir: AttendeeDirectory | None = None
        self._events: AlgoliaClient | None = None
        self._api: NeuripsAPI | None = None
        self._chat: StreamChatClient | None = None

    def directory(self) -> AttendeeDirectory:
        if self._dir is None:
            if not self.cfg.has_directory:
                raise RuntimeError(
                    "Attendee search needs the app's Algolia credentials. Provide the "
                    "request-tokens bundle (NEURIPS_BUNDLE_FILE) — see docs/AUTH.md."
                )
            client = AlgoliaClient(
                self.cfg.algolia_app_id,
                self.cfg.algolia_attendees_key,
                min_interval=self.cfg.min_request_interval,
            )
            self._dir = AttendeeDirectory(
                client, self.cfg.algolia_attendees_index, self.cfg.max_results
            )
        return self._dir

    def events(self) -> AlgoliaClient:
        if self._events is None:
            if not (self.cfg.algolia_app_id and self.cfg.algolia_events_key):
                raise RuntimeError("Event search needs the app's Algolia credentials.")
            self._events = AlgoliaClient(
                self.cfg.algolia_app_id,
                self.cfg.algolia_events_key,
                min_interval=self.cfg.min_request_interval,
            )
        return self._events

    def api(self) -> NeuripsAPI:
        if self._api is None:
            if not self.cfg.has_rest:
                raise RuntimeError(
                    "This needs your Django token. Provide the request-tokens bundle "
                    "(NEURIPS_BUNDLE_FILE) or NEURIPS_DRF_TOKEN — see docs/AUTH.md."
                )
            self._api = NeuripsAPI(
                self.cfg.drf_token,
                user_agent=self.cfg.user_agent,
                min_interval=self.cfg.min_request_interval,
            )
        return self._api

    def chat(self) -> StreamChatClient:
        if self._chat is None:
            if not self.cfg.has_chat:
                raise RuntimeError(
                    "Messaging needs your Stream chat token. Provide the "
                    "request-tokens bundle (NEURIPS_BUNDLE_FILE) — see docs/AUTH.md."
                )
            self._chat = StreamChatClient(
                self.cfg.streamchat_api_key,
                self.cfg.streamchat_token,
                self.cfg.streamchat_user_id,
                user_agent=self.cfg.user_agent,
                min_interval=self.cfg.min_request_interval,
            )
        return self._chat


def build(cfg: Config | None = None) -> MCPServer:
    cfg = cfg or Config()
    svc = Services(cfg)
    mcp = MCPServer("neurips", version=__version__)

    # ---- public programme tools ----------------------------------------
    @mcp.tool()
    def search_papers(query: str, limit: int = 20) -> list[dict]:
        """Search NeurIPS papers/posters by title, author, abstract or topic.

        No login required."""
        return svc.schedule.search(query, limit=min(limit, 50))

    @mcp.tool()
    def get_paper(paper_id: str) -> dict:
        """Fetch one programme entry by its id. No login required."""
        return svc.schedule.get(paper_id) or {"error": f"No paper with id {paper_id}"}

    @mcp.tool()
    def programme_stats() -> dict:
        """How many programme entries are loaded, and for which year."""
        return {"year": cfg.conference_year, "entries": svc.schedule.count()}

    # ---- attendee directory (Algolia; visible attendees only) ----------
    @mcp.tool()
    def search_attendees(
        query: str = "", affiliation: str = "", limit: int = 25
    ) -> list[dict]:
        """Search the attendee directory by name and/or affiliation.

        Only attendees who opted to be visible are returned (enforced by the
        search key). Capped by NEURIPS_MAX_RESULTS."""
        return svc.directory().search(query or None, affiliation or None, limit=limit)

    @mcp.tool()
    def get_attendee(attendee_id: str) -> dict:
        """Fetch a single attendee by objectID or user_id."""
        return svc.directory().get(attendee_id) or {
            "error": f"No visible attendee {attendee_id}."
        }

    @mcp.tool()
    def directory_stats() -> dict:
        """How many visible attendees are in the directory."""
        return {"index": svc.directory().index, "visible_attendees": svc.directory().total()}

    # ---- event search (Algolia) ----------------------------------------
    @mcp.tool()
    def search_events(query: str, limit: int = 20) -> list[dict]:
        """Search the conference events index (talks, posters, socials)."""
        res = svc.events().query(
            cfg.algolia_events_index, query, hits_per_page=min(limit, 50)
        )
        return res.get("hits", [])

    # ---- neurips.cc REST -----------------------------------------------
    @mcp.tool()
    def list_notifications(page: int = 1) -> dict:
        """List your conference notifications/announcements."""
        return svc.api().notifications(page=page)

    # ---- messaging (Stream Chat) ---------------------------------------
    @mcp.tool()
    def list_conversations(limit: int = 30) -> list[dict]:
        """List your chat conversations (group channels and 1:1 DMs).

        Most recent first. Each entry has an ``id`` (use it with
        read_conversation), a ``kind`` ("dm" or "group"), the other members of a
        DM, and a preview of the last message. Read-only."""
        return svc.chat().list_conversations(limit=min(limit, 100))

    @mcp.tool()
    def read_conversation(channel_id: str, limit: int = 30) -> dict:
        """Read recent messages from one conversation by its channel id.

        Works for group channels and DMs you are a member of. Read-only."""
        return svc.chat().read_channel(channel_id, message_limit=min(limit, 100))

    @mcp.tool()
    def read_direct_messages(attendee: str, limit: int = 30) -> dict:
        """Read your 1:1 DM thread with a person. Read-only.

        ``attendee`` may be an attendee objectID / user_id (resolved via the
        directory) or a Stream user id directly. Returns ``exists: false`` with
        no messages if you have never DMed each other — nothing is created."""
        stream_id = svc.directory().stream_id_for(attendee)
        if not stream_id:
            return {"error": f"Could not resolve a chat id for '{attendee}'. "
                             "They may not be a visible attendee."}
        return svc.chat().read_dm(stream_id, message_limit=min(limit, 100))

    @mcp.tool()
    def chat_unread() -> dict:
        """Your unread-message totals across all conversations. Read-only."""
        u = svc.chat().unread()
        return {
            "total_unread_count": u.get("total_unread_count"),
            "total_unread_channels": len(u.get("channels", [])),
            "channels": [
                {"cid": c.get("channel_id") or c.get("cid"),
                 "unread": c.get("unread_count")}
                for c in u.get("channels", [])
            ],
        }

    @mcp.tool()
    def send_direct_message(attendee: str, text: str, confirm: bool = False) -> dict:
        """Send a 1:1 DM to a person, AS YOU. This is a real, visible action.

        ``attendee`` is an attendee objectID / user_id, or a Stream user id.
        Sending (and opening a new DM, which creates a channel the recipient can
        see) only happens when ``confirm=true`` is passed — otherwise this
        returns a preview of what *would* be sent, so a caller must deliberately
        opt in. Use sparingly and only with the operator's explicit go-ahead."""
        stream_id = svc.directory().stream_id_for(attendee)
        if not stream_id:
            return {"error": f"Could not resolve a chat id for '{attendee}'. "
                             "They may not be a visible attendee."}
        if not confirm:
            return {
                "preview": True,
                "would_send_to": stream_id,
                "text": text,
                "note": "No message was sent. Re-call with confirm=true to send.",
            }
        return svc.chat().send_dm(stream_id, text)

    @mcp.tool()
    def whoami() -> dict:
        """Report which backends are configured and reachable for this session."""
        out: dict[str, Any] = {
            "directory_configured": cfg.has_directory,
            "rest_configured": cfg.has_rest,
            "chat_configured": cfg.has_chat,
            "chat_user_id": cfg.streamchat_user_id or None,
            "year": cfg.conference_year,
        }
        if cfg.has_rest:
            try:
                out["signage"] = svc.api().signage_me()
            except Exception as e:  # noqa: BLE001
                out["rest_error"] = str(e)
        return out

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

    mcp = build(Config())
    if args.transport == "stdio":
        mcp.run()
    else:
        transport = "streamable-http" if args.transport == "http" else "sse"
        mcp.run(transport=transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
