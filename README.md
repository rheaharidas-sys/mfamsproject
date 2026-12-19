# NBA runs project: Day 1 kit

## Tonight (do these in order)
1. `pip install requests pandas numpy scikit-learn matplotlib`
2. **Start collecting first** (leave it running; use `tmux`/`screen` or just don't close the window):
   `python collector.py`
   - Within ~1 minute check `data/raw/*_meta.json`: does `question`/`outcomes` look like the right
     moneyline and is `token_home` the HOME team's token? If a game says "no Polymarket event" use
     `--map map.json` with `{"<gameId>": {"token_home": "<token id>"}}` (token ids are on the market page / Gamma API).
   - Prevent sleep. Only the console output tells you if the network drops; the script retries by itself.
3. In a second window, test whether history can replace live collection:
   `python probe_history.py nba-<away>-<home>-<yyyy-mm-dd>` (a game from a few days ago).
4. Build and fit the baseline (needs internet, takes ~10-15 min because it is polite to the server):
   `python fetch_history.py && python fit_baseline.py`
   Look at `data/calibration.png`: points should hug the diagonal, especially the right panel.

## Files
- `collector.py` live logger (market + play-by-play, UTC stamps). `tests/test_collector.py` shows it works against a mock.
- `fetch_history.py`, `fit_baseline.py`, `model.py` baseline win-probability model.
- `DEFINITIONS.md` pre-registered definitions. Do not edit after seeing results.

## Honest status
Everything was tested on synthetic data or a local mock server because my workspace cannot reach
Polymarket or NBA servers. Endpoint names come from their public docs / the `nba_api` project, but the
first real run may need small tweaks (field names, slug format). That is exactly what step 2's check is for.
The Polymarket event-slug guess (`nba-away-home-date`) is the most likely thing to need `--map`.
