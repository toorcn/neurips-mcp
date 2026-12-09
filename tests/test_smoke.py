"""Smoke tests that need no credentials and no network."""

import httpx
import pytest

from neurips_mcp.algolia import AlgoliaClient
from neurips_mcp.config import Config
from neurips_mcp.directory import AttendeeDirectory, _normalise
from neurips_mcp.schedule import _normalise as sched_normalise, _public
from neurips_mcp.server import build
from neurips_mcp.stream_chat import (
    StreamChatClient,
    StreamChatError,
    summarise_channel,
    summarise_message,
)


def test_build_server():
    mcp = build(Config())
    assert mcp.name == "neurips"


def test_config_defaults():
    cfg = Config()
    assert cfg.algolia_attendees_index  # defaulted
    assert cfg.conference_year


def test_directory_normalise():
    hit = {
        "objectID": "abc",
        "full_name": "Ada Lovelace",
        "institution": "Analytical Engine Co",
        "visible": True,
        "country": "UK",
    }
    out = _normalise(hit)
    assert out["id"] == "abc"
    assert out["name"] == "Ada Lovelace"
    assert out["affiliation"] == "Analytical Engine Co"
    assert out["visible"] is True


def test_directory_search_offline(monkeypatch):
    """search() filters affiliation client-side without hitting the network."""

    class FakeAlgolia:
        def query(self, index, query="", **kw):
            return {
                "hits": [
                    {"objectID": "1", "full_name": "A", "institution": "Google"},
                    {"objectID": "2", "full_name": "B", "institution": "Meta"},
                ],
                "nbHits": 2,
            }

    d = AttendeeDirectory(FakeAlgolia(), "attendees-prod", max_results=50)
    res = d.search(query="", affiliation="google", limit=10)
    assert len(res) == 1 and res[0]["name"] == "A"


def test_algolia_requires_keys():
    with pytest.raises(ValueError):
        AlgoliaClient("", "")


def test_directory_stream_id_passthrough_and_lookup():
    class FakeAlgolia:
        def query(self, index, query="", **kw):
            if 'objectID:"120923"' in (kw.get("filters") or ""):
                return {"hits": [{"objectID": "120923", "full_name": "Jack Min Ong",
                                   "streamchat_user_id": "jack-min-ong-he-him"}]}
            return {"hits": []}

    d = AttendeeDirectory(FakeAlgolia(), "attendees-prod")
    # A slug is returned as-is (no network needed).
    assert d.stream_id_for("jack-min-ong-he-him") == "jack-min-ong-he-him"
    # A numeric objectID resolves via the directory record.
    assert d.stream_id_for("120923") == "jack-min-ong-he-him"


def test_stream_summarisers():
    msg = {"id": "m1", "text": "hi", "type": "regular",
           "user": {"id": "jack-min-ong-he-him", "name": "Jack Min Ong"},
           "created_at": "2026-12-09T00:00:00Z"}
    s = summarise_message(msg)
    assert s["text"] == "hi" and s["from"] == "Jack Min Ong"

    entry = {
        "channel": {"id": "dmid", "cid": "messaging:dmid", "member_count": 2,
                    "last_message_at": "2026-12-09T00:00:00Z"},
        "members": [{"user": {"id": "hong-bing-sim"}},
                    {"user": {"id": "jack-min-ong-he-him"}}],
        "messages": [msg],
    }
    c = summarise_channel(entry, me="hong-bing-sim")
    assert c["kind"] == "dm"
    assert c["other_members"] == ["jack-min-ong-he-him"]
    assert c["last_message"]["text"] == "hi"


def test_stream_client_requires_credentials():
    with pytest.raises(StreamChatError):
        StreamChatClient("", "", "someone")


def test_send_dm_is_two_steps_open_then_send():
    """send_dm opens the distinct channel, then posts — and nothing else."""

    calls = []

    class FakeChat(StreamChatClient):
        def __init__(self):
            self.user_id = "hong-bing-sim"

        def open_dm(self, other_id, message_limit=30):
            calls.append(("open_dm", other_id))
            return {"channel": {"id": "generated-dm-id"}}

        def send_message(self, channel_id, text):
            calls.append(("send_message", channel_id, text))
            return {"id": "m1", "text": text, "from": self.user_id}

    out = FakeChat().send_dm("jack-min-ong-he-him", "hi Jack")
    assert out["channel_id"] == "generated-dm-id"
    assert calls == [
        ("open_dm", "jack-min-ong-he-him"),
        ("send_message", "generated-dm-id", "hi Jack"),
    ]


def test_schedule_normalise_and_public():
    raw = [
        {
            "id": 1,
            "name": "Scaling Laws",
            "authors": [{"fullname": "Jane Doe"}],
            "abstract": "We study scaling.",
            "topic": "Deep Learning",
        }
    ]
    items = sched_normalise(raw)
    assert "scaling laws" in items[0]["_hay"]
    pub = _public(items[0])
    assert pub["title"] == "Scaling Laws"
    assert pub["authors"] == "Jane Doe"
