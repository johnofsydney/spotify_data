#!/usr/bin/env python3
"""New/newish deep-dives: artists with no history before the last NEWISH_YEARS
years, who show up with real, current evidence - this year's wrap or the
current top-tracks blend. Purely derived, no manual list to maintain: an
artist ages off on its own once its first appearance falls outside the
window, same as the rest of the model treats recency.
"""

import glob
import json
import os
import re

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(root, "new_bands.json")
NEWISH_YEARS = 2
# A single incidental track registering in the top-tracks blend is not a deep
# dive - Ed Sheeran and Prince showed up at this threshold with one track and
# a rank past 150. This keeps the list to artists with real ranking weight.
MIN_SCORE = 5


def main():
    year_files = {}
    for path in glob.glob(os.path.join(root, "cache", "yearly", "*.json")):
        year = int(os.path.splitext(os.path.basename(path))[0])
        year_files[year] = path
    if not year_files:
        print("new bands: skipped, no cache/yearly files", flush=True)
        return
    current_year = max(year_files)

    first_seen = {}
    for year in sorted(year_files):
        data = json.load(open(year_files[year]))
        for track in data.get("tracks", []):
            for artist in track.get("artists", []):
                name = artist["name"]
                if name not in first_seen:
                    first_seen[name] = year

    current_wrap = {artist["name"] for track in json.load(open(year_files[current_year])).get("tracks", [])
                     for artist in track.get("artists", [])}

    top_files = sorted(glob.glob(os.path.join(root, "top_tracks_artists_*.md")))
    current_top = set()
    if top_files:
        with open(top_files[-1], encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^[0-9.]+x  (.+)$", line.strip())
                if m:
                    current_top.add(m.group(1))

    fav = {}
    fav_path = os.path.join(root, "favourite_artists.json")
    if os.path.exists(fav_path):
        for a in json.load(open(fav_path))["artists"]:
            fav[a["name"]] = {"score": a["score"], "rank": a["rank"]}

    banned_path = os.path.join(root, "banned_artists.txt")
    banned = {line.strip() for line in open(banned_path, encoding="utf-8")
              if line.strip() and not line.startswith("#")} if os.path.exists(banned_path) else set()

    currently_active = current_wrap | current_top
    out = []
    for name in currently_active:
        if name in banned:
            continue
        year = first_seen.get(name, current_year)  # never in a wrap: as new as it gets
        if current_year - year >= NEWISH_YEARS:
            continue
        score = fav.get(name, {}).get("score")
        if not score or score < MIN_SCORE:
            continue
        out.append({"name": name, "first_year": year, "score": score, "rank": fav.get(name, {}).get("rank")})

    out.sort(key=lambda a: (-a["first_year"], -(a["score"] or 0)))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{len(out)} new/newish artists -> {OUT}")


if __name__ == "__main__":
    main()
