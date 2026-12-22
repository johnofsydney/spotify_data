#!/usr/bin/env bash
set -euo pipefail

# Once a year, when "Your Top Songs <year>" drops: a playlist of this year's
# new_bands.json deep dives, confirmed by hand, a few tracks each, spread
# across whichever albums of theirs I actually played. Interactive - run by
# hand, not from refresh.sh, since every artist needs a yes/no.
#
# bin/wrapped_discoveries.py does the selection and the confirmation prompts;
# this script only talks to Spotify and marks the year done so refresh.sh
# stops nudging about it.

root="$(cd "$(dirname "$0")/.." && pwd)"

# shellcheck source=/dev/null
[ -f "$root/.env" ] && . "$root/.env"
: "${SPOTIFY_USER_ID:?not set — copy .env.example to .env and fill it in}"

# shellcheck source=lib_spotify.sh
. "$root/bin/lib_spotify.sh"

year=$(ls "$root"/cache/yearly/*.json 2>/dev/null | xargs -n1 basename | sed 's/\.json$//' | sort -n | tail -1)
[ -n "$year" ] || { echo "wrapped: no yearly wraps cached yet" >&2; exit 1; }

name="${WRAPPED_PLAYLIST_NAME:-New Discoveries $year}"
description="This year's debuts in \"Your Top Songs $year\": a few tracks each, spread across the albums I actually played."

tracks=$(python3 "$root/bin/wrapped_discoveries.py")
[ -n "$tracks" ] || { echo "wrapped: nothing to add" >&2; exit 1; }

public=0
[ "${WRAPPED_PLAYLIST_PUBLIC:-0}" = "1" ] && public=1
sync_playlist "$name" "$description" "$public" <<< "$tracks"

mkdir -p "$root/history"
touch "$root/history/wrapped_$year.done"
