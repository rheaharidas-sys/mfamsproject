#!/usr/bin/env python3
"""Build the baseline-model training table from ESPN (replaces fetch_history.py, whose NBA source is blocked).

    python fetch_history_espn.py                 # this season up to 2026-12-18 (the day BEFORE the study games)
    python fetch_history_espn.py --end 20261218 --start 20261021

Steps: (1) final scores per day => Elo ratings in date order => PRE-GAME home win prob. for each game (no look-ahead);
(2) download play-by-play for games after an Elo burn-in; (3) write data/hist/snapshots.csv (same columns as before,
so fit_baseline.py works unchanged) and data/hist/elo_ratings.json (ratings as of the end date, used later to give
the study games their pre-game strength).
The study games (Dec 19+) are NOT in the training window, on purpose.
"""
import argparse, datetime as dt, json, os, time
import pandas as pd
import numpy as np
from common import get_json, secs_left
from collector_espn import parse_clock, ESPN

K, HOME_ADV = 20.0, 70.0


def days(start, end):
    d = dt.datetime.strptime(start, "%Y%m%d")
    while d <= dt.datetime.strptime(end, "%Y%m%d"):
        yield d.strftime("%Y%m%d"); d += dt.timedelta(days=1)


def finished_games(start, end):
    seen, rows = set(), []
    for day in days(start, end):
        for attempt in range(3):
            try:
                evs = get_json(f"{ESPN}/scoreboard", {"dates": day, "limit": 100}).get("events", []); break
            except Exception as e:
                print("retry", day, e); time.sleep(2); evs = []
        for ev in evs:
            if ev["id"] in seen or ev["status"]["type"]["state"] != "post":
                continue
            if ev.get("season", {}).get("type", 2) != 2:  # regular season only (skip pre/post-season)
                continue
            c = {x["homeAway"]: x for x in ev["competitions"][0]["competitors"]}
            try:
                hs, as_ = int(c["home"]["score"]), int(c["away"]["score"])
            except Exception:
                continue
            seen.add(ev["id"])
            rows.append(dict(game_id=ev["id"], t=ev["date"], home=c["home"]["team"]["abbreviation"],
                             away=c["away"]["team"]["abbreviation"], hs=hs, as_=as_))
    return pd.DataFrame(rows).sort_values("t").reset_index(drop=True)


def add_elo(g):
    R, pre = {}, []
    for r in g.itertuples():
        rh, ra = R.get(r.home, 1500.0), R.get(r.away, 1500.0)
        p = 1 / (1 + 10 ** (-(rh - ra + HOME_ADV) / 400)); pre.append(p)
        res = 1.0 if r.hs > r.as_ else 0.0
        R[r.home], R[r.away] = rh + K * (res - p), ra - K * (res - p)
    g["pre_prob"] = pre; g["pre_logit"] = np.log(g.pre_prob / (1 - g.pre_prob))
    return g, R


def snapshots(plays, every_s=20):
    rows, home, away, last = [], 0, 0, None
    for p in plays:
        per = (p.get("period") or {}).get("number"); clk = parse_clock((p.get("clock") or {}).get("displayValue", ""))
        if per is None or clk is None:
            continue
        h, w = p.get("homeScore", home), p.get("awayScore", away)
        sl = secs_left(per, clk); changed = (h != home) or (w != away); home, away = h, w
        if changed or last is None or (last - sl) >= every_s or sl == 0:
            rows.append(dict(period=per, secs_left=sl, home=home, away=away, margin=home - away, t_utc=p.get("wallclock")))
            last = sl
    return rows, home, away


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="20261021"); ap.add_argument("--end", default="20261218")
    ap.add_argument("--cache-dir", default="data/hist/games"); ap.add_argument("--out", default="data/hist/snapshots.csv")
    ap.add_argument("--burn-in", type=int, default=100); ap.add_argument("--max-games", type=int, default=600)
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True); os.makedirs(os.path.dirname(a.out), exist_ok=True)
    games = finished_games(a.start, a.end)
    games, ratings = add_elo(games)
    json.dump(ratings, open(os.path.join(os.path.dirname(a.out), "elo_ratings.json"), "w"), indent=1)
    use = games.iloc[a.burn_in:a.burn_in + a.max_games]
    print(f"{len(games)} finished regular-season games; training on {len(use)} after a {a.burn_in}-game Elo burn-in")
    out = []
    for i, g in enumerate(use.itertuples()):
        path = os.path.join(a.cache_dir, f"{g.game_id}.json")
        if os.path.exists(path):
            rows, fh, fa = json.load(open(path))
        else:
            try:
                s = get_json(f"{ESPN}/summary", {"event": g.game_id}, timeout=30)
            except Exception as e:
                print("skip", g.game_id, e); continue
            rows, fh, fa = snapshots(s.get("plays", [])); json.dump([rows, fh, fa], open(path, "w")); time.sleep(0.3)
        if (fh, fa) != (g.hs, g.as_):
            print("score mismatch, skip", g.game_id, (fh, fa), (g.hs, g.as_)); continue
        for r in rows:
            r.update(game_id=g.game_id, pre_logit=g.pre_logit, home_win=int(g.hs > g.as_))
        out += rows
        if i % 25 == 0: print(f"{i}/{len(use)} games")
    pd.DataFrame(out).to_csv(a.out, index=False)
    print("wrote", a.out, len(out), "rows from", len({r['game_id'] for r in out}), "games")


if __name__ == "__main__":
    main()
