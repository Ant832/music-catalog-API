"""Load music_catalog.json into SQLite.

Expected shape (nested), which is what scripts/generate_catalog.py produces:

    {"artists": [{"id", "name", ..., "albums": [{"id", "title", ..., "songs": [{"id", "title", ...}]}]}]}

For alternative JSON shapes, this is the ONLY
file that should need to change. See `_iter_records` below.
"""
import json
import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE artists (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    genre TEXT
);

CREATE TABLE albums (
    id           INTEGER PRIMARY KEY,
    artist_id    INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    release_year INTEGER
);

CREATE TABLE songs (
    id               INTEGER PRIMARY KEY,
    album_id         INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
    title            TEXT NOT NULL,
    track_number     INTEGER,
    duration_seconds INTEGER
);

CREATE INDEX idx_albums_artist ON albums(artist_id);
CREATE INDEX idx_songs_album   ON songs(album_id);
CREATE INDEX idx_songs_title   ON songs(title COLLATE NOCASE);
CREATE INDEX idx_artists_name  ON artists(name COLLATE NOCASE);
"""


def _iter_records(data: dict):
    """Yield (artists, albums, songs) row tuples from the nested JSON.

    Adapt here if the schema differs (e.g. flat lists with foreign keys,
    different key names, or ids that need to be generated).
    """
    artists, albums, songs = [], [], []
    for artist in data["artists"]:
        artists.append((artist["id"], artist["name"], artist.get("genre")))
        for album in artist.get("albums", []):
            albums.append((album["id"], artist["id"], album["title"], album.get("release_year")))
            for i, song in enumerate(album.get("songs", []), start=1):
                songs.append((
                    song["id"], album["id"], song["title"],
                    song.get("track_number", i), song.get("duration_seconds"),
                ))
    return artists, albums, songs


def build_database(json_path: str | Path, db_path: str | Path) -> dict:
    """(Re)build the SQLite database from scratch. Returns row counts."""
    json_path, db_path = Path(json_path), Path(db_path)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    artists, albums, songs = _iter_records(data)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(db_path.suffix + ".tmp")
    tmp_path.unlink(missing_ok=True)

    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO artists VALUES (?,?,?)", artists)
        conn.executemany("INSERT INTO albums VALUES (?,?,?,?)", albums)
        conn.executemany("INSERT INTO songs VALUES (?,?,?,?,?)", songs)
        conn.commit()
    finally:
        conn.close()

    tmp_path.replace(db_path)  # atomic swap so a half-built DB is never served
    return {"artists": len(artists), "albums": len(albums), "songs": len(songs)}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Build catalog.db from music_catalog.json")
    p.add_argument("--json", default="data/music_catalog.json")
    p.add_argument("--db", default="catalog.db")
    args = p.parse_args()
    counts = build_database(args.json, args.db)
    print(f"Built {args.db}: {counts}")
