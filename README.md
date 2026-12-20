# Do prediction markets overreact to NBA scoring runs?

**The question:** when a team goes on a big scoring run, does the live Polymarket price for that game move *further* than it
should, and does it drift back afterward? "Should" = a simple win-probability model that only knows the score, the time left,
and how good each team looked before tip-off.

**Short answer (so far):** no overreaction. If anything the market is a few seconds behind the model right after a run and catches
up within a few minutes. The catch: most of our price data is only 1-minute resolution, so we can't tell "slow market" from
"stale price". Full numbers are in [`RESULTS.md`](RESULTS.md), the picture is `results/day3_gap_paths.png`.

![gap after a run vs placebo](results/day3_gap_paths.png)

---

## How the project works, start to finish

### 0. Pre-registration (`DEFINITIONS.md`)
Before looking at any price reactions I wrote down exactly what counts as a run, what gets excluded, how "overreaction" is
measured, and how I'd compare against normal moments. Changes are logged as dated amendments:
- **Amendment 1:** widened the lag search range after seeing ESPN's feed is slow.
- **Amendment 2 (+ erratum):** only 2 usable runs in the first 4 games, so I switched the main run size from 10 to 8 points
  and added past games. This was done *before* any reaction was analysed. The 10-point version stays as a robustness check.

### 1. Record live games (`collector_espn.py`)
Run it before tip-off and leave it going. It saves, to `data/raw/`:
- Polymarket order book for the home team (about once a second),
- ESPN play-by-play with each play's own timestamp.

`collector.py` is the original version that used NBA.com, but NBA.com blocked my network, so ESPN replaced it.
```
python collector_espn.py
```
Keep the computer awake. `data/` is git-ignored, and `data/raw` can't be re-recorded, so back it up.

### 2. Backfill past games (`backfill_prices.py`)
Polymarket only keeps 1-minute price history for roughly the last 8 days. This grabs prices and play-by-play for every finished
game in a date range (default Dec 12 to 18, 55 games). It retries when Polymarket is flaky and skips games it already has.
```
python backfill_prices.py
```

### 3. Build the "fair price" baseline (`fetch_history_espn.py`, `fit_baseline.py`, `model.py`)
- `fetch_history_espn.py`: pulls this season's games from ESPN, builds pre-game Elo ratings (so each game has a pre-game win
  probability with no peeking), and saves play-by-play snapshots.
- `fit_baseline.py`: fits a small logistic model (score margin scaled by time left + pre-game strength). It checks itself with
  5-fold cross-validation split by game, then writes `data/baseline_params.json` and `data/calibration.png`.
```
python fetch_history_espn.py
python fit_baseline.py
```
Past games used as events are scored with **out-of-fold** predictions (each game scored by a model that never saw it).

### 4. Figure out the clock (`analysis/estimate_lag.py`)
ESPN's data reaches us about 30 seconds late, but the question is whether the *timestamps* line up with when the market moves.
They do: the best match is a shift of **+3 s**, so ESPN's own timestamps are good enough to use as event times.

### 5. Find runs and matched normal moments (`analysis/build_events_v2.py`)
- A **run** = at least 8 net points in 3 minutes or less (the registered rules also drop overtime, the first 2 and last 4 minutes,
  blowouts, near-certain games, and moments right after technicals, ejections or injuries).
- For each run it picks up to 5 **placebo moments**: same game phase, similar margin, same pre-game favourite, no run just before.
  If runs are special, they should look different from these.
```
python analysis/build_events_v2.py --pts 8  --tag primary
python analysis/build_events_v2.py --pts 10 --tag robust10
```
Result: 168 eligible runs in 58 games (primary), 85 (robustness).

### 6. The actual test (`analysis/analyze.py`)
For each run it measures `gap = market price - baseline`, signed so positive means "market likes the running team more than the
model does", at 1 minute before, at the end of the run, then +1, +3 and +5 minutes. Then it subtracts what the matched placebos
look like at the same times. Error bars come from resampling whole **games** 2000 times (runs inside one game aren't independent).
```
python analysis/analyze.py
```
Outputs `results/day3_results.json` and `results/day3_gap_paths.png`.

---

## What we found (details in `RESULTS.md`)
| time after the run | market vs. model, relative to normal moments |
|---|---|
| +60 s | -1.3 points (95% CI -2.4 to -0.2) |
| +180 s | -0.9 points (CI -2.0 to +0.3) |
| +300 s | -0.4 points (CI -1.7 to +0.9) |

Negative means the market is *behind* the model, not ahead of it. So: no overreaction, and no price reversal to speak of.

## Honest limitations
- **1-minute prices.** The backfill price at a given moment can be up to a minute old (median about 30 s), which probably explains
  much of the dip right after a run. Only 5 runs come from the second-by-second live recordings, so they can't settle it.
- **The baseline is simple.** It knows nothing about who's on the floor, fouls, or injuries. Placebo moments came out within
  0.3 points of the model, so it isn't obviously off, but it can't see everything the market can.
- **Correlation, not causation.** Even if a gap had shown up, we couldn't say why traders moved, only that prices did.
- The 8-point cutoff was picked to get enough runs, not because 8 is magic. That's why the 10-point version is reported too.

## Next step
Keep recording live games with `collector_espn.py`. Second-by-second data gives a clean confirmatory test of the first few
minutes, which is where the open question is.

## Repo map
| file | what it's for |
|---|---|
| `DEFINITIONS.md` | the pre-registered plan + dated amendments |
| `RESULTS.md` | Day 3 numbers and caveats |
| `DAY1_AUDIT.md`, `DAY2_NOTES.md` | data checks and the cleaning / lag / run-detection notes |
| `collector_espn.py`, `collector.py` | live recorders (ESPN version is the one used) |
| `backfill_prices.py` | download past games' prices and plays |
| `fetch_history_espn.py`, `fit_baseline.py`, `model.py` | the baseline win-probability model |
| `analysis/` | lag estimate, event builders, final analysis |
| `results/` | event tables, placebo tables, results JSON, plots |
| `common.py`, `fetch_history.py`, `probe_history.py` | helpers and older scripts that were replaced |

Setup: `pip install requests pandas numpy scikit-learn matplotlib`. Python 3.10+.
