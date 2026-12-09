#!/usr/bin/env python3
"""Builds songs/playlist.json and downloads lyrics for each song.

For every audio file in the songs folder this script:
  * reads the duration, title and artist from the file's tags (needs `mutagen`),
    falling back to an "Artist - Title.mp3" style filename
  * fetches lyrics from LRCLIB (free, no API key) and saves them next to the songs:
        songs/lyrics/<song name>.txt   plain lyrics
        songs/lyrics/<song name>.lrc   time-synced lyrics, when available
  * optionally falls back to Genius if GENIUS_ACCESS_TOKEN is set (needs `lyricsgenius`)
  * writes songs/playlist.json with title, artist, duration and lyrics paths

Usage:
    pip install mutagen
    python generate_playlist.py [songs-folder] [--refresh] [--no-lyrics]

Lyrics already on disk are never overwritten, so you can hand-edit them.
Songs with no lyrics found are remembered in songs/lyrics/_not_found.json
so re-runs are fast; use --refresh to retry them.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import mutagen
except ImportError:
    mutagen = None

AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".flac", ".weba"}
LRCLIB = "https://lrclib.net/api"
USER_AGENT = "web-music-player-playlist-script/1.0"


def natural_key(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def title_artist_from_name(stem):
    stem = stem.replace("_", " ")
    m = re.match(r"^(.+?)\s+-\s+(.+)$", stem)
    return (m.group(2).strip(), m.group(1).strip()) if m else (stem.strip(), "")


def read_tags(path):
    """Returns (title, artist, duration_seconds); any value may be None."""
    if mutagen is None:
        return None, None, None
    try:
        audio = mutagen.File(path, easy=True)
        if audio is None:
            return None, None, None
        first = lambda key: (audio.get(key) or [None])[0]
        duration = round(audio.info.length, 1) if getattr(audio, "info", None) else None
        return first("title"), first("artist"), duration
    except Exception as e:
        print(f"  ! could not read tags: {e}")
        return None, None, None


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def fetch_lrclib(title, artist, duration):
    """Returns (plain, synced) strings; either may be None. Returns (None, None) if not found."""
    params = {"track_name": title, "artist_name": artist}
    if duration:
        params["duration"] = int(round(duration))
    hit = http_json(f"{LRCLIB}/get?{urllib.parse.urlencode(params)}")

    if not hit:  # looser search; pick the closest duration
        query = urllib.parse.urlencode({"track_name": title, "artist_name": artist})
        results = http_json(f"{LRCLIB}/search?{query}") or []
        results = [r for r in results if r.get("plainLyrics") or r.get("syncedLyrics")]
        if duration:
            results = [r for r in results if abs((r.get("duration") or 0) - duration) <= 5]
            results.sort(key=lambda r: abs((r.get("duration") or 0) - duration))
        hit = results[0] if results else None

    if not hit or hit.get("instrumental"):
        return None, None
    return hit.get("plainLyrics") or None, hit.get("syncedLyrics") or None


_genius = None


def fetch_genius(title, artist):
    """Optional fallback. Needs GENIUS_ACCESS_TOKEN and `pip install lyricsgenius`."""
    global _genius
    token = os.environ.get("GENIUS_ACCESS_TOKEN")
    if not token:
        return None
    if _genius is None:
        try:
            import lyricsgenius
        except ImportError:
            print("  ! GENIUS_ACCESS_TOKEN is set but lyricsgenius is not installed")
            _genius = False
            return None
        _genius = lyricsgenius.Genius(token, verbose=False, remove_section_headers=False)
    if _genius is False:
        return None
    song = _genius.search_song(title, artist)
    return song.lyrics if song else None


def main():
    ap = argparse.ArgumentParser(description="Build playlist.json and fetch lyrics.")
    ap.add_argument("folder", nargs="?", default="songs")
    ap.add_argument("--refresh", action="store_true", help="retry songs whose lyrics were not found before")
    ap.add_argument("--no-lyrics", action="store_true", help="only read durations and tags")
    args = ap.parse_args()

    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.exit(f"Folder not found: {folder}")
    if mutagen is None:
        print("Note: `mutagen` is not installed, so durations and tags will be missing. Run: pip install mutagen\n")

    lyrics_dir = folder / "lyrics"
    missing_file = lyrics_dir / "_not_found.json"
    missing = set()
    if missing_file.exists() and not args.refresh:
        missing = set(json.loads(missing_file.read_text(encoding="utf-8")))

    files = sorted(
        (f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS),
        key=lambda f: natural_key(f.name),
    )

    playlist, found, skipped = [], 0, []
    for f in files:
        tag_title, tag_artist, duration = read_tags(f)
        name_title, name_artist = title_artist_from_name(f.stem)
        title, artist = tag_title or name_title, tag_artist or name_artist

        entry = {"file": f.name, "title": title}
        if artist:
            entry["artist"] = artist
        if duration:
            entry["duration"] = duration

        txt, lrc = lyrics_dir / f"{f.stem}.txt", lyrics_dir / f"{f.stem}.lrc"
        print(f.name)

        if not args.no_lyrics and not txt.exists() and not lrc.exists() and f.name not in missing:
            if not artist:
                print("  - skipped lyrics: no artist (add a tag or name the file 'Artist - Title')")
            else:
                try:
                    plain, synced = fetch_lrclib(title, artist, duration)
                    if not (plain or synced):
                        plain = fetch_genius(title, artist)
                    if plain or synced:
                        lyrics_dir.mkdir(exist_ok=True)
                        if synced:
                            lrc.write_text(synced, encoding="utf-8")
                        if plain:
                            txt.write_text(plain, encoding="utf-8")
                        print("  + lyrics saved" + (" (synced)" if synced else ""))
                    else:
                        print("  - no lyrics found")
                        skipped.append(f.name)
                except Exception as e:
                    print(f"  ! lyrics lookup failed: {e}")  # network error: not recorded, retries next run
                time.sleep(0.3)  # be polite to the API

        if txt.exists():
            entry["lyrics"] = f"lyrics/{txt.name}"
            found += 1
        if lrc.exists():
            entry["syncedLyrics"] = f"lyrics/{lrc.name}"
            if "lyrics" not in entry:
                found += 1
        playlist.append(entry)

    if skipped:
        lyrics_dir.mkdir(exist_ok=True)
        missing_file.write_text(json.dumps(sorted(missing | set(skipped)), indent=2), encoding="utf-8")

    out = folder / "playlist.json"
    out.write_text(json.dumps(playlist, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(playlist)} songs to {out} ({found} with lyrics)")


if __name__ == "__main__":
    main()