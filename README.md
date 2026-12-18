# Music Catalog API

A small read-only REST API serving artists, albums, and songs. Built with FastAPI and SQLite.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Needed if the real music_catalog.json is not present:
python scripts/generate_catalog.py --artists 25 --out data/music_catalog.json

export API_KEY="add-api-key"
export CORS_ORIGINS="http://localhost:5173"
uvicorn app.main:app --reload
```

Interactive docs: http://localhost:8000/docs (click **Authorize** and enter the key).

Run the tests: `python -m pytest -q`

## Endpoints

All endpoints require an `X-API-Key` header, except `/health`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/artists?q=&limit=&offset=` | Browse artists (optional name filter), paginated |
| GET | `/artists/{id}` | One artist |
| GET | `/artists/{id}/albums` | Albums for an artist |
| GET | `/albums/{id}` | One album |
| GET | `/albums/{id}/songs` | Songs on an album, in track order |
| GET | `/songs?q=<title>&limit=&offset=` | Search songs by title; results include album and artist names |
| GET | `/health` | Unauthenticated liveness check for the host |

```bash
curl -H "X-API-Key: $API_KEY" "https://YOUR-API-URL/songs?q=midnight"
```

List endpoints return `{ total, limit, offset, items }`. Nested endpoints (`/artists/{id}/albums`, `/albums/{id}/songs`) also return the parent so a frontend can render a heading without a second request.

## Key decisions

- **FastAPI**: typed validation, automatic `/docs`, and a clean dependency system for auth.
- **SQLite**: the data is small and read-only, so a single file is enough and there is no extra service to deploy. At larger scale I would move to Postgres; the queries are plain SQL and would port directly.
- **Rebuilt on startup**: free hosts often have ephemeral disks, so `app/loader.py` rebuilds `catalog.db` from the JSON at every boot. The swap is atomic (build to a temp file, then rename). Set `REBUILD_DB=0` to skip it.
- **Read-only DB connections**: the API opens SQLite with `mode=ro`, so no request can modify data.
- **API key**: checked via the `X-API-Key` header with a constant-time comparison. The key comes from the `API_KEY` environment variable and the app refuses to start without it (fail closed). It is never committed.
- **SQL injection**: all queries are parameterized. `LIKE` wildcards in user search input (`%`, `_`) are escaped so they match literally.
- **Pagination**: `limit` defaults to 50 and is capped at 200.
- **CORS**: restricted to the origins in `CORS_ORIGINS`, GET only.
- **Indexes**: on foreign keys and on song/artist titles (case-insensitive).
- **Search**: substring `LIKE`, which is fine at this size. SQLite FTS5 would be the next step for ranking and speed.

## Known limitations / future improvements

- A single shared API key has no per-user identity, rate limiting, or rotation. In production I would use per-client keys (stored hashed) plus rate limiting.
- A key embedded in a static frontend is visible to anyone using dev tools. A backend proxy or real user auth would fix that.
- Free hosts may sleep when idle, so the first request after a pause can be slow.
- The loader assumes the nested artists → albums → songs shape. If the supplied JSON differs, only `_iter_records` in `app/loader.py` needs to change.

## Deployment (Render)

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment variables: `API_KEY`, `CORS_ORIGINS` (your frontend URL, e.g. `https://username.github.io`)
- Health check path: `/health`
- Commit `data/music_catalog.json` so the deployed app can build the DB.
