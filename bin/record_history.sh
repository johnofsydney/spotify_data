#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
file="$root/history/rankings.csv"
depth="${HISTORY_DEPTH:-50}"
today="${HISTORY_DATE:-$(date +%F)}"

# The score only means anything relative to the weights that produced it, so the
# series records them: a change in weights is a discontinuity, not a trend. The
# weights are read from the sidecar, not from weights.json, so the stamp cannot
# describe a run it did not come from.
weights=$(jq -c -S '.config' "$root/favourite_artists.json" | shasum -a 256)
weights="${weights:0:8}"

header="date,rank,artist,score,yearly,yearly_years,top,spread,tracks,followed,dedicated,favourite,activity,top_artists,weights"
if [ -f "$file" ] && ! head -1 "$file" | grep -q top_artists; then
  # One-time migration: older rows have no top_artists column at all, rather
  # than an empty one, so a straight header swap would shift "weights" into
  # top_artists's slot. Insert an empty field before the last column instead.
  { echo "$header"; tail -n +2 "$file" | sed -E 's/(.*),([^,]*)$/\1,,\2/'; } > "$file.tmp"
  mv "$file.tmp" "$file"
fi
[ -f "$file" ] || echo "$header" > "$file"

# Re-running on the same day replaces that day's rows rather than duplicating them.
tmp="$file.tmp"
grep -v "^\"\?$today\"\?," "$file" > "$tmp" || true

jq -r --arg d "$today" --arg w "$weights" --argjson n "$depth" '
  .artists[0:$n][] | [$d, .rank, .name, .score, .yearly, .yearly_years, .top, .spread, .tracks,
               (if .followed then 1 else 0 end), (if .dedicated then 1 else 0 end),
               (if .favourite then 1 else 0 end), (.activity * 100 | round / 100),
               (.top_artists * 100 | round / 100), $w] | @csv' \
  "$root/favourite_artists.json" >> "$tmp"

mv "$tmp" "$file"
rows=$(grep -c "^\"\?$today\"\?," "$file" || true)
echo "history: $rows rows for $today -> $file ($(( $(wc -l < "$file") - 1 )) total)"
