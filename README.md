# NBA scoring runs vs. live prediction-market prices

Question: after a big scoring run, does the live Polymarket game-winner price move further than a score-and-time
baseline says it should, and does the excess reverse? Definitions are pre-registered in `DEFINITIONS.md`
(see its dated amendment). Data never leaves `data/` (git-ignored).

## Run order
1. `python collector_espn.py`  - during games. Polymarket prices + ESPN play-by-play, UTC-stamped, to `data/raw/`.
   (`collector.py` is the original cdn.nba.com version; that host blocked the collection network.)
2. `python fetch_history_espn.py`  - Elo pre-game odds + play-by-play for past games (training window ends the day before the study games).
3. `python fit_baseline.py`  - fits the win-probability baseline, writes `data/calibration.png` and `data/baseline_params.json`.
4. `probe_history.py` is superseded: Polymarket's old CLOB history endpoint is retired; use
   `https://data-api.polymarket.com/v2/prices-history?tokenId=...&start=...&end=...&bucketSeconds=60`.

## Known data facts
- ESPN play-by-play reaches us ~30 s (p10 ~20 s, p90 ~55-60 s) after each play's own `wallclock`; handled in the lag step of `DEFINITIONS.md`.
- Polymarket history (1-minute buckets) matched live-recorded mids within ~1.5c at the median on one game; live data is finer.
