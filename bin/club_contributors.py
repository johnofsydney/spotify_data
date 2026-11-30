#!/usr/bin/env python3
"""Who added each album to the Elderly Gents Album Club playlist.

spotify_player's playlist export drops `added_by`, so this asks the Web API
directly for /v1/playlists/{id}/tracks, which carries it per track. An album
can have several tracks added separately (or by different people); this
keeps whoever added the earliest track as the album's contributor.

Borrows the login spotify_player already holds, the same way
bin/top_artists.py does - see that file's docstring for the token details.
Resolves each distinct added_by id to a display name via /v1/users/{id},
and labels the id in SPOTIFY_USER_ID (from .env) "John" since that is this
account's own id; every other id keeps its Spotify display name.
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
OUT = os.path.join(root, "club_contributors.json")
# Spotify display names, not account logins, so this is the one place they're spelled out.
RENAME = {"Rich Salmon": "Richard"}
CACHE = os.environ.get("SPOTIFY_PLAYER_CACHE", os.path.expanduser("~/.cache/spotify-player"))
DEFAULT_CLIENT = "d420a117a32841c2b3474932e49fb54b"


def skip(why):
    print(f"club contributors: skipped, {why}", file=sys.stderr)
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


def my_user_id():
    env_path = os.path.join(root, ".env")
    if not os.path.exists(env_path):
        return None
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*SPOTIFY_USER_ID\s*=\s*(.+?)\s*$", line)
            if m:
                return m.group(1).strip().strip('"').strip("'")
    return None


def club_playlist_id():
    albums_path = os.path.join(root, "albums.json")
    club_name = "Elderly Gents Album Club"
    if os.path.exists(albums_path):
        with open(albums_path, encoding="utf-8") as f:
            club_name = json.load(f).get("exclude_playlist", club_name)
    weights_path = os.path.join(root, "playlist_weights.json")
    with open(weights_path, encoding="utf-8") as f:
        weights = json.load(f)
    for pid, info in weights.items():
        if info.get("name") == club_name:
            return pid, club_name
    return None, club_name


def main():
    playlist_id, club_name = club_playlist_id()
    if not playlist_id:
        skip(f"no playlist named '{club_name}' in playlist_weights.json")
    if not os.path.isdir(CACHE):
        skip(f"no spotify_player cache at {CACHE}")
    access = token()
    if not access:
        skip("no unexpired spotify_player token (run any spotify_player command first)")

    fields = "items(added_at,added_by.id,track(id,album.id)),next"
    url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks?fields={fields}&limit=100"
    earliest = {}  # album id -> (added_at, user id)
    try:
        while url:
            data = get(url, access)
            for item in data.get("items", []):
                track = item.get("track") or {}
                album = track.get("album") or {}
                album_id = album.get("id")
                user_id = (item.get("added_by") or {}).get("id")
                added_at = item.get("added_at") or ""
                if not album_id or not user_id:
                    continue
                if album_id not in earliest or added_at < earliest[album_id][0]:
                    earliest[album_id] = (added_at, user_id)
            url = data.get("next")
            if url:
                time.sleep(0.3)
    except urllib.error.HTTPError as e:
        skip(f"Spotify answered {e.code} for playlist tracks")
    except (urllib.error.URLError, ValueError, KeyError) as e:
        skip(f"could not read playlist tracks ({e})")

    me = my_user_id()
    names = {}
    out = {}
    for album_id, (_added_at, user_id) in earliest.items():
        if user_id == me:
            name = "John"
        elif user_id in names:
            name = names[user_id]
        else:
            try:
                profile = get(f"https://api.spotify.com/v1/users/{user_id}", access)
                name = profile.get("display_name") or user_id
            except (urllib.error.HTTPError, urllib.error.URLError, ValueError, KeyError):
                name = user_id
            names[user_id] = name
        out[album_id] = RENAME.get(name, name)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{len(out)} albums -> {OUT}")


if __name__ == "__main__":
    main()
