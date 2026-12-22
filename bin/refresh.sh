#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

notify() {
  osascript -e "display notification \"$1\" with title \"Spotify refresh\"" >/dev/null 2>&1 || true
}

report_result() {
  local status=$?
  if [ "$status" -eq 0 ]; then
    notify "Finished OK"
  else
    notify "Failed (exit $status) - see .refresh.log"
  fi
}
trap report_result EXIT

# RunAtLoad fires this on every login/wake, not just the Monday slot, so skip
# unless the last successful run is overdue - the calendar trigger is always
# at least 7 days past the last one and so is never blocked by this.
last_run_epoch="$(git log -1 --grep='^Refresh exports' --format=%ct 2>/dev/null || true)"
if [ -n "$last_run_epoch" ]; then
  days_since=$(( ( $(date +%s) - last_run_epoch ) / 86400 ))
  if [ "$days_since" -lt 6 ]; then
    echo "=== refresh $(date '+%F %T') - skipped, last run $days_since day(s) ago ==="
    trap - EXIT
    exit 0
  fi
fi

echo "=== refresh $(date '+%F %T') ==="
notify "Starting..."

./bin/followed_artists.sh
./bin/liked_tracks_artists.sh
./bin/top_tracks_artists.py
# Straight after a spotify_player call, so its cached token is fresh to borrow.
python3 bin/top_artists.py
./bin/alltime_artists.sh
./bin/yearly_artists.sh
# Wrapped season: nudge towards the deep-dives playlist rather than building
# it here, since picking which artists make it is an interactive confirm. A
# real notification, not just a log line, and repeated every run - once a
# year is easy to let slip - until wrapped_playlist.sh's own marker shows it
# has actually been built.
this_year="$(date +%Y)"
if [ -f "$root/cache/yearly/$this_year.json" ] && [ "$(date +%m)" -ge 11 ] \
    && [ ! -f "$root/history/wrapped_$this_year.done" ]; then
  echo "note: $this_year wrap is in - run ./bin/wrapped_playlist.sh to build this year's deep-dives playlist"
  notify "$this_year wrap is in - run wrapped_playlist.sh for this year's deep-dives playlist"
fi
./bin/playlist_artists.sh
./bin/club_contributors.py
# Network, but only hits MusicBrainz for names not already cached, and skips
# cleanly past its own rate limit - never worth failing the run over.
python3 bin/club_countries.py || echo "CLUB COUNTRIES LOOKUP FAILED - page keeps last week's data"
./bin/artist_details.sh "${ARTIST_LIMIT:-99999}"
./bin/sync_playlist_weights.sh
./bin/favourite_artists.sh
./bin/new_bands.py
./bin/discover_artists.sh
# Network, but only for the head of the discovery list. Without it the album list
# falls back to artists I already know rather than failing the run.
./bin/fetch_discover.sh || echo "DISCOVER FETCH FAILED - albums use known artists only"
./bin/album_recs.sh
# Gigs: listings from every source, then Spotify matching (network, capped per
# run), then offline scoring. A failed source keeps last week's listings.
./bin/fetch_gigs.sh || echo "GIG SOURCES FAILED - see above; scoring what there is"
python3 gigs/match.py || echo "GIG MATCHING FAILED - scoring with last week's matches"
python3 gigs/score.py
python3 gigs/calendar.py
./bin/venue_forecast.sh
./bin/record_history.sh
python3 bin/artist_stories.py
./bin/check_ai_artists.sh
./bin/build_page.sh
# Changes Spotify, not this repository, so a failure is logged rather than
# allowed to cost the week's commit.
./bin/discover_playlist.sh || echo "PLAYLIST FAILED - exports still committed"
./bin/gig_playlist.sh || echo "GIG PLAYLIST FAILED - exports still committed"

if [ -z "$(git status --porcelain)" ]; then
  echo "no changes"
  exit 0
fi

git add -A
git commit -q -m "Refresh exports $(date +%F)"
echo "committed $(git rev-parse --short HEAD)"

# A scheduled run has no terminal to report a failed push to, so say so in the log
# and leave the commit for the next run to carry.
if git push -q 2>&1; then
  echo "pushed"
else
  echo "PUSH FAILED - commit is local only"
fi
