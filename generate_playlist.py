#!/usr/bin/env python3
"""Scans the songs folder and writes songs/playlist.json.

Usage: python generate_playlist.py [songs-folder]   (default: ./songs)
"""
import json
import re
import sys
from pathlib import Path

AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".flac", ".weba"}


def natural_key(name):
    # Sorts "Track 2" before "Track 10", ignoring case
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "songs").resolve()
    if not folder.is_dir():
        sys.exit(f"Folder not found: {folder}")

    files = sorted(
        (f.name for f in folder.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS),
        key=natural_key,
    )

    out = folder / "playlist.json"
    out.write_text(json.dumps([{"file": f} for f in files], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(files)} songs to {out}")


if __name__ == "__main__":
    main()