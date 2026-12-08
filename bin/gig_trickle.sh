#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# Chips away at gig_acts.json's pending Spotify lookups between weekly refreshes,
# so by Monday most acts are already cached and refresh.sh's own match.py run is
# fast. Runs against last week's gig_listings.json - it only wants the matching
# step, not a fresh scrape - and a small budget, since this fires often.
GIG_MAX_NEW_LOOKUPS="${GIG_MAX_NEW_LOOKUPS:-30}" python3 gigs/match.py
