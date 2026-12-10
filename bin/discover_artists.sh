#!/usr/bin/env bash
set -euo pipefail

root="${DATA_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
out="$root/discover_artists.md"
limit="${DISCOVER_LIMIT:-150}"
known_threshold="${DISCOVER_KNOWN_THRESHOLD:-2}"

excluded=$([ -f "$root/discover_exclude.txt" ] &&
  jq -Rn '[inputs | select(startswith("#") | not) | select(length > 0)]' "$root/discover_exclude.txt" ||
  echo '[]')
banned=$([ -f "$root/banned_artists.txt" ] &&
  jq -Rn '[inputs | select(startswith("#") | not) | select(length > 0)]' "$root/banned_artists.txt" ||
  echo '[]')
excluded=$(jq -n --argjson a "$excluded" --argjson b "$banned" '$a + $b | unique')

# An artist counts as known by their ranking score alone, not by appearing
# anywhere in my data: a playlist save or a follow is too easy to pick up
# without the artist ever being remembered (half of the running/raving
# playlist is tracks I couldn't name the artist for), so neither should count.
# The score itself already fades on its own - a historical favourite's floor
# never decays, a top_artists/wrap-driven score decays as that evidence does -
# so a threshold on it forgets exactly the artists worth forgetting.
scores=$(jq '[.artists[] | {key: .name, value: .score}] | from_entries' "$root/favourite_artists.json")
known=$(jq -n --argjson s "$scores" --argjson x "$excluded" --argjson thr "$known_threshold" \
  '($s | to_entries | map(select(.value >= $thr) | .key)) + $x | unique')

jq -s -r --argjson known "$known" --argjson scores "$scores" --argjson limit "$limit" '
  ($known | map({key: ., value: true}) | from_entries) as $k
  | [.[] | .artist.name as $src | ($scores[$src] // 0) as $w
         | select($w > 0)
         | .related_artists[] | {name: .name, id: .id, src: $src, w: $w}]
  | map(select($k[.name] | not))
  | group_by(.name)
  | map({name: .[0].name,
         id: .[0].id,
         votes: length,
         score: ([.[].w] | add),
         from: ([.[] | {n: .src, w: .w}] | sort_by(-.w) | map(.n))})
  # A seed related to twenty obscure acts nobody else is related to otherwise
  # floods the list with same-score singletons that only look corroborated by
  # tying for score - so each seed gets at most one single-vote entry; being
  # related to more than one favourite is what should earn a candidate extra
  # slots, not being one favourite artists twentieth neighbour.
  | (map(select(.votes > 1))) as $corroborated
  | (map(select(.votes == 1)) | group_by(.from[0]) | map(sort_by(-.score, .name) | .[0])) as $singletons
  | ($corroborated + $singletons)
  | sort_by(-.score)
  | .[0:$limit]
  | to_entries
  | map({rank: (.key + 1), score: (.value.score | round), votes: .value.votes,
         name: .value.name, id: .value.id, from: .value.from[0:3]})' "$root"/cache/artists/*.json > "$root/discover_artists.json"

jq -r '.[] | [.rank, .score, .votes, .name, (.from | join(", "))] | @tsv' "$root/discover_artists.json" |
awk -F'\t' '
  BEGIN { printf "%4s %6s %6s  %-32s %s\n", "#", "score", "votes", "artist", "recommended by"
          printf "%4s %6s %6s  %-32s %s\n", "----", "------", "-----", "--------------------------------", "--------------" }
  { printf "%4d %6d %6d  %-32s %s\n", $1, $2, $3, $4, $5 }' > "$out"

echo "$(( $(wc -l < "$out") - 2 )) candidates -> $out"
