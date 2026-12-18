"""Music Catalog API (FastAPI + SQLite).

Endpoints (all require an `X-API-Key` header except /health):
    GET /artists                      list artists (optional ?q= name filter)
    GET /artists/{id}                 one artist
    GET /artists/{id}/albums          albums for an artist
    GET /albums/{id}                  one album
    GET /albums/{id}/songs            songs on an album, in track order
    GET /songs?q=<title>              search songs by title (substring, case-insensitive)
    GET /health                       unauthenticated liveness check
"""
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Iterator

from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader

from .loader import build_database

BASE_DIR = Path(__file__).resolve().parent.parent
CATALOG_JSON = os.getenv("CATALOG_JSON", str(BASE_DIR / "data" / "music_catalog.json"))
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "catalog.db"))

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


# --- startup -----------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.getenv("API_KEY"):
        # Fail closed: never run an unprotected API because of a missing env var.
        raise RuntimeError("API_KEY environment variable is not set")
    # Free hosts often have ephemeral disks, so rebuild from the JSON on every start.
    # The dataset is small, so this takes milliseconds.
    if os.getenv("REBUILD_DB", "1") == "1" or not Path(DB_PATH).exists():
        build_database(CATALOG_JSON, DB_PATH)
    yield


app = FastAPI(title="Music Catalog API", version="1.0.0", lifespan=lifespan)

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET"],
    allow_headers=["X-API-Key"],
)


# --- security ----------------------------------------------------------------
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(key: str | None = Security(api_key_header)) -> None:
    expected = os.getenv("API_KEY", "")
    # compare_digest avoids leaking key contents through response timing
    if not key or not expected or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key",
                            headers={"WWW-Authenticate": "ApiKey"})


# --- database ----------------------------------------------------------------
def get_db() -> Iterator[sqlite3.Connection]:
    # Read-only connection: the API can never modify the catalog.
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def rows(cursor: sqlite3.Cursor) -> list[dict]:
    return [dict(r) for r in cursor.fetchall()]


def get_or_404(db: sqlite3.Connection, sql: str, id_: int, what: str) -> dict:
    row = db.execute(sql, (id_,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{what} {id_} not found")
    return dict(row)


Limit = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="Page size")
Offset = Query(0, ge=0, description="Items to skip")


# --- routes ------------------------------------------------------------------
@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


protected = [Depends(require_api_key)]


@app.get("/artists", dependencies=protected, tags=["artists"])
def list_artists(
    q: str | None = Query(None, min_length=1, max_length=100, description="Filter by artist name"),
    limit: int = Limit, offset: int = Offset,
    db: sqlite3.Connection = Depends(get_db),
):
    where, params = "", []
    if q:
        where, params = "WHERE name LIKE ? ESCAPE '\\'", [f"%{escape_like(q)}%"]
    total = db.execute(f"SELECT COUNT(*) FROM artists {where}", params).fetchone()[0]
    items = rows(db.execute(
        f"SELECT id, name, genre FROM artists {where} ORDER BY name COLLATE NOCASE LIMIT ? OFFSET ?",
        [*params, limit, offset]))
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/artists/{artist_id}", dependencies=protected, tags=["artists"])
def get_artist(artist_id: int, db: sqlite3.Connection = Depends(get_db)):
    return get_or_404(db, "SELECT id, name, genre FROM artists WHERE id = ?", artist_id, "Artist")


@app.get("/artists/{artist_id}/albums", dependencies=protected, tags=["artists"])
def list_artist_albums(artist_id: int, db: sqlite3.Connection = Depends(get_db)):
    artist = get_or_404(db, "SELECT id, name, genre FROM artists WHERE id = ?", artist_id, "Artist")
    albums = rows(db.execute(
        "SELECT id, artist_id, title, release_year FROM albums WHERE artist_id = ? "
        "ORDER BY release_year, title", (artist_id,)))
    return {"artist": artist, "items": albums}


@app.get("/albums/{album_id}", dependencies=protected, tags=["albums"])
def get_album(album_id: int, db: sqlite3.Connection = Depends(get_db)):
    return get_or_404(
        db, "SELECT id, artist_id, title, release_year FROM albums WHERE id = ?", album_id, "Album")


@app.get("/albums/{album_id}/songs", dependencies=protected, tags=["albums"])
def list_album_songs(album_id: int, db: sqlite3.Connection = Depends(get_db)):
    album = get_or_404(
        db, "SELECT id, artist_id, title, release_year FROM albums WHERE id = ?", album_id, "Album")
    songs = rows(db.execute(
        "SELECT id, album_id, title, track_number, duration_seconds FROM songs "
        "WHERE album_id = ? ORDER BY track_number", (album_id,)))
    return {"album": album, "items": songs}


@app.get("/songs", dependencies=protected, tags=["songs"])
def search_songs(
    q: str = Query(..., min_length=1, max_length=100, description="Title substring to search for"),
    limit: int = Limit, offset: int = Offset,
    db: sqlite3.Connection = Depends(get_db),
):
    pattern = f"%{escape_like(q)}%"
    total = db.execute(
        "SELECT COUNT(*) FROM songs WHERE title LIKE ? ESCAPE '\\'", (pattern,)).fetchone()[0]
    items = rows(db.execute(
        """
        SELECT s.id, s.title, s.track_number, s.duration_seconds,
               s.album_id, al.title AS album_title,
               ar.id AS artist_id, ar.name AS artist_name
        FROM songs s
        JOIN albums al ON al.id = s.album_id
        JOIN artists ar ON ar.id = al.artist_id
        WHERE s.title LIKE ? ESCAPE '\\'
        ORDER BY s.title COLLATE NOCASE, ar.name COLLATE NOCASE
        LIMIT ? OFFSET ?
        """, (pattern, limit, offset)))
    return {"total": total, "limit": limit, "offset": offset, "items": items}
