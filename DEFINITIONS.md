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
