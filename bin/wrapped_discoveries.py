#!/usr/bin/env python3
"""The year's new discoveries that got a deep dive, as a playlist track list.

Candidates start as bin/new_bands.py's own list (new_bands.json): real
recent-listening weight, next to nothing in a wrap. That list alone mixes
genuine deep dives with one-off plays that merely looked active in a short
window - Mr. Airplane Man and Sasquatch can out-score The Brian Jonestown
Massacre there despite being heard on a single track, ever.

What separates a deep dive from a flicker is how many distinct tracks of
theirs show up in my own playlists plus this year's wrap - personal evidence
of listening, not Spotify's generic per-artist popularity. Checked against a
handful of known-deep and known-shallow artists, that count has a clean gap
at 3: everything at 3 or more tracks is a real dive (The Brian Jonestown
Massacre, SLIFT, Neutral Milk Hotel, Beasts Of Bourbon, ...), everything at 1
or fewer is not (Mr. Airplane Man, Sasquatch, Mount Hush). MIN_TRACKS
defaults there - it is the only hard gate.

Spotify exposes no play counts, so "repeated one album" vs "heard it once"
has to come from a proxy: top_artists.json's short/medium_term artist rank
(the CLI's own recent-listening windows) plus where their best track sits in
this year's wrap (lower index, played more). Shown next to each suggestion
and used to order them, loudest first - not to gate them, since it rates how
hot an artist is generally, not how many of their albums I actually explored
(Mr. Airplane Man rates "hot" on that measure too, on a single track).

Every suggestion needs an explicit yes/no; nothing is added by a default or
a batch exclude. Once the suggestions are through, it offers a free-text
round to add any artist by name - same track/album picking, no deep-dive gate,
since a hand-added artist is a deliberate choice, not an algorithm's guess.

Prints the final track ids, one per line, to stdout, for bin/wrapped_playlist.sh
to hand to sync_playlist. Everything else - the suggestions, the prompts, the
running tally - goes to stderr so stdout stays just the track list.
"""

import glob
import json
import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PER_ARTIST = int(os.environ.get("WRAPPED_TRACKS_PER_ARTIST", "4"))
MIN_TRACKS = int(os.environ.get("WRAPPED_MIN_TRACKS", "3"))  # the one deep-dive gate


def load(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def album_key(album):
    return f"{album['artists'][0]['id']}|{album['name']}"


def ask(prompt):
    print(prompt, end="", file=sys.stderr)
    return input().strip()


def confirm(prompt, default=True):
    hint = "Y/n" if default else "y/N"
    answer = ask(f"{prompt} [{hint}]: ").lower()
    if not answer:
        return default
    return answer.startswith("y")


class Catalog:
    """Everything read once from the caches, keyed by artist name."""

    def __init__(self):
        wrap_years = sorted(int(os.path.basename(f)[:4]) for f in glob.glob(os.path.join(root, "cache/yearly/*.json")))
        self.year = wrap_years[-1] if wrap_years else None

        self.by_name = {}  # name -> {id, tracks: {track_id: track}}
        self.wrap_pos = {}  # name -> lowest index among their tracks in this year's wrap
        sources = glob.glob(os.path.join(root, "cache/playlists/*.json"))
        wrap_file = os.path.join(root, f"cache/yearly/{self.year}.json") if self.year else None

        for f in sources:
            for t in load(f, {}).get("tracks", []):
                for a in t["artists"]:
                    entry = self.by_name.setdefault(a["name"], {"id": a["id"], "tracks": {}})
                    entry["tracks"][t["id"]] = t

        if wrap_file:
            for i, t in enumerate(load(wrap_file, {}).get("tracks", [])):
                for a in t["artists"]:
                    entry = self.by_name.setdefault(a["name"], {"id": a["id"], "tracks": {}})
                    entry["tracks"][t["id"]] = t
                    self.wrap_pos.setdefault(a["name"], i)

        self.ranks = {}  # name -> {window: rank}
        top_artists = load(os.path.join(root, "top_artists.json"), {"windows": {}})
        for window, arr in top_artists.get("windows", {}).items():
            for a in arr:
                self.ranks.setdefault(a["name"], {})[window] = a["rank"]

        self.name_to_id = {}  # fallback for artists with no personal evidence at all
        for f in glob.glob(os.path.join(root, "cache/artists/*.json")):
            details = load(f, {})
            artist = details.get("artist", {})
            if artist.get("name"):
                self.name_to_id[artist["name"]] = artist["id"]

    def repeat_note(self, name):
        ranks = self.ranks.get(name, {})
        parts = [f"#{ranks[w]} {w.replace('_', '-')}" for w in ("short_term", "medium_term", "long_term") if w in ranks]
        if name in self.wrap_pos:
            parts.append(f"#{self.wrap_pos[name] + 1} in this year's top 100")
        return ", ".join(parts) if parts else "no recent-plays signal"

    def sort_key(self, name):
        ranks = self.ranks.get(name, {})
        return (ranks.get("short_term", 999), ranks.get("medium_term", 999),
                self.wrap_pos.get(name, 999), -len(self.by_name.get(name, {}).get("tracks", {})))

    def build(self, name):
        """A playable record for one artist: picked tracks spread across albums.
        Returns None if there is nothing at all to offer."""
        entry = self.by_name.get(name)
        personal = list(entry["tracks"].values()) if entry else []
        n_personal = len(personal)

        combined = {t["id"]: t for t in personal}
        artist_id = entry["id"] if entry else self.name_to_id.get(name)
        if artist_id:
            details = load(os.path.join(root, "cache/artists", f"{artist_id}.json"), None)
            if details:
                for t in details.get("top_tracks", []):
                    if t["id"] not in combined and t.get("album", {}).get("typ") == "album" \
                            and t["album"]["artists"][0]["id"] == artist_id:
                        combined[t["id"]] = t
        if not combined:
            return None

        by_album = {}
        for t in combined.values():
            by_album.setdefault(album_key(t["album"]), []).append(t)
        albums = sorted(by_album, key=lambda k: by_album[k][0]["album"]["release_date"])

        picked, round_ = [], 0
        max_len = max(len(by_album[a]) for a in albums)
        while len(picked) < PER_ARTIST and round_ < max_len:
            for a in albums:
                if round_ < len(by_album[a]) and len(picked) < PER_ARTIST:
                    picked.append(by_album[a][round_])
            round_ += 1

        return {
            "name": name, "n_personal": n_personal, "n_albums": len(albums),
            "tracks": [{"id": t["id"], "name": t["name"], "album": t["album"]["name"]} for t in picked],
        }


def show(cat, rec, i=None):
    label = f" {i}." if i is not None else " -"
    evidence = f"{rec['n_personal']} tracks heard" if rec["n_personal"] else "no personal plays found, using Spotify's own top tracks"
    print(f"{label} {rec['name']}  ({evidence}, {rec['n_albums']} album(s))  -  {cat.repeat_note(rec['name'])}", file=sys.stderr)
    for t in rec["tracks"]:
        print(f"      {t['name']}  -  {t['album']}", file=sys.stderr)


def main():
    new_bands = load(os.path.join(root, "new_bands.json"), [])
    if not new_bands:
        print("wrapped: new_bands.json is empty - run bin/new_bands.py first", file=sys.stderr)
        return 1

    cat = Catalog()
    suggested_names = [a["name"] for a in new_bands
                        if len(cat.by_name.get(a["name"], {}).get("tracks", {})) >= MIN_TRACKS]
    suggested_names.sort(key=cat.sort_key)

    label = f" ({cat.year}'s wrap plus playlists)" if cat.year else ""
    print(f"\nNew discoveries that got a deep dive{label} - confirm each one:\n", file=sys.stderr)

    kept, seen_ids = [], set()
    for i, name in enumerate(suggested_names, 1):
        rec = cat.build(name)
        if not rec:
            continue
        show(cat, rec, i)
        if confirm("   Include?"):
            kept.append(rec)
        print(file=sys.stderr)

    print("Add any more by name - one per line, blank to finish.", file=sys.stderr)
    while True:
        name = ask("  Artist: ")
        if not name:
            break
        rec = cat.build(name)
        if not rec:
            print(f"   wrapped: nothing found for '{name}' in playlists, the wrap, or its cached details", file=sys.stderr)
            continue
        show(cat, rec)
        if confirm("   Include?"):
            kept.append(rec)
        print(file=sys.stderr)

    if not kept:
        print("wrapped: nothing kept", file=sys.stderr)
        return 1

    n_tracks = 0
    for rec in kept:
        for t in rec["tracks"]:
            if t["id"] in seen_ids:
                continue  # a feature/collab credited to two kept artists at once
            seen_ids.add(t["id"])
            n_tracks += 1
            print(t["id"])
    print(f"\nwrapped: {len(kept)} artist(s), {n_tracks} track(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
