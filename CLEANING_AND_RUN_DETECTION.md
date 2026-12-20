# Cleaning, clock alignment, run detection and event tables (Sun 2026-12-20)

Order followed (per DEFINITIONS.md): lag estimated first from scoring plays only; runs detected next; price reactions
after runs were **not** summarised at this stage (that comes with the final analysis).

## 1. Cleaning rules (ESPN play-by-play quirks)
- ESPN sometimes inserts or corrects plays late, with stale scores, so sequence order is not game order
  (2-10 score "dips" per game in arrival order). Plays are ordered by (game elapsed time, sequence number) and each
  team's score is its running maximum in that order, since real scores never fall. Wallclock is not used for ordering.
- Prices: home-team token midpoint, time = midpoint of request send/receive; rows with no mid or spread > 0.10 dropped.

## 2. Feed lag (pre-registered procedure, `analysis/estimate_lag.py`)
Pooled over all 4 games (415 scoring events): **L = +3 s** (corr(|score change|, |price change|) = 0.57). Per game: +3, -3, +3, 0 s;
bootstrap 5/50/95th percentile -3/0/+3. So ESPN's `wallclock` is an accurate event time (within seconds); the ~30 s seen
earlier is only how late the data reached us, which does not matter for analysis. Price at offset k = last book row at or before t0 + 3 s + k.

## 3. Runs (`analysis/build_events.py`)
Registered definition: >=10 net points within <=180 game-seconds, margin treated as a step function of time.
Validated against an independent 1-second-grid implementation: 5 events (after the 300-s spacing rule); the first version
of the detector had a window-boundary bug that gave 6, caught by this check and fixed.

| | Primary (10 in 180 s) | Secondary (8 in 120 s) |
|---|---|---|
| events after spacing | 5 | 8 |
| eligible | **2** | **4** |
| excluded for | 1 outside 2-44 min, 1 extreme win prob., 1 margin > 20, 1 technical foul | 3 outside window, 3 extreme, 1 OT, 1 margin > 20 |

Placebo pool: ~360 candidate moments, but median only 3 matches per eligible run.

## 4. What this means
**Four games are not enough.** The pre-registered rule says fewer than 30 eligible runs = descriptive pilot only. We have 2.
At about 0.5 eligible runs per game, reaching ~30 needs roughly 60 games, about 6-8 more nights of recording.
Backfilling older games is not an option at the needed resolution: for a game on 2026-11-05 Polymarket returned nothing at
1-minute buckets and only 10-minute buckets (too coarse to resolve a 3-minute run). Live recording is the way.

## Decisions for the researcher (nothing below has been changed)
1. Keep the registered primary definition and record more nights (recommended: preserves the pre-registration).
2. Or add an amendment loosening the run threshold. Allowed only before reactions are analysed, and it must be disclosed; the secondary
   definition above is already registered as a robustness check and roughly doubles the events.
3. Either way, the final write-up should lead with the sample-size limitation.
