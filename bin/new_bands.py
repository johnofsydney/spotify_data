#!/usr/bin/env python3
"""New/newish deep-dives: artists with real recent-listening weight but
(almost) nothing in any "Your Top Songs <year>" wrap - the signal that
distinguishes a brand-new interest from an established favourite is the
wrap, not the short vs. medium/long split, which Spotify's own top-artists
windows blur for an act played heavily over just the last couple of months.

Recent weight comes from whichever of these is present: a rank in
top_artists.json's short_term or medium_term window (Spotify's own measure of
attention over the last four weeks or six months), or a count in the latest
top_tracks_artists_<date>.md. long_term is deliberately excluded - it is
Spotify's year-plus window, close enough to the yearly wrap's own timeframe
that it would undercut the very thing YEARLY_CEILING is checking for, letting
an artist qualify as "new" on sustained listening the wrap gate was supposed
to rule out.
"""

import glob
import json
import os
import re

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(root, "new_bands.json")
YEARLY_CEILING = 2  # a yearly score below this counts as "nothing in a wrap"
MIN_RECENT = 0.5  # roughly top-25 in a window, or 5+ in the top-tracks blend


def main():
    yearly_path = os.path.join(root, "yearly_artists.json")
    yearly = {name: v["score"] for name, v in json.load(open(yearly_path)).items()} \
        if os.path.exists(yearly_path) else {}

    recent = {}  # name -> best recent-weight figure, for sorting
    top_artists_path = os.path.join(root, "top_artists.json")
    if os.path.exists(top_artists_path):
        windows = json.load(open(top_artists_path)).get("windows", {})
        for window in ("short_term", "medium_term"):
            for a in windows.get(window, []):
                recent[a["name"]] = max(recent.get(a["name"], 0), (51 - a["rank"]) / 50)

    top_files = sorted(glob.glob(os.path.join(root, "top_tracks_artists_*.md")))
    if top_files:
        with open(top_files[-1], encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^([0-9.]+)x  (.+)$", line.strip())
                if m:
                    n, name = float(m.group(1)), m.group(2)
                    recent[name] = max(recent.get(name, 0), n / 10)

    fav, hand_picked = {}, set()
    fav_path = os.path.join(root, "favourite_artists.json")
    if os.path.exists(fav_path):
        for a in json.load(open(fav_path))["artists"]:
            fav[a["name"]] = {"score": a["score"], "rank": a["rank"]}
            if a.get("favourite"):
                hand_picked.add(a["name"])

    def names_in(filename):
        path = os.path.join(root, filename)
        return {line.strip() for line in open(path, encoding="utf-8")
                if line.strip() and not line.startswith("#")} if os.path.exists(path) else set()

    # discover_exclude.txt's household-name problem is this list's problem too:
    # an occasional play of something I obviously already know looks exactly
    # like a genuine find without a popularity figure to tell them apart.
    banned = names_in("banned_artists.txt") | names_in("discover_exclude.txt")

    out = []
    for name, weight in recent.items():
        if name in banned or name in hand_picked:
            continue
        if weight < MIN_RECENT:
            continue
        if yearly.get(name, 0) >= YEARLY_CEILING:
            continue
        out.append({"name": name, "recent": round(weight, 3),
                    "score": fav.get(name, {}).get("score"), "rank": fav.get(name, {}).get("rank")})

    out.sort(key=lambda a: -a["recent"])
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{len(out)} new/newish artists -> {OUT}")


if __name__ == "__main__":
    main()
