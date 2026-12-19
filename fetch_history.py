#!/usr/bin/env python3
"""Build the training table for the baseline model from public NBA files.

    python fetch_history.py                      # current season, from cdn.nba.com
    python fetch_history.py --schedule-file s.json --cache-dir data/hist/pbp   # offline / test

Steps: (1) read the season schedule + final scores, (2) compute a simple Elo rating
for every team in date order => PRE-GAME home win probability (no look-ahead), (3) download
play-by-play for games after an Elo burn-in, (4) write data/hist/snapshots.csv with one row
per (game, moment): margin, secs_left, pre_logit, home_win.
"""
import argparse, json, os, time
import numpy as np
import pandas as pd
from common import get_json, pbp_to_snapshots

SCHEDULE = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
PBP = "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{}.json"
K, HOME_ADV = 20.0, 70.0


def load_games(sched):
    rows = []
    for d in sched["leagueSchedule"]["gameDates"]:
        for g in d["games"]:
            if g["gameStatus"] != 3 or not g["gameId"].startswith("002"):  # finished regular season
                continue
            rows.append(dict(game_id=g["gameId"], t=g["gameDateTimeUTC"], home=g["homeTeam"]["teamTricode"],
                             away=g["awayTeam"]["teamTricode"], hs=g["homeTeam"]["score"], as_=g["awayTeam"]["score"]))
    return pd.DataFrame(rows).sort_values("t").reset_index(drop=True)


def add_elo(games):
    R, pre = {}, []
    for r in games.itertuples():
        rh, ra = R.get(r.home, 1500.0), R.get(r.away, 1500.0)
        p = 1 / (1 + 10 ** (-(rh - ra + HOME_ADV) / 400))
        pre.append(p)
        res = 1.0 if r.hs > r.as_ else 0.0
        R[r.home], R[r.away] = rh + K * (res - p), ra - K * (res - p)
    games["pre_prob"] = pre
    games["pre_logit"] = np.log(games.pre_prob / (1 - games.pre_prob))
    return games


def get_pbp(gid, cache):
    path = os.path.join(cache, f"{gid}.json")
    if os.path.exists(path):
        return json.load(open(path))
    data = get_json(PBP.format(gid), timeout=20)
    json.dump(data, open(path, "w"))
    time.sleep(0.3)  # be polite
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--schedule-file", default="")
    ap.add_argument("--cache-dir", default="data/hist/pbp")
    ap.add_argument("--out", default="data/hist/snapshots.csv")
    ap.add_argument("--burn-in", type=int, default=100, help="skip first N games (Elo warm-up)")
    ap.add_argument("--max-games", type=int, default=600)
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True); os.makedirs(os.path.dirname(a.out), exist_ok=True)
    sched = json.load(open(a.schedule_file)) if a.schedule_file else get_json(SCHEDULE, timeout=30)
    games = add_elo(load_games(sched))
    use = games.iloc[a.burn_in:a.burn_in + a.max_games]
    print(f"{len(games)} finished games; using {len(use)} after burn-in")
    out = []
    for i, g in enumerate(use.itertuples()):
        try:
            rows, fh, fa = pbp_to_snapshots(get_pbp(g.game_id, a.cache_dir))
        except Exception as e:
            print("skip", g.game_id, e); continue
        if abs(fh - g.hs) > 0 or abs(fa - g.as_) > 0:  # PBP final score must match the official result
            print("score mismatch, skip", g.game_id); continue
        for r in rows:
            r.update(game_id=g.game_id, pre_logit=g.pre_logit, home_win=int(g.hs > g.as_))
        out += rows
        if i % 50 == 0: print(i, "games done")
    pd.DataFrame(out).to_csv(a.out, index=False)
    print("wrote", a.out, len(out), "rows")


if __name__ == "__main__":
    main()
