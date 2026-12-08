#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/venue_forecast.json"
listings="$root/gig_listings.json"
watch="$root/venue_watch.txt"

today=$(date +%F)
horizon=$(date -v+7d +%F 2>/dev/null || date -d '+7 days' +%F)

keywords=$([ -f "$watch" ] &&
  jq -Rn '[inputs | select(startswith("#") | not) | select(length > 0)]' "$watch" || echo '[]')

jq -c --arg today "$today" --arg horizon "$horizon" --argjson kw "$keywords" '
  [.[] | select(.date >= $today and .date <= $horizon)
       | select(.venue as $v | $kw | any(. as $k | $v | ascii_downcase | contains($k | ascii_downcase)))
       | {date, time, venue, title, acts: [.acts[].name], url}]
  | sort_by(.date, .time)' "$listings" > "$out"

echo "$(jq length "$out") gigs at watched venues in the next 7 days -> $out"
