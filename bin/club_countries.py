#!/usr/bin/env python3
"""Country of origin for every artist on the album club playlist, via
MusicBrainz's area/country field - Spotify's own API carries no such field.

Cached in club_artist_countries.json so a weekly run only looks up names not
already resolved; MusicBrainz rate-limits to about one request a second.
club_countries_override.txt (name|country, ISO 3166-1 alpha-2) corrects a
match MusicBrainz gets wrong, or supplies one it has no area for at all, and
always wins over the cache.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(root, "club_artist_countries.json")
UA = "spotify_data album club (github.com/johnofsydney/spotify_data)"


def club_names():
    albums_path = os.path.join(root, "albums.json")
    club_name = "Elderly Gents Album Club"
    if os.path.exists(albums_path):
        club_name = json.load(open(albums_path)).get("exclude_playlist", club_name)
    weights_path = os.path.join(root, "playlist_weights.json")
    if not os.path.exists(weights_path):
        return []
    weights = json.load(open(weights_path))
    club_id = next((pid for pid, v in weights.items() if v.get("name") == club_name), None)
    if not club_id:
        return []
    playlist_path = os.path.join(root, "cache", "playlists", f"{club_id}.json")
    if not os.path.exists(playlist_path):
        return []
    names = set()
    for t in json.load(open(playlist_path))["tracks"]:
        for a in t["artists"]:
            names.add(a["name"])
    return sorted(names)


class Busy(Exception):
    """MusicBrainz's "currently busy" response - transient, retry later."""


def lookup(name):
    url = "https://musicbrainz.org/ws/2/artist/?" + urllib.parse.urlencode(
        {"query": f'artist:"{name}"', "fmt": "json", "limit": 3})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 503 or attempt == 3:
                raise Busy(f"HTTP {e.code}") from e
            time.sleep(5 * (attempt + 1))
            continue
        if "error" not in data:
            break
        if attempt == 3:
            raise Busy(data["error"])
        time.sleep(5 * (attempt + 1))
    candidates = data.get("artists", [])
    exact = [a for a in candidates if a.get("name", "").lower() == name.lower() and a.get("country")]
    for a in exact or candidates:
        if a.get("country"):
            return a["country"]
    return None


def load_overrides():
    path = os.path.join(root, "club_countries_override.txt")
    overrides = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "|" not in line:
                continue
            name, country = line.split("|", 1)
            overrides[name.strip()] = country.strip()
    return overrides


def main():
    cache = json.load(open(OUT)) if os.path.exists(OUT) else {}
    overrides = load_overrides()
    names = club_names()
    looked_up = 0
    for name in names:
        if name in overrides or name in cache:
            continue
        try:
            cache[name] = lookup(name)
        except Busy as e:
            print(f"club_countries: {name}: {e} - will retry next run", file=sys.stderr)
        except Exception as e:
            print(f"club_countries: {name}: {e}", file=sys.stderr)
        looked_up += 1
        time.sleep(1.5)
    cache.update(overrides)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print(f"{len(names)} artists, {looked_up} looked up -> {OUT}")


if __name__ == "__main__":
    main()
