# Pre-registered definitions (written Sat 2026-12-19, before any market data was analysed)

**Question.** After a big scoring run, does the live NBA game-winner market move further than a
score-and-time baseline says it should, and does the excess partly reverse?

**Why a baseline is needed.** A run changes the score, and the score is real information. "Overreaction"
only means anything relative to what the score alone justifies. All claims below are relative to *my*
baseline, which does not see lineups, fouls or injuries (stated limitation).

## Definitions (fixed now; changes after seeing results must be reported as changes)
| Item | Definition |
|---|---|
| Price | Midpoint of best bid/ask of the HOME-team token. Row dropped if book is one-sided or spread > 0.10. Last-trade price is a robustness alternative only. |
| Baseline | `model.py` logistic model: margin/sqrt(minutes left) and Elo pre-game logit x fraction of game left. Trained on a past season, tested on held-out games, never on the games in the study. |
| Run | A team's net gain of >= 10 points over any window <= 180 game-seconds (change in margin >= 10 in one team's favour). Event time t0 = `timeActual` of the play that completes it. |
| Secondary run | >= 8 points within <= 120 game-seconds (robustness only). |
| Spacing | At most one run per 300 game-seconds per game; later overlapping runs dropped. |
| Eligible | 120 <= secs_left <= 2640 (not the opening minutes, not the last 2 minutes), baseline win prob. between 0.03 and 0.97 before and after, |margin| <= 20 after the run, regulation only. |
| Excluded/flagged | Any ejection, technical foul, or injury-tagged play in the 90 s before t0 (information other than the score). |
| Lag L | Single feed-delay estimate: the shift in -90..+60 s (widened, see Amendment 1) that maximises the correlation between |price change| and |score change| over all study games. Estimated once, before looking at post-run reactions. Price at offset k means the last book row at or before t0 + L + k. |
| Offsets | -60 s, 0, +60 s, +180 s, +300 s relative to t0 + L. |
| gap(k) | (market - baseline) at offset k, signed so POSITIVE = market favours the running team more than the baseline does. |
| Overreaction | mean gap(+60 s) > the same quantity at placebo moments. |
| Reversal | slope of [gap(+300) - gap(+60)] on gap(+60); a negative slope means the excess shrinks. Compared against the placebo slope. |
| Placebo | For each run, a moment in the same game-phase (secs_left within 120 s, margin within 3 points, same favourite) with no run in the previous 180 game-seconds. |
| Uncertainty | Bootstrap resampling whole GAMES (not events), 2000 draws, 95% interval. |

## Three outcomes and what each would mean
1. gap(+60) > placebo and reverses: consistent with overreaction (caveat: baseline may be missing something).
2. gap(+60) < placebo and keeps drifting: consistent with underreaction / real momentum.
3. No difference from placebo: the market handles runs sensibly (a clean negative result).

## Decision rules
* Fewer than 30 eligible runs -> report as a pilot: descriptive plots and intervals, no significance claims.
* If the placebo also shows a gap, the gap is a baseline problem, not a runs effect.
* Cannot know from this data: *why* traders moved (belief in momentum, casual flow, market makers pulling quotes).

## Amendment 1 (Sat 2026-12-19, ~15:20 PT; made before any post-run price reactions were analysed)
**Reason.** Live collection showed ESPN's play-by-play reaches us a median ~30 s after each play's own `wallclock`
(range ~13-53 s, from 45 plays in one game: receive time minus wallclock). Since the market can react before ESPN
publishes a play, the true shift between price moves and feed timestamps may be negative.
**Change.** Lag search range for L widened from -30..+120 s to -90..+60 s. Nothing else changes: the method for
choosing L (maximise the correlation between |price change| and |score change| over all study games, estimated once
before looking at post-run reactions) is unchanged.
**Also noted.** The play-by-play source is ESPN (`wallclock`, 1-second resolution), not cdn.nba.com, because the NBA
server blocked the collection network. Receive time (`t_recv`) is recorded for every play and is the fallback timestamp.

## Amendment 2 (Sun 2026-12-20, ~01:55 PT; made before any post-run price reactions were analysed and before any new games were collected or backfilled)
**Reason.** The 4 games recorded on 2026-12-19 contain only 2 eligible runs under the registered definition (10 points
in <=180 game-seconds), far short of the 30 needed for inference (per-game rates by threshold were counted on run
frequency and eligibility only; price reactions were not looked at). Polymarket also still serves 1-minute price
history for roughly the last 8 days, so about 55 finished games from 2026-12-12..18 can be added, and live recording
continues.
**Changes.**
1. **Primary run definition:** net swing >= **8** points in <= 180 game-seconds (was 10). The registered 10-in-180 definition
   becomes a **robustness check** and is reported alongside. All other rules (300 game-second spacing, eligibility filters,
   placebo matching, offsets, bootstrap over games) are unchanged.
2. **Two samples, reported separately and then pooled:**
   * *Live sample:* games recorded second-by-second by `collector_espn.py` (2026-12-19 onward). Price at offset k = last book
     mid at or before t0 + L + k, with the registered L = +3 s.
   * *Backfill sample:* finished games 2026-12-12..18 from `backfill_prices.py`, using Polymarket 1-minute history. Checked on the 4
     live games, a history point stamped T equals the live mid as of T (median abs. diff 0.5 cent, 90% within 1 cent), so price
     at a time is the last history point at or before it. Offsets are therefore read at minute resolution (+/- up to 60 s), and
     the +60 s offset is the first point at or after t0 + 60 s. The backfill sample is expected to be noisier at the short offsets.
3. **Baseline for backfill games:** out-of-fold predictions (5-fold GroupKFold by game, as in `fit_baseline.py`), so no game is
   scored by a model that trained on it. Pre-game Elo is the value as of that game's date.
4. **Sample rule:** inference is claimed only if eligible primary-definition runs >= 30 (counted before reactions are seen); otherwise
   the result is a pilot, as registered. The number of *games*, not runs, sets the bootstrap's reliability; runs within a game
   are not independent.
**Not changed.** Lag L, the gap/overreaction/reversal definitions, the placebo rule and the three outcome interpretations.
**Honest limit.** The 8-point threshold was chosen because it yields enough events, not because it is a special size of run. That
is why the 10-point version is kept as a check.

### Erratum to Amendment 2 (Sun 2026-12-20, ~02:10 PT; still before any post-run price reaction was analysed)
Amendment 2, item 2, contains two sentences that contradict each other about how to read the 1-minute history: "price at a time is
the last history point at or before it" and "the +60 s offset is the first point at or after t0 + 60 s". The second one is withdrawn.
**Rule that applies:** for every offset k, the backfill price is the last history point stamped at or before t0 + L + k (a
forward-fill, never a later point). Reason, tested on the 2 live games with a full second-level book: at grid minutes where history has
no point, the forward-filled value differs from the live mid by a median 0.0 cent (p90 about 3 cents), so omitted minutes mean
"unchanged"; reading a *later* point would leak the future into the offset. Forward-fill is allowed to be up to 15 minutes stale.
