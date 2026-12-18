"""Generate a sample music_catalog.json (nested: artists -> albums -> songs).

All names are randomly assembled fictional words, not real artists.
Deterministic for a given --seed so results are reproducible.

Usage:
    python scripts/generate_catalog.py --artists 25 --out data/music_catalog.json
"""
import argparse
import json
import random
from pathlib import Path

ARTIST_FIRST = ["Velvet", "Paper", "Neon", "Hollow", "Golden", "Static", "Midnight", "Copper",
                "Lunar", "Wild", "Silent", "Electric", "Crimson", "Quiet", "Broken", "Amber"]
ARTIST_SECOND = ["Foxes", "Harbor", "Echo", "Machine", "Tide", "Parade", "Garden", "Signal",
                 "Orchard", "Compass", "Lanterns", "Rivers", "Engine", "Wolves", "Atlas", "Kites"]
ALBUM_WORDS = ["Afterglow", "Wavelength", "Small Hours", "Overgrown", "Paper Moons", "Low Tide",
               "Daylight Savings", "Field Notes", "Glass Houses", "Slow Burn", "Northbound",
               "Open Water", "Soft Static", "Late Bloom", "Runaway", "Understory", "Fever Dream"]
SONG_A = ["Midnight", "Falling", "Golden", "Broken", "Quiet", "Burning", "Distant", "Fading",
          "Restless", "Hollow", "Bright", "Lonely", "Wandering", "Electric", "Gentle"]
SONG_B = ["Rain", "Highway", "Heart", "Skyline", "Letters", "Ghosts", "Summer", "Mirrors",
          "Fire", "Satellites", "Roads", "Dreams", "Shadows", "Waves", "Streets"]
SONG_TEMPLATES = [
    "{a} {b}", "{a} {b}", "The {b} Are {a}", "Chasing {b}", "{b} in the Dark",
    "Hold On to the {b}", "No More {b}", "{a} Like {b}", "Under {a} {b}",
]
GENRES = ["Indie Rock", "Synthpop", "Folk", "Electronic", "Jazz", "Ambient", "Alt Pop", "R&B"]


def make_name(rng, first, second, used):
    for _ in range(100):
        name = f"{rng.choice(first)} {rng.choice(second)}"
        if name not in used:
            used.add(name)
            return name
    name = f"{rng.choice(first)} {rng.choice(second)} {len(used)}"
    used.add(name)
    return name


def generate(num_artists: int, seed: int) -> dict:
    rng = random.Random(seed)
    used_artists: set[str] = set()
    artists = []
    album_id = 1
    song_id = 1

    for artist_id in range(1, num_artists + 1):
        albums = []
        used_albums: set[str] = set()
        for _ in range(rng.randint(1, 5)):
            title = rng.choice(ALBUM_WORDS)
            if title in used_albums:
                continue
            used_albums.add(title)
            songs = []
            used_songs: set[str] = set()
            for track in range(1, rng.randint(6, 14) + 1):
                for _ in range(20):
                    song_title = rng.choice(SONG_TEMPLATES).format(
                        a=rng.choice(SONG_A), b=rng.choice(SONG_B))
                    if song_title not in used_songs:
                        break
                used_songs.add(song_title)
                songs.append({
                    "id": song_id,
                    "title": song_title,
                    "track_number": track,
                    "duration_seconds": rng.randint(110, 420),
                })
                song_id += 1
            albums.append({
                "id": album_id,
                "title": title,
                "release_year": rng.randint(1995, 2025),
                "songs": songs,
            })
            album_id += 1
        artists.append({
            "id": artist_id,
            "name": make_name(rng, ARTIST_FIRST, ARTIST_SECOND, used_artists),
            "genre": rng.choice(GENRES),
            "albums": albums,
        })
    return {"artists": artists}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artists", type=int, default=25)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="data/music_catalog.json")
    args = p.parse_args()

    data = generate(args.artists, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    n_albums = sum(len(a["albums"]) for a in data["artists"])
    n_songs = sum(len(al["songs"]) for a in data["artists"] for al in a["albums"])
    print(f"Wrote {out}: {len(data['artists'])} artists, {n_albums} albums, {n_songs} songs")


if __name__ == "__main__":
    main()
