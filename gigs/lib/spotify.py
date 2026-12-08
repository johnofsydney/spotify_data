"""spotify_player from Python, paced and retried like sp() in bin/lib_spotify.sh.

The CLI's client id is shared by everyone who uses it, so bursts get 429s.
Calls are spaced by SPOTIFY_PACE seconds and a 429 is retried after 5, 10, 20…
seconds, up to SPOTIFY_RETRIES times. Any other failure raises.

A call is capped at 60s: a TCP connection left open across system sleep gets
no response and otherwise hangs forever, blocking the next scheduled run.
"""

import json
import os
import subprocess
import sys
import time


class SpotifyError(RuntimeError):
    pass


def call(*args):
    pace = float(os.environ.get("SPOTIFY_PACE", "0.5"))
    retries = int(os.environ.get("SPOTIFY_RETRIES", "6"))
    wait = 5
    for attempt in range(retries + 1):
        time.sleep(pace)
        try:
            p = subprocess.run(["spotify_player", *args], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise SpotifyError(f"spotify_player {' '.join(args)}: timed out after 60s")
        if p.returncode == 0:
            if not p.stdout.strip():
                return None
            try:
                # strict=False: spotify_player has put a raw control character
                # (seen once: a literal newline) inside a string value before,
                # which is otherwise well-formed JSON the standard loader
                # refuses outright.
                return json.loads(p.stdout, strict=False)
            except json.JSONDecodeError as e:
                raise SpotifyError(f"spotify_player {' '.join(args)}: malformed JSON output ({e})")
        transient = "429" in p.stderr or "json parse error" in p.stderr or "error sending request" in p.stderr
        if transient and attempt < retries:
            print(f"spotify: transient error, waiting {wait}s (retry {attempt + 1} of {retries}): {p.stderr.strip()}",
                  file=sys.stderr)
            time.sleep(wait)
            wait *= 2
            continue
        raise SpotifyError(f"spotify_player {' '.join(args)}: {p.stderr.strip()}")


def search_artists(query):
    """Artists from `spotify_player search`, as [{"id", "name"}]."""
    data = call("search", query) or {}
    found = data.get("artists", [])
    if isinstance(found, dict):  # tolerate a paged {"items": [...]} shape
        found = found.get("items", [])
    return [{"id": a.get("id"), "name": a.get("name")} for a in found if a.get("id")]


def artist(artist_id):
    """The same payload cache/artists holds: artist, top_tracks, related_artists, albums."""
    return call("get", "item", "-i", artist_id, "artist")
