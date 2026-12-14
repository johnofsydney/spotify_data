# spotify_data

A periodic, programmatic export of my Spotify listening data, kept as plain text
so it can be handed to an AI as context about my musical taste.

The questions it exists to answer:

- **What else would I like?** Recommendations grounded in what I actually listen
  to, rather than in what a streaming service wants to promote.
- **Which gigs should I go to?** Both for artists I already follow, and for
  artists I have never heard of whose profile fits the taste described here.

Everything here is derived from the Spotify API via
[`spotify_player`](https://github.com/aome510/spotify-player). Nothing is hand-maintained.

## Setting up on a new laptop

Everything runs on one Mac: `spotify_player` talks to Spotify, launchd runs the
weekly refresh, and the refresh commits and pushes to GitHub, which serves the
page. These steps take a fresh Mac to a working weekly run. The data, caches and
history are all in the repository, so nothing needs copying from the old machine
except `.env`.

1. **Tools.** Install the Xcode command-line tools (git, and the python3 the gig
   adapters will need), then Homebrew, then the rest:

   ```sh
   xcode-select --install
   brew install spotify_player jq gh
   ```

2. **Clone with push access.** The scheduled run pushes on its own, so git needs
   credentials that work without a prompt. `gh` sets that up:

   ```sh
   gh auth login            # GitHub.com, HTTPS, log in with a browser
   gh repo clone johnofsydney/spotify_data ~/code/spotify_data
   ```

   **Keep the clone out of `~/Documents`, `~/Desktop` and `~/Downloads`.** macOS
   privacy controls stop a launchd job reading those folders unless the job has
   been granted access, and the run fails without saying why.

3. **Authenticate Spotify.** This needs a Premium account and a browser:

   ```sh
   spotify_player authenticate
   spotify_player get key user-playlists | jq length    # should print a number
   ```

   Leave `client_id` unset in `spotify_player`'s config. Its bundled client id
   predates Spotify's November 2024 API restrictions; a newly registered app
   cannot reach related artists or the generated playlists this depends on.

4. **Recreate `.env`.** It is gitignored, so it is the one thing that does not
   come with the clone. Keep a copy in a password manager.

   ```sh
   cp .env.example .env     # then fill in:
   # SPOTIFY_USER_ID       Spotify > profile > Share > Copy link; last path segment
   # ALLTIME_PLAYLIST_ID   optional; see .env.example
   # TICKETMASTER_API_KEY  once the gig picker exists
   ```

5. **Run it once by hand.**

   ```sh
   ./bin/refresh.sh
   git log -1 --oneline     # "Refresh exports <today>", pushed
   ```

   The caches are committed, so this takes a minute or two rather than half an
   hour. `cache/discover/` is gitignored and refetches (about 50 calls).

6. **Schedule it.**

   ```sh
   ./setup/install-schedule.sh
   launchctl list | grep spotify-refresh
   launchctl start com.$(id -un | tr -cd '[:alnum:]').spotify-refresh
   tail -f .refresh.log
   ```

7. **Turn off the old laptop's schedule**, or both machines will push on
   Mondays and the second push will fail on the first one's commit. Delete the
   plist rather than unloading it — launchd bootstraps everything in
   `~/Library/LaunchAgents` at login, so an unloaded agent comes back on the
   next restart:

   ```sh
   launchctl bootout gui/$(id -u)/com.$(id -un | tr -cd '[:alnum:]').spotify-refresh
   rm ~/Library/LaunchAgents/com.*.spotify-refresh.plist
   ```

Whether this should run on a server instead is weighed up in
[planning/server.md](planning/server.md).

## Adapting this for your own account

Everything specific to me lives in configuration, not in the scripts. Fork it,
delete my data, and point it at your account:

1. **Install [`spotify_player`](https://github.com/aome510/spotify-player)** and
   authenticate it. Every export runs through its CLI; nothing here talks to the
   Spotify API directly, and no API key or app registration is needed.
2. **`cp .env.example .env`** and put your Spotify user ID in it. Open your
   profile in Spotify, Share, Copy link to profile — the ID is the last path
   segment. `.env` is gitignored.
3. **Clear my data**: `rm -rf cache history *.md` (keep `README.md`). Everything
   regenerates.
4. **Run `./bin/refresh.sh`.** The first run fetches every playlist and every
   artist's discography and takes roughly half an hour. Later runs take seconds
   unless you have edited playlists.
5. **Look at `playlist_weights.json`.** It lists every playlist at weight 1.0.
   This is where the real tuning is, and the thing to check first is whether you
   archive Discover Weekly — 65% of my tracks and 73% of my artists turned out
   to be those archives, Spotify recommending to me rather than anything I
   chose. Set them to 0. Event playlists, playlists of someone else's taste, and
   anything you have not opened in years are worth zeroing too.
6. **Flag a favourites playlist** by adding `"favourites": true` to its entry.
   Keep it by hand in Spotify. It is the only way to tell the ranking something
   your listening does not record.
7. **Adjust `weights.json` if you disagree with the model.** The weights must
   sum to 1 or to 100; anything else fails the run and prints the total.
8. **`./setup/install-schedule.sh`** once you want it running weekly.

The ranking will be wrong at first and that is expected. It took a dozen rounds
on my own data, and most of what fixed it was discovering which of my playlists
were evidence and which were noise.

## Scheduling

The exports run weekly so that dated top-tracks snapshots accumulate. That
series is the point: Spotify's top-tracks window is short-term, so one reading
cannot tell a few weeks of renewed interest from a lasting favourite, and only
a run of readings can.

```sh
./setup/install-schedule.sh
```

That writes a launchd agent to `~/Library/LaunchAgents/`, pointing at wherever
this repository is checked out, and loads it. Mondays at 11:00, logging to
`.refresh.log`. Check it with `launchctl list | grep spotify-refresh`, force a
run with `launchctl start <label>`, and remove it by deleting the plist.

**launchd rather than cron, because this is a laptop.** If the machine is
asleep at the scheduled time, launchd runs the job when it wakes. If it is shut
down, the job runs after the next login. cron simply skips a missed slot and
says nothing, which would cost a snapshot without anyone noticing.

The one case neither handles: launchd fires **once** on return, however many
slots were missed, so a fortnight away is a single catch-up run and one lost
reading. Nothing can recover it — Spotify exposes no history for the window
that passed.

The scheduled run pushes. A failed push is logged and the commit is left for
the following week to carry rather than aborting the run.

### Gig lookups trickle in between refreshes

`gigs/match.py` caps new Spotify lookups per run (`matching.max_new_lookups`
in `gigs.json`) since each is a call on a shared client id, and a gig list of
over a thousand acts takes several runs to clear. `bin/gig_trickle.sh` runs
the same matcher with a much smaller budget (`GIG_MAX_NEW_LOOKUPS`, default
30) against whatever `gig_listings.json` already has, so the backlog shrinks
through the week instead of all landing on Monday's run. It writes to the
same `gig_acts.json` cache `refresh.sh` reads, so nothing else needs to know
it ran.

`~/Library/LaunchAgents/com.john.gig-trickle.plist` fires it every two hours
while the machine is awake (`launchctl list | grep gig-trickle` to check,
`launchctl unload` the plist to stop it). It is a hand-written plist, not
generated by `install-schedule.sh`.

## Exports

| Script | Output | Notes |
| --- | --- | --- |
| `bin/followed_artists.sh` | `followed_artists.md` | Artists I follow. Overwrites. |
| `bin/liked_tracks_artists.sh` | `liked_tracks_artists.md` | Artists by liked-track count. Overwrites. Not scored — see below. |
| `bin/top_artists.py` | `top_artists.json` | Spotify's top artists, short, medium and long term, via the Web API with `spotify_player`'s cached token. Skips cleanly if it cannot. |
| `bin/top_tracks_artists.py` | `top_tracks_artists_<date>.md` | Artists in my top 50 tracks, blended 0.5/0.5 from short-term and medium-term, via the Web API with `spotify_player`'s cached token. Dated, one file per run. |
| `bin/alltime_artists.sh` | `alltime_artists.md` | Artists in Spotify's "Your All-Time Top Songs". Logs the snapshot id each run. Scored at zero — see below. |
| `bin/yearly_artists.sh` | `yearly_artists.md` | Artists across every "Your Top Songs &lt;year&gt;" wrap, weighted by recency. Caches; `--force` to refetch. |
| `bin/playlist_artists.sh` | `playlist_artists.md` | Artists across all playlists. Caches; `--force` to refetch. |
| `bin/favourite_artists.sh` | `favourite_artists.md` | Weighted ranking. Offline. Weights in `weights.json`. |
| `bin/club_contributors.py` | `club_contributors.json` | Who added each album club album - John or Richard - via the Web API with `spotify_player`'s cached token (its own export drops `added_by`). |
| `bin/club_countries.py` | `club_artist_countries.json` | Country of origin (ISO 3166-1 alpha-2) for every album club artist, via MusicBrainz - Spotify's API has no such field. Caches; only unresolved names are looked up each run, about 1/second. `club_countries_override.txt` corrects a bad or missing match by hand. |
| `bin/new_bands.py` | `new_bands.json` | Artists with no wrap history before the last two years, showing real current weight. Offline. |
| `bin/venue_forecast.sh` | `venue_forecast.json` | Every gig in the next 7 days at the venues in `venue_watch.txt`, unscored. Offline, reads `gig_listings.json`. |
| `bin/discover_artists.sh` | `discover_artists.md` | Artists I do not have, ranked by which of my favourites point at them. Offline. |
| `bin/backtest_discovery.sh` | stdout | Scores that ranking against artists I actually went on to keep. Offline. |
| `bin/fetch_discover.sh` | `cache/discover/` | Full artist payloads for the head of the discovery list. Gitignored, a month's TTL. |
| `bin/album_recs.sh` | `album_recs.md` | Twenty albums to hear in full, plus `album_pool.json` for the page. Offline. Settings in `albums.json`. |
| `bin/fetch_gigs.sh` | `gig_listings.json` | Every enabled gig source, merged and filtered to the inner city. Settings in `gigs.json`. |
| `gigs/match.py` | `gig_acts.json` | Gig acts matched to Spotify artists. Network, capped per run. |
| `gigs/score.py` | `gig_recs.md` | Gigs scored against the favourites. Offline. |
| `gigs/calendar.py` | `docs/gigs/*.ics` | A calendar file per recommended gig. |
| `bin/gig_playlist.sh` | Spotify playlist | Rebuilds "Gig Scouting" from the coming-up gigs. |
| `bin/record_history.sh` | `history/rankings.csv` | Appends the week's top 50 to the time series. Offline. |
| `bin/artist_stories.py` | `artist_stories.json` | A one-line story per ranked artist, for the breakdown's Story column. Offline, deterministic. |
| `bin/seed_playlist.sh` | Spotify playlist | Creates a playlist from a list of tracks, adding only what is missing. One-off, e.g. for Formative Years. |
| `bin/build_page.sh` | `docs/index.html` | A readable page of the favourites, discoveries and a per-signal score breakdown. Offline, self-contained. |
| `bin/discover_playlist.sh` | Spotify playlist | Rebuilds "Worth Investigating" from the page's discovery list. Writes to Spotify, not to this repository. |

Run them in that order; `favourite_artists.sh` reads the files the others write
and makes no network calls of its own.

### Why the playlist export caches

Artists are not on the `user-playlists` listing — they are on each individual
playlist, so a full export is one API call per playlist and takes about five
minutes. The listing does carry each playlist's `snapshot_id`, and that value
matches the one inside the playlist payload, so a cached copy stays valid until
the snapshot changes. A warm run takes about five seconds.

Only my own playlists are fetched or kept. Of 111 playlists in the account, 41
belong to Spotify or to other people; those describe an algorithm's taste or a
friend's, not mine, so they are filtered out before anything is written to disk.

`cache/playlists/<id>.json` holds the whole payload rather than just the artist
names, because rebuilding costs five minutes and a cache trimmed to today's
question makes tomorrow's expensive. The owner field is dropped on the way in,
so no user ID — mine or anyone else's — reaches the cache.

The cache is committed, which is deliberate. Spotify exposes no "last modified"
or "last played" date for a playlist, so the commit dates on these files are the
only available record of when a playlist changed — and `git log -p` on one shows
which tracks came and went. That history only runs forward from the first
commit; it says nothing about when a playlist was touched before then.

## The favourites ranking

Ten signals disagree about what a favourite is, and none is trustworthy alone.
Four carry weight; `spread`, `tracks`, `followed`, `dedicated`, `activity` and
`alltime` are kept wired in at zero. `favourite_artists.sh` combines them into
a single 0-100 score.

| Signal | Column | Weight | What it means |
| --- | --- | --- | --- |
| Yearly wraps | `yearly` | 0.40 | Their tracks across every "Your Top Songs &lt;year&gt;" playlist, each year weighted by recency. Ten years of Spotify's own measurement of what I actually played — the deepest evidence in the data, and the signal that gets my reference cases right unprompted. |
| Top tracks | `top` | 0.20 | How many of my real top 50 tracks are theirs, fetched directly from the Web API in short-term (about four weeks) and medium-term (about six months) and blended 0.5 / 0.5, via `bin/top_tracks_artists.py`. Scored as a straight `count / max` ratio, same as every other count-based signal now — see "Counts are divided by the column maximum" below. |
| Favourites playlist | `FAV` | 0.20 | Whether they are in a hand-kept favourites playlist — now just Formative Years. The one place I can tell the ranking something the data does not record. |
| Top artists | `artists` | 0.20 | Spotify's own top 50 artists in short-term (four weeks) and medium-term (six months), each position worth (51 − rank) / 50 and the two windows blended 0.5 / 0.5. `long_term` is fetched but excluded from the blend — that reach is already `yearly`'s job, at a higher weight, so folding it in here would double-count the same long-standing favourites. Artist-level, so breadth across a catalogue and long tracks count as listening, which the per-track signals cannot see. Fetched by `bin/top_artists.py` from the Web API with `spotify_player`'s cached login, since the CLI has no top-artists key. |
| Playlist spread | `spread` | 0.00 | How many *different* playlists hold two or more of their tracks. Off: at 0.18 it let breadth across playlists substitute for actual listening evidence. |
| Playlist tracks | `tracks` | 0.00 | Track credits across my playlists, capped at `track_cap` (5) per playlist. Off, for the same reason as `spread`: track volume in playlists is a weaker signal than the four above. |
| Followed | `fol` | 0.00 | Off since 2 November 2026. The aim is to follow every artist I like, and once that is true a follow stops telling liked artists apart: it only docks the ones not followed yet, which is housekeeping, not taste. Half the follows were also ranked below #100. Still exported, and the page lists top-50 artists I do not follow yet. |
| Dedicated playlist | `ded` | 0.00 | Whether more than half of a playlist of five or more tracks is theirs. Off: binary and undated, so three Best Ofs score the same as one, and one built in 2018 scores the same as one built last month. |
| Recording activity | `rel3y` | 0.00 | New albums and singles over three years, reissues excluded. Off — see below. |
| All-time top songs | `alltime` | 0.00 | Off. Spotify does not keep it current — two readings a day apart returned an identical snapshot id, and `history/alltime_snapshots.csv` watches whether that ever changes. The yearly wraps say the same thing with dates attached, so this is exported but not scored. |

### The yearly wraps

Spotify mints a "Your Top Songs &lt;year&gt;" playlist per account per year. Ten of
them, 2016 to 2025, are about 1,000 tracks of Spotify's own measurement of what
I actually played — the thing the weekly `top_tracks` snapshot would take years
to accumulate.

`yearly_artists.sh` finds them **by name**, not by stored id: any playlist owned
by Spotify called exactly `Your Top Songs <year>`. Nothing has to be configured,
no personal playlist id is committed, and a year saved later — a 2026 wrap next
December, or an older one backfilled — is picked up by the next run on its own.

Each year's tracks are weighted by recency, halving every
`tuning.yearly_half_life_years` in `weights.json`.

At a half-life of 3 the newest wrap counts 1.00, three years back 0.50, and 2016
0.13. Without the decay a long-abandoned favourite outvotes what I actually
listen to now, which is the same failure the Best Of playlists caused. Raise the
half-life for a career retrospective; lower it for something closer to recent
taste.

### Reading the output

`favourite_artists.md` is formatted for reading and `favourite_artists.json`
holds the same rows as data. The page and the history series read the JSON:
parsing fixed-width columns broke silently the first time a signal was added,
with the new column absorbed into the artist name.

Each row in the JSON also carries `points`: what every signal contributed to the
score after weighting, summing to the score. The page's score breakdown table
reads these rather than recomputing them, so it cannot disagree with the ranking.

The figures in the Markdown table are the raw measurements, not the scored ones. Two things they do not show:

**Counts are divided by the column maximum** before being weighted, linearly —
not compressed — so the gap between the most-played artist and one with an
incidental track or two stays wide rather than being narrowed toward it.

**Credits include featured artists and remixers.** A remix of someone else's
track counts for both of them.

`spread` and `tracks` are decimals because each playlist contributes its own
weight rather than a flat 1. `fol`, `ded` and `FAV` are flags. `rel3y` runs 0 to
1. A `0.00` means the artist has released nothing new in three years — every
ranked artist has a discography on disk, so it is a measurement rather than a
gap.

Three decisions matter more than the weights:

**A dedicated playlist counts for a lot.** An artist who is more than half of a
playlist of five or more tracks gets the `dedicated` flag. I have thirteen such
playlists, mostly named `BO <artist>`, and building one is a clearer statement
than any number of likes. Detection is by share, not by the naming convention,
so it keeps working if I stop using the `BO` prefix. Size does not grade it: a
six-track Best Of says as much as a forty-track one.

**Spread and volume are counted separately.** 52 tracks across 14 playlists means
something different from 54 tracks across 5 — one is an artist I keep reaching
for in different contexts, the other is an album I dumped in once. Counting only
tracks treats them as equal.

**Counts scale linearly against the column maximum**, deliberately: a near-miss
showing shouldn't score close to the top artist's, which a compressing curve
(the square root this used to be) would have allowed.

### The Story column

The score breakdown ends with a short story per artist: why they sit where they
do. `bin/artist_stories.py` writes them from files a refresh has already
produced (the ranking, the per-year wrap counts, the dated top-tracks exports and
`history/rankings.csv`), with no network and no model: the same files always
give the same stories. Each artist gets the first archetype that fits, in this
order:

| Archetype | Rule |
| --- | --- |
| A binge | 5+ of the top 50 now, at most one wrap behind them |
| Riding high | 5+ of the top 50 now, with more history than that |
| Back after a gap | in the top 50 now, missing from the last two wraps |
| The long haul | in 5+ wraps |
| Faded | 2+ wraps, none in the last two, nothing in the top 50 |
| Rising | first wrap this year or last, in the top 50 now |
| Collected more than played | under 15% of the score from wraps, over 60% from playlists and flags |
| Hand-picked | the favourites playlist is a quarter or more of the score |
| New | in the top 50, never in a wrap |
| otherwise | described by whichever signal carries them: a playlist regular, one big year, a wraps regular, deep in your playlists |

Then at most one extra clause: a move of 5+ places since last week, a run of
four weeks in the top 50 for a binge, a playlist that is mostly theirs, or a run
of new releases. The thresholds are constants at the top of the script.

### Links into Spotify

Every artist name on the page (favourites, discovery and its "via" names,
albums, the breakdown, gigs and the not-followed list) links to the artist in
the Spotify app with a `spotify:artist:<id>` URI, and album titles with
`spotify:album:<id>`. Those open the desktop app directly and, on a phone,
the app after the browser asks. Ids come from the artist caches and the
discovery list; a gig act with no id yet opens a Spotify search for its name.

### Changing the weights

Weights live in `weights.json`, one line per signal, and nowhere else:

```json
{
  "weights": {
    "yearly": 0.40, "top": 0.20, "spread": 0.00, "favourite": 0.20,
    "tracks": 0.00, "followed": 0.00, "dedicated": 0.00,
    "activity": 0.00, "alltime": 0.00, "artists": 0.20
  },
  "tuning": {
    "yearly_half_life_years": 3, "track_cap": 5, "min_playlist_tracks": 3,
    "dedicated_min_playlist": 5, "dedicated_min_share": 0.5, "activity_years": 3,
    "favourite_taper": 25
  }
}
```

**They must sum to 1, or to 100 if you prefer percentages.** Anything else
fails the run and prints the actual total. The rule is there so that raising one
signal means deciding what to lower, and so that a score stays comparable
between runs — without it, editing a weight silently rescales the whole
ranking and yesterday's 70 no longer means what today's does.

A weight of `0` keeps a signal wired in and displayed while contributing
nothing, which is how `alltime` is handled.

Everything that moves a score lives in this one file. `weights` is checked to
sum to 1; `tuning` holds the thresholds the weights act on, and is not, because
they are not shares of anything. `dedicated_min_share` (0.5) and
`dedicated_min_playlist` (5) set what counts as a dedicated playlist.
`min_playlist_tracks` (3) sets how many playlist appearances an artist needs to
appear at all, absent any other signal. Without a floor the ranking is mostly
noise: most artists in my playlists appear exactly once. After the zero-weighted
playlists and that floor, 721 artists are ranked.

### Liked tracks are not a signal

They were scored at zero for a while and are now not a signal at all. I rarely
use the like button, so the count measured my indifference to a feature rather
than my taste: of 117 artists with a liked track, 54 never appear once in ten
years of wraps.

`liked_tracks_artists.sh` still runs, for a different job. 30 artists are known
to me *only* through a liked track, and `discover_artists.sh` uses the export to
exclude them. Delete it and the discovery list starts recommending artists I
have already heard and liked.

### The favourites playlist

One playlist is flagged `"favourites": true` in `playlist_weights.json` —
"Formative Years" — and the artists on it score for it. It is the only route
by which I can tell the ranking something my listening does not record.

The wraps only see what was played on Spotify, so bands loved for decades but
rarely streamed (New Order, Pixies, The Cure) would otherwise rank far below
how they are felt. Formative Years exists for them.

`playlists/formative.txt` lists the seed tracks, one per band.
`bin/seed_playlist.sh "Formative Years" playlists/formative.txt --favourite`
creates the playlist if needed, adds any listed track that is missing (never
removes anything, so tracks added by hand stay), and flags it in
`playlist_weights.json`. It is a one-off, not part of the weekly refresh.

A second hand-kept playlist, "BO All Music", carried the `favourites` flag
until it was dropped: it mixed deliberate favourites in with tracks that were
just collected there, so an artist with one track on it was scoring on the
strength of a playlist membership rather than a real signal.

It is a floor, not a flat addition: an artist with nothing else going for
them gets the full `100 * weights.favourite` points before rescaling; as their
score from `yearly`, `top` and `artists` rises, the favourite bonus tapers off
linearly, reaching zero once that other score hits `tuning.favourite_taper`
(25). Spiritualized and Pink Floyd, both flagged and both already scoring well
on other evidence, pick up only a couple of points from it; Jimi Hendrix, Joy
Division and the rest of the catalogue the wraps cannot see get the full
floor.

**The floor and the other signals can never both be maxed, so the score is
rescaled against whichever ceiling is actually reachable.** An artist cannot
simultaneously have zero other evidence (to earn the full favourite floor) and
maximum other evidence (to max `yearly`/`top`/`artists`) — the two cases are
mutually exclusive by construction. With the current weights the real ceiling
is `100 * (1 - weights.favourite)`, achieved by an artist who maxes every
other signal and gets nothing from the floor. Every artist's points (and
therefore their score) are scaled by `100 / ceiling` so that ceiling, not an
unreachable 100, is what the un-rescaled numbers would hit — and so 100 means
what it says.

Every flagged favourite stays in `favourite_artists.json` regardless of
score — the `select` that decides who is ranked at all includes "flagged as
a favourite" as one of its own conditions, so an artist resting on nothing
but the floor is never dropped, just ranked low.

`bin/build_page.sh` additionally hides, from its own display tables only, any
favourite where more than 10 of its score is still coming from the favourite
signal itself — mostly riding the floor, with little real recent evidence.
It stays in `favourite_artists.json` and everything that reads it
(`discover_artists.sh`, `album_recs.sh`, `gigs/score.py`, `bin/new_bands.py`),
since the point is to stop cluttering a table meant to explain itself by
evidence, not to make the artist disappear from what shapes taste. Listen to
it again and the floor tapers off on its own, the real signals take over, and
it reappears on the page without anyone having to put it back.

### Why these weights, and why they should change

No weighting of this data is right, because the measurement that would settle
it — sustained listening over time — does not exist yet. The weights below are
not meant to be final; they are what currently reads best against reference
cases like King Buffalo (a years-long favourite who tours constantly but has
no studio album since 2021, so almost nothing else in this data records the
fact) and GB3 AU (a short binge that `top` alone would overrate).

`spread`, `tracks`, `dedicated`, `followed`, `activity` and `alltime` are
wired in at zero for now: each was either redundant with a stronger signal
(`spread`/`tracks` with `yearly`/`top`), too coarse to trust (`dedicated`,
`followed`), or actively wrong for the purpose (`activity` — see below).
`yearly`, `top`, `favourite` and `artists` carry the full weight between them.

Past versions of this README argued the weights should stay fixed so
snapshots stay comparable over time. That no longer holds: they have changed
several times since, and will again as the signals above get re-evaluated.
Treat `history/rankings.csv`'s `weights` hash column as the record of when a
comparison is and isn't valid, not the weights file as something to leave
alone.

### An activity signal exists and is switched off

`activity` scores recent non-reissue releases. It is wrong for the purpose:
King Buffalo tour relentlessly and have not released a studio album since
2021, so a release-based measure of activity demotes exactly the artist I
would most want a gig alert for. Spotify exposes no touring data at all; this
is a proxy that its own reference case disproves.

### Per-playlist weights

`playlist_weights.json` gives every playlist a weight, default `1.0`, applied to
both its track and spread contributions. `0` excludes a playlist entirely, so a
blacklist and a whitelist are both just weights.

It exists because playlists are not equal evidence. Two Discover Weekly
archives held 65% of all tracks and 73% of all artists — Spotify recommending
to me, never a choice I made — and weigh nothing. Nor do event playlists, other
people's taste, or a running playlist I have not opened in years, since Spotify
exposes no date to decay it by.

`Starred` and `Liked from Radio` are legacy but keep full weight; they record
real choices, just old ones, and want a cleanup rather than a discount.

## The time series

`history/rankings.csv` gains the top fifty every week, one row per artist:

```
date,rank,artist,score,yearly,yearly_years,top,spread,tracks,followed,dedicated,favourite,activity,weights
"2026-10-30",2,"ZZ Top",60.2,2.25,2,1,5,19,1,1,1,0.5,"6b07ed97"
```

Every signal is stored beside the score, so a movement can be attributed rather
than merely observed — an artist climbing on `top` is a different event from one
climbing because a playlist grew.

**The last column is a hash of the weights that produced the score.** A score is
only meaningful relative to the weights behind it, so when that hash changes the
series has a discontinuity rather than a trend, and anything spanning the change
is comparing two different measures. This is why the weights are fixed.

Re-running on the same day replaces that day's rows rather than appending
duplicates, so a manual run between scheduled ones costs nothing. `HISTORY_DATE`
overrides the date and `HISTORY_DEPTH` the fifty.

CSV because it outlives whatever plots it: a spreadsheet, a notebook, or
something not yet written.

### On the page

Each favourites row carries a small line of that artist's weekly position over
the last twelve runs, with the move since the previous run (↑3, ↓5, new). Under
the list, a chart follows today's top 15 across every run: all lines muted, one
highlighted at a time (tap a name or a line), x on real dates so a missed week
shows as a gap, positions outside the top 50 drawn below a floor, and a dashed
line wherever the weights stamp changes, since a jump there is the model, not
the listening. Both read `history/rankings.csv` when the page is built.

### Open: the `top` signal reads only the newest snapshot

`favourite_artists.sh` scores the latest `top_tracks_artists_<date>.md` and no
other, so the dated files accumulate every Monday and all but one go unread. A
quiet week can drop an artist out of the signal entirely.

A rolling union of the last three or four weeks would stay current without the
whiplash. **Deferred to around February 2027**: as of October 2026 there was one
snapshot, and the question cannot be settled without enough of them to show how
jumpy the signal really is.

## Finding music I do not know

Each cached artist carries twenty `related_artists` from Spotify. Across 724
artists that is some fourteen thousand edges, and the ones worth reading are those
my highest-scoring artists point at.

`discover_artists.sh` collects every edge, drops any artist that counts as
known (below), and scores the rest by the summed favourite-score of whoever
recommended them — so a nod from my third-ranked artist outweighs one from my
three hundredth. A seed related to a cluster of obscure acts nobody else
points at (twenty Swedish bands all only related to one seed, say) gets at
most one of them into the list: being related to more than one favourite is
what earns a candidate extra slots, not being one favourite's twentieth
neighbour. It makes no API calls; the edges are already on disk.

**Known is governed by the ranking score alone, not by appearing anywhere in
my library.** A playlist save or a follow is too easy to pick up without the
artist ever being remembered — half of a running/raving playlist is tracks I
could not name the artist for — so neither counts. `favourite_artists.json`'s
own score already fades the right way on its own: a historical favourite's
floor never decays, and a score built from wraps or `top_artists.json` fades
as that evidence does. An artist counts as known once their score reaches
`DISCOVER_KNOWN_THRESHOLD` (default 2); below that, they are forgotten and
back in play for discovery. The all-time playlist is not used anywhere in the
score, so it never keeps an artist "known" on its own.

**It cannot tell a find from a household name.** The CLI exposes no popularity
or follower count, so an artist I obviously know but have never saved looks
exactly like a discovery — Led Zeppelin and AC/DC both placed in the first
twenty. Vote counts do not separate them either. `discover_exclude.txt` is the
fix, one name per line, maintained by hand.

### Recent deep dives

`bin/new_bands.py` builds `new_bands.json`: artists with real recent-listening
weight but next to nothing in any "Your Top Songs &lt;year&gt;" wrap
(`yearly` score below `YEARLY_CEILING`, 2) - the wrap is what tells a
brand-new interest apart from an established one. "Recent weight" is a rank
in `top_artists.json`'s short_term or medium_term window, or a count in the
latest `top_tracks_artists_<date>.md`, needing at least `MIN_RECENT` (0.5,
roughly top-25 in a window). `long_term` is deliberately left out of this
figure: it is Spotify's year-plus window, close enough to the wrap's own
timeframe that including it would let an artist qualify as "new" on the same
sustained listening the wrap gate exists to rule out. Artists already flagged
in the favourites playlist, and
anything in `banned_artists.txt` or `discover_exclude.txt`, are excluded -
the latter for the same reason it exists for discovery: a household name
played once looks exactly like a genuine find without a popularity figure
to tell them apart, so add a name there if one slips through.

It is derived, not maintained: nothing is added or removed by hand, and an
artist drops off on its own once its yearly score catches up or its recent
weight fades. The cost of that is the flip side of the benefit - it can only
see what Spotify's own data has registered, so a deep dive from the last few
weeks that hasn't yet shown up in a top-artists window or the top-tracks
blend won't appear here yet.

### 7-day venue forecast

`bin/venue_forecast.sh` lists every gig in the next 7 days at the venues
named in `venue_watch.txt` (currently Lansdowne, Factory, Crowbar, Enmore -
matched as a case-insensitive substring, so "Lansdowne" also catches "The
Lansdowne"), into `venue_forecast.json`. Deliberately unscored: it is a
"what's on nearby" list, not a taste filter, so a gig with no favourite on
the bill still shows.

### Artists banned outright

`banned_artists.txt` is different from `discover_exclude.txt`: it is not
"known, so don't call it a discovery," it is "never show this artist in
anything this project produces," regardless of what the data says. One name
per line, matched exactly, same format as `discover_exclude.txt`. It is read
by `favourite_artists.sh` (dropped before scoring, so it never ranks and
never reaches `album_recs.sh`, which draws its pool from the ranking),
`discover_artists.sh` (folded into the excluded-names set), and
`gigs/score.py` (an act never scores, and a gig whose entire bill is banned
is dropped rather than appearing under "no data").

### The playlist

`discover_playlist.sh` turns the page's "Worth investigating" list into a
Spotify playlist of the same name, so the list can be listened to rather than
read. It takes the top two tracks of each of the fifty artists: every artist's
first track in ranked order, then every second track, so the start of the
playlist covers the whole list rather than the top few in depth.

**One playlist, rebuilt in place.** A new playlist every week would bury the
library. It is found by name among my own playlists and created if missing, so
no id is stored. The CLI can only add or remove one track per call and always
appends, so a changed list means clearing the playlist and refilling it, a
couple of hundred calls. An unchanged list makes none.

**It is never counted as taste.** `playlist_artists.sh` skips it by the same
name. Cached, it would make every artist on it "known" and empty the discovery
list the following week. Saving a track from it into one of my own playlists
does count, which is the point.

Top tracks for these artists are fetched by id into `cache/discover/`, kept for
a month and gitignored. `refresh.sh` runs the script after the page is built and
logs a failure rather than stopping, so a Spotify error cannot cost the week's
commit.

`DISCOVER_PLAYLIST_NAME`, `DISCOVER_PLAYLIST_TRACKS` (2),
`DISCOVER_PLAYLIST_ARTISTS` (the page's 50) and `DISCOVER_PLAYLIST_PUBLIC` (0)
override the defaults. Renaming it in Spotify starts a fresh playlist next run,
and leaves the renamed one counted as one of mine.

### Rate limits

`spotify_player` shares one client id with all its users, and the playlist is
built one track per call, so a rebuild is about a hundred calls in a row. The
first run on 1 November 2026 was refused partway with 429 Too Many Requests.
Calls now go through `sp()` in `bin/lib_spotify.sh`, which waits
`SPOTIFY_PACE` (0.5s) between calls and, on a 429, retries after 5, 10, 20… up
to 160 seconds, so a slow run still finishes. Playlists are updated, not rebuilt: tracks
that dropped off are removed and new ones are added at the end, so a weekly
change is a few dozen calls rather than a few hundred. A new playlist starts in
ranked order; after that, newcomers join at the end. A run cut short simply
leaves the rest for next time. Progress prints every `SPOTIFY_PROGRESS_EVERY`
(25) tracks.

### Does it work?

`backtest_discovery.sh` answers that against the only ground truth available.
`BO Discover Weekly` is where I save things heard through Discover Weekly that
were worth keeping, and never artists I already knew — a record of discoveries
that succeeded.

Testing it directly would be circular, since the ranking excludes anything
already in my data. So it holds them out instead. Spotify does not expose when a
track was added, but position stands in for it: artists in each successive
quarter of the playlist chart in successively later yearly wraps (2020, 2021,
2023, 2025). The last quarter is therefore the most recent finds, and the 109 of
those appearing in no other playlist are removed from a copy of the data before
the real scripts are run over it.

```
 top k    hits    recall    chance  lift
    50       4      3.7%       0.9  4.6x
   150       9      8.3%       2.6  3.5x
   500      18     16.5%       8.6  2.1x
```

Several times better than chance, and the lift falling as `k` grows is what
shows the score is ordering candidates rather than just picking them.

The more useful result is that the failure has two halves, and the ranking is
the smaller one. Only 44 of the 109 appear in the candidate pool at all; the
other **65 are in no related-artist list of anyone I like**, so no reordering
could reach them. Of the 44 within reach, the top 150 finds 9.

**Widening what the method can see is worth more than tuning how it sorts.**

Two caveats. It grades only the Discover Weekly channel — artists found through
friends, gigs or records are not in this playlist and cannot be scored. And
`related_artists` is fetched now, so Spotify's graph may have strengthened links
*because* those artists went on to do well, which flatters the result. Read the
numbers as an upper bound.

## Albums to hear in full

`album_recs.sh` picks twenty albums a week, from favourites and from the head of
the discovery list. Settings live in `albums.json`.

**Left out:**
- The "Elderly Gents Album Club" playlist (`exclude_playlist`), matched by artist
  and edition-stripped title so a remaster elsewhere in the discography is caught.
- Best ofs, live records, remixes and the like: titles matching `skip_titles`.
- Anything that has been on the list for `rest_after_weeks` (4) of the last
  `rest_weeks` (12) runs. It rests until those appearances age out, about two
  months. Each weekly run is logged to `history/album_recs.csv`.
- More than `per_artist` (1) album per artist.

**Score.** Everything else is ranking: artist weight × (`hit_floor` + share of
the artist's top tracks on the album) × `new_release_boost` if released in the
last `new_release_days`. Favourites use their 0-100 score. Discovery artists are
scaled so the top one sits at `discovery_ceiling` (40); that is the dial for more
or fewer unfamiliar artists. Editions of one album ("(2011 Remaster)", "Deluxe",
"Album: The Encore") count as one album. `known_tracks` in the output says how
many of the album's tracks are already in my playlists; it does not filter.

**Show me twenty others.** `album_pool.json` keeps the top `pool` (400) eligible
albums before the one-per-artist cut, and the page embeds it. The button puts the
twenty on screen aside and recalculates from the rest in the browser, so there is
no rerun and nothing to deploy. What has been put aside is kept in that browser's
local storage and cleared when the weekly data changes; it does not feed the
weekly rotation.

Discovery artists need `cache/discover/`, which `fetch_discover.sh` fills in the
weekly run. Without it the list still builds, from favourites only.

## Gigs

Recommended gigs in the inner west, eastern suburbs and the city, on the page
and in `gig_recs.md`. The design and the reasoning behind it are in
[planning/gigs.md](planning/gigs.md); what is still open is in
[planning/open_questions.md](planning/open_questions.md).

**Sources are adapters.** Each is a Python script in `gigs/sources/` (standard
library only) that prints gigs in the shape `gigs/lib/gigshape.py` defines.
`gigs.json` enables them and holds their settings; keys live in `.env`.
Nothing after `fetch_gigs.sh` knows which source a gig came from.

- **SydneyMusic.net**, scraped: `/gig-guide` is one server-rendered page of
  about two months, so a run is one request. `"mode": "api"` is the slot for
  their licensed API; write `from_api()` and flip the mode. The raw page is kept
  in `cache/gigs/raw/` (gitignored) so the parser can be re-run against it with
  `"html_file"`.
- **Ticketmaster**, Discovery API: music within `radius_km` of the inner city
  for `months` ahead, a month per query. Needs `TICKETMASTER_API_KEY` (the app's
  Consumer Key). Catches big tours months before SydneyMusic lists them. The
  only source that carries a ticket price (`priceRanges`, shown on the page as
  a chip) - SydneyMusic's gig guide has no such field.
- **Adding one**: a new `gigs/sources/<name>.py` and a block in `gigs.json`.

If a source fails, or returns under `min_keep_ratio` of last run's gigs (a
layout change, most likely), its previous gigs are kept and the run says so.

**Filtering.** Past gigs, suburbs not in `area.suburbs`, venues in
`exclude/gig_venues.txt`, and tribute or covers shows (`skip_titles`). The same
headliner on the same date in two sources is one gig.

**Matching** (`gigs/match.py`). Known artists and the discovery list are
matched by name. Anyone else is searched on Spotify and accepted on an exact
name match; several matches means a best guess (the one whose related artists
overlap most with my favourites), marked as a guess. Each lookup is kept in
`gig_acts.json`: a match for `cache_days` (180), since an act's Spotify identity
does not change, and a miss or a guess for `unmatched_cache_days` (30), since a
new local band may join Spotify. New lookups are capped at `max_new_lookups`
(400) a run, soonest gigs and headliners first, so the first few weeks fill in
gradually; set it higher in `gigs.json` for one run to catch up faster. It
prints its progress every `progress_every` (25) lookups. Calls are paced and retried like the playlists'.

**Scoring** (`gigs/score.py`), on the favourites' 0-100 scale:

- a favourite scores their favourite score;
- a discovery-list artist their discovery score, scaled so the top one is 40;
- anyone else by which favourites they are related to, either way round, the
  discovery method applied to a stranger, also capped at 40;
- guessed matches × 0.7; an act scores the same headlining or supporting;
- a gig is its best act + 0.3 × the next three. Only three, or a 30-act
  festival outscores a favourite's own show on volume alone.

Acts that cannot be placed (not on Spotify, no related artists, or not looked
up yet) are "no data", not zero.

**The page** shows New announcements (a top-100 favourite's gig not seen last
run, however far ahead; `history/gig_alerts_seen.json` remembers), Coming up
(next 8 weeks, at least `min_gig_score`, best first), Further out (by date),
and a collapsed list of no-data gigs. Tapping a gig's date downloads its
`.ics`; on an iPhone that opens the add-to-calendar sheet. Events last three
hours, since neither source gives an end time.

**Gig Scouting** is a playlist of two tracks from each scored act in New and
Coming up, at most 100 tracks, rebuilt each run like Worth Investigating and
skipped by the playlist export for the same reason.

## Data in here

This repository is **public**. Everything below is written on that assumption.

Committed data is Spotify metadata: artist names, track names, album names,
playlist names and playlist IDs. Playlist names do incidentally carry first names
of friends and family.

**No usernames or user IDs are stored.** Other people's playlists are never
fetched, and the owner field is dropped from my own before they are cached. My
own user ID lives in `.env`, which is gitignored.

The cached copies of Spotify's own personalised playlists keep their ids, which
are share links to this account's top songs. That is a deliberate decision, not
an oversight: being able to see what I listen to is the point of publishing the
page.

**No credentials are ever committed.** `spotify_player` keeps its OAuth token
outside this repository, and nothing here reads or copies it.
