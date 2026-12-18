import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.generate_catalog import generate  # noqa: E402
import json  # noqa: E402

KEY = "test-key"
HEADERS = {"X-API-Key": KEY}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("catalog")
    json_path = tmp / "catalog.json"
    json_path.write_text(json.dumps(generate(10, seed=1)))
    os.environ.update(API_KEY=KEY, CATALOG_JSON=str(json_path), DB_PATH=str(tmp / "test.db"))
    # Import after env is set because main.py reads paths at import time.
    for mod in [m for m in sys.modules if m.startswith("app")]:
        del sys.modules[mod]
    from app.main import app
    with TestClient(app) as c:  # context manager runs lifespan (builds DB)
        yield c


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/artists", "/artists/1", "/artists/1/albums",
                                  "/albums/1", "/albums/1/songs", "/songs?q=a"])
def test_requires_key(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"X-API-Key": "wrong"}).status_code == 401


def test_browse_flow(client):
    artists = client.get("/artists", headers=HEADERS).json()
    assert artists["total"] == 10
    artist_id = artists["items"][0]["id"]

    albums = client.get(f"/artists/{artist_id}/albums", headers=HEADERS).json()
    assert albums["artist"]["id"] == artist_id
    assert albums["items"]

    album_id = albums["items"][0]["id"]
    songs = client.get(f"/albums/{album_id}/songs", headers=HEADERS).json()
    assert songs["album"]["id"] == album_id
    tracks = [s["track_number"] for s in songs["items"]]
    assert tracks == sorted(tracks)


def test_search_is_case_insensitive_and_joined(client):
    r = client.get("/songs", params={"q": "MIDNIGHT"}, headers=HEADERS).json()
    assert r["total"] > 0
    for item in r["items"]:
        assert "midnight" in item["title"].lower()
        assert item["artist_name"] and item["album_title"]


def test_search_escapes_wildcards(client):
    r = client.get("/songs", params={"q": "%"}, headers=HEADERS).json()
    assert r["total"] == 0  # a literal % must not match everything


def test_search_requires_query(client):
    assert client.get("/songs", headers=HEADERS).status_code == 422


def test_pagination(client):
    r = client.get("/artists", params={"limit": 3, "offset": 2}, headers=HEADERS).json()
    assert len(r["items"]) == 3 and r["total"] == 10
    assert client.get("/artists", params={"limit": 9999}, headers=HEADERS).status_code == 422


def test_404s(client):
    assert client.get("/artists/999999", headers=HEADERS).status_code == 404
    assert client.get("/albums/999999/songs", headers=HEADERS).status_code == 404
