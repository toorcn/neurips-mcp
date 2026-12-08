"""Smoke tests that need no credentials and no network."""

from neurips_mcp.config import Config
from neurips_mcp.firestore import document_to_dict, _encode
from neurips_mcp.schedule import _normalise, _public
from neurips_mcp.server import build


def test_build_server():
    mcp = build(Config())
    assert mcp.name == "neurips"


def test_config_candidates_default():
    cfg = Config(directory_collection="")
    assert "users" in cfg.candidate_collections()


def test_config_candidates_override():
    cfg = Config(directory_collection="people")
    assert cfg.candidate_collections() == ["people"]


def test_firestore_decode():
    doc = {
        "name": "projects/p/databases/(default)/documents/users/abc",
        "fields": {
            "name": {"stringValue": "Ada Lovelace"},
            "visible": {"booleanValue": True},
            "tags": {"arrayValue": {"values": [{"stringValue": "ml"}]}},
        },
    }
    out = document_to_dict(doc)
    assert out["name"] == "Ada Lovelace"
    assert out["visible"] is True
    assert out["tags"] == ["ml"]
    assert out["_id"] == "abc"


def test_firestore_encode():
    assert _encode(True) == {"booleanValue": True}
    assert _encode(3) == {"integerValue": "3"}
    assert _encode("x") == {"stringValue": "x"}


def test_schedule_normalise_and_search_string():
    raw = [
        {
            "id": 1,
            "name": "Scaling Laws",
            "authors": [{"fullname": "Jane Doe"}],
            "abstract": "We study scaling.",
            "topic": "Deep Learning",
        }
    ]
    items = _normalise(raw)
    assert "scaling laws" in items[0]["_hay"]
    assert items[0]["_authors"] == "Jane Doe"
    pub = _public(items[0])
    assert pub["title"] == "Scaling Laws"
    assert pub["authors"] == "Jane Doe"
