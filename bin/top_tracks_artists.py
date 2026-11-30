#!/usr/bin/env python3
"""Artists in my top tracks, blended from short- and medium-term windows.

spotify_player's CLI has no time_range option for top tracks, so this asks
the Web API directly for /me/top/tracks in short_term (about four weeks) and
medium_term (about six months), 50 each, and blends them: each artist's
weight is 0.5 * (times they appear in short-term) + 0.5 * (times they appear
in medium-term). A long-only favourite therefore doesn't show up here at all,
which is intentional - that reach is what the separate `artists` signal
(bin/top_artists.py) already covers with its own long_term window.

It borrows the login spotify_player already holds, the same way
bin/top_artists.py does - see that file's docstring for the token details.
"""

import datetime
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("SPOTIFY_PLAYER_CACHE", os.path.expanduser("~/.cache/spotify-player"))
DEFAULT_CLIENT = "d420a117a32841c2b3474932e49fb54b"
WINDOWS = {"short_term": 0.5, "medium_term": 0.5}


def skip(why):
    print(f"top tracks: skipped, {why}", file=sys.stderr)
    sys.exit(0)


def token():
    files = [os.path.join(CACHE, f"{DEFAULT_CLIENT}_token.json")]
    files += sorted(glob.glob(os.path.join(CACHE, "*_token.json")))
    for path in files:
        if not os.path.exists(path):
            continue
        try:
            t = json.load(open(path))
            access = t["access_token"]
            expires = t.get("expires_at")
        except (ValueError, KeyError):
            continue
        if expires:
            stamp = re.sub(r"(\.\d{6})\d+", r"\1", expires.replace("Z", "+00:00"))
            when = datetime.datetime.fromisoformat(stamp)
            if when <= datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=30):
                continue
        return access
    return None


def get(url, access):
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:
                time.sleep(int(e.headers.get("Retry-After", 5 * 2 ** attempt)))
                continue
            raise


def main():
    out = os.path.join(root, f"top_tracks_artists_{datetime.date.today().isoformat()}.md")
    if not os.path.isdir(CACHE):
        skip(f"no spotify_player cache at {CACHE}")
    access = token()
    if not access:
        skip("no unexpired spotify_player token (run any spotify_player command first)")

    weighted = {}
    try:
        for window, window_weight in WINDOWS.items():
            data = get(f"https://api.spotify.com/v1/me/top/tracks?time_range={window}&limit=50", access)
            for track in data.get("items", []):
                for artist in track.get("artists", []):
                    name = artist["name"]
                    weighted[name] = weighted.get(name, 0) + window_weight
            time.sleep(0.5)
    except urllib.error.HTTPError as e:
        skip(f"Spotify answered {e.code} for top tracks")
    except (urllib.error.URLError, ValueError, KeyError) as e:
        skip(f"could not read top tracks ({e})")

    ranked = sorted(weighted.items(), key=lambda kv: (-kv[1], kv[0]))
    with open(out, "w", encoding="utf-8") as f:
        for name, n in ranked:
            f.write(f"{n:g}x  {name}\n")
    print(f"{len(ranked)} artists -> {out}")


if __name__ == "__main__":
    main()
