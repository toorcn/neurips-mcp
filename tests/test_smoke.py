"""Smoke tests that need no credentials and no network."""

import httpx
import pytest

from neurips_mcp.algolia import AlgoliaClient
from neurips_mcp.config import Config
from neurips_mcp.directory import AttendeeDirectory, _normalise
from neurips_mcp.schedule import _normalise as sched_normalise, _public
from neurips_mcp.server import build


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
