"""Client for the NeurIPS app's chat backend — Stream Chat (getstream.io).

The app uses Stream Chat for every conversation: announcement channels, the
"community" group channels, and 1:1 direct messages. All of them are channels of
type ``messaging`` on team ``neurips``.

Auth is a per-user JWT (the ``streamchat_token`` in the request-tokens bundle),
sent as::

    Authorization: <jwt>
    stream-auth-type: jwt

plus the app's public Stream key as the ``api_key`` query param on every call.
Because it is a *user* token, the server infers the acting user from the token —
you can only ever see and act as that one signed-in user, exactly like the app.

Endpoints used (all observed from the app's own traffic, or the documented
Stream REST API):

  * POST /channels                              — query your channels
  * POST /channels/{type}/query                 — resolve/open a distinct DM
  * POST /channels/{type}/{id}/query            — read one channel's messages
  * POST /channels/{type}/{id}/message          — send a message  (WRITE)
  * GET  /unread                                — unread counts

Reading is safe and side-effect-free. Sending (and opening a brand-new distinct
DM, which creates the channel) is a real action taken as you — it is gated behind
an explicit ``confirm`` flag in the MCP tool layer.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

BASE = "https://chat.stream-io-api.com"
CHANNEL_TYPE = "messaging"


def summarise_message(m: dict) -> dict:
    """Trim a raw Stream message to the fields worth showing."""
    user = m.get("user") or {}
    return {
        "id": m.get("id"),
        "text": m.get("text"),
        "from": user.get("name") or user.get("id"),
        "from_id": user.get("id"),
        "created_at": m.get("created_at"),
        "type": m.get("type"),
        "attachments": len(m.get("attachments") or []),
    }


def summarise_channel(entry: dict, me: str | None = None) -> dict:
    """Trim a raw queryChannels entry to a conversation summary."""
    ch = entry.get("channel") or {}
    members = [
        (mem.get("user") or {}).get("id") or mem.get("user_id")
        for mem in (entry.get("members") or [])
    ]
    others = [m for m in members if m and m != me]
    is_dm = ch.get("member_count") == 2
    msgs = entry.get("messages") or []
    return {
        "id": ch.get("id"),
        "cid": ch.get("cid"),
        "name": (ch.get("name") or "").strip() or None,
        "kind": "dm" if is_dm else "group",
        "member_count": ch.get("member_count"),
        "other_members": others if is_dm else None,
        "last_message_at": ch.get("last_message_at"),
        "last_message": summarise_message(msgs[-1]) if msgs else None,
    }


class StreamChatError(RuntimeError):
    pass


class StreamChatClient:
    def __init__(
        self,
        api_key: str,
        user_token: str,
        user_id: str,
        *,
        user_agent: str = "neurips-mcp",
        client: httpx.Client | None = None,
        min_interval: float = 0.3,
    ):
        if not (api_key and user_token):
            raise StreamChatError("Stream chat needs api_key and user_token.")
        self._key = api_key
        self._token = user_token
        self.user_id = user_id
        self._ua = user_agent
        self._client = client or httpx.Client(timeout=30.0)
        self._min_interval = min_interval
        self._last = 0.0

    # -- plumbing --------------------------------------------------------
    def _throttle(self) -> None:
        wait = self._min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _headers(self) -> dict:
        return {
            "Authorization": self._token,
            "stream-auth-type": "jwt",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self._ua,
            "X-Stream-Client": self._ua,
        }

    def _request(self, method: str, path: str, body: dict | None = None) -> Any:
        self._throttle()
        try:
            r = self._client.request(
                method,
                f"{BASE}{path}",
                headers=self._headers(),
                params={"api_key": self._key},
                json=body if body is not None else None,
            )
        except httpx.HTTPError as e:  # network
            raise StreamChatError(f"Stream request failed: {e}") from e
        if r.status_code >= 400:
            detail = r.text[:300]
            if r.status_code in (401, 403):
                raise StreamChatError(
                    "Stream chat rejected the token (expired or wrong scope). "
                    f"Refresh your bundle. [{r.status_code}] {detail}"
                )
            raise StreamChatError(f"Stream error [{r.status_code}]: {detail}")
        return r.json()

    # -- reads -----------------------------------------------------------
    def query_channels(
        self,
        filters: dict,
        *,
        limit: int = 30,
        message_limit: int = 0,
        sort: list[dict] | None = None,
    ) -> list[dict]:
        body = {
            "filter_conditions": filters,
            "sort": sort or [{"field": "last_message_at", "direction": -1}],
            "state": True,
            "watch": False,
            "presence": False,
            "limit": limit,
            "message_limit": message_limit,
        }
        return self._request("POST", "/channels", body).get("channels", [])

    def list_conversations(self, limit: int = 30) -> list[dict]:
        """Your messaging channels (groups + DMs), most recent first."""
        chans = self.query_channels(
            {"type": CHANNEL_TYPE, "members": {"$in": [self.user_id]}},
            limit=limit,
            message_limit=1,
        )
        return [summarise_channel(c, self.user_id) for c in chans]

    def read_channel(self, channel_id: str, message_limit: int = 30) -> dict:
        """Read one channel (by its id) and its recent messages."""
        body = {"state": True, "watch": False, "presence": False,
                "messages": {"limit": message_limit}}
        data = self._request(
            "POST", f"/channels/{CHANNEL_TYPE}/{channel_id}/query", body
        )
        return {
            "channel": summarise_channel(data, self.user_id),
            "messages": [summarise_message(m) for m in data.get("messages", [])],
        }

    def find_dm(self, other_id: str) -> dict | None:
        """Find an existing 1:1 DM with ``other_id`` *without* creating it.

        Stream has no read-only "peek" for a distinct channel (querying one by
        members creates it), so we scan the channels you already belong to and
        pick the 2-member one whose membership is exactly {you, other}."""
        mine = self.query_channels(
            {"type": CHANNEL_TYPE, "members": {"$in": [self.user_id]}},
            limit=100,
            message_limit=0,
        )
        for entry in mine:
            if (entry.get("channel") or {}).get("member_count") != 2:
                continue
            ids = {
                (mem.get("user") or {}).get("id") or mem.get("user_id")
                for mem in (entry.get("members") or [])
            }
            if ids == {self.user_id, other_id}:
                return entry
        return None

    def read_dm(self, other_id: str, message_limit: int = 30) -> dict:
        """Read the 1:1 DM thread with ``other_id`` (empty if none exists yet)."""
        found = self.find_dm(other_id)
        if not found:
            return {"exists": False, "with": other_id, "messages": []}
        channel_id = (found.get("channel") or {}).get("id")
        out = self.read_channel(channel_id, message_limit=message_limit)
        out["exists"] = True
        return out

    def unread(self) -> dict:
        """Unread totals across your channels."""
        return self._request("GET", "/unread", None)

    # -- writes (gated at the tool layer) --------------------------------
    def open_dm(self, other_id: str, message_limit: int = 30) -> dict:
        """Resolve-or-create the distinct 1:1 channel with ``other_id``.

        Creating a distinct channel is a write: if none exists, Stream creates
        an (empty) channel that the other person can see."""
        body = {
            "data": {"members": [self.user_id, other_id]},
            "state": True,
            "watch": False,
            "presence": False,
            "messages": {"limit": message_limit},
        }
        return self._request("POST", f"/channels/{CHANNEL_TYPE}/query", body)

    def send_message(self, channel_id: str, text: str) -> dict:
        """Post a message to a channel by id (as the signed-in user)."""
        data = self._request(
            "POST",
            f"/channels/{CHANNEL_TYPE}/{channel_id}/message",
            {"message": {"text": text}},
        )
        return summarise_message(data.get("message", {}))

    def send_dm(self, other_id: str, text: str) -> dict:
        """Open (if needed) the 1:1 DM with ``other_id`` and post ``text``."""
        opened = self.open_dm(other_id, message_limit=0)
        channel_id = (opened.get("channel") or {}).get("id")
        if not channel_id:
            raise StreamChatError(f"Could not open a DM channel with {other_id}.")
        sent = self.send_message(channel_id, text)
        return {"channel_id": channel_id, "sent": sent}
