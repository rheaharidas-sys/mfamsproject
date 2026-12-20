#!/usr/bin/env python3
"""Detect runs (DEFINITIONS.md) and build the event + placebo tables. Reads lag L from results/lag_estimate.json.
Writes results/events.csv and results/placebo.csv. Does NOT summarise price reactions (that is the analysis step)."""
import argparse, bisect, json, re
import numpy as np, pandas as pd
import sys, os; sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from gamedata import GAMES, load_plays, load_market, asof
import model

OFFS = [-60, 0, 60, 180, 300]
RUN_PTS, RUN_WIN, SPACING = 10, 180, 300
FLAG = re.compile(r"technical|ejec|injur", re.I)


def elo_pre(r, home, away, adv=70.0):
    p = 1 / (1 + 10 ** (-(r[home] - r[away] + adv) / 400)); return p, float(np.log(p / (1 - p)))


def states(plays):
    """One state per change of margin (plus the opening 0-0), in game order."""
    S, last = [dict(i=-1, el=0.0, m=0, sl=2880.0, wall=plays[0]["wall"] - 1)], 0
    for i, x in enumerate(plays):
        if x["margin"] != last:
            S.append(dict(i=i, el=x["elapsed"], m=x["margin"], sl=x["secs_left"], wall=x["wall"], per=x["period"])); last = x["margin"]
    return S


def run_cond(S, k):
    """Net swing ending at state k within RUN_WIN game-seconds. Returns (swing, start_index): swing>0 home, <0 away."""
    lo = S[k]["el"] - RUN_WIN
    # include the last state at or before the window start (the margin the window began with)
    j = k
    while j > 0 and S[j - 1]["el"] >= lo: j -= 1
    # the margin in force at the window start is the previous state's, unless a score lands exactly at the start
    if j > 0 and S[j]["el"] > lo: j -= 1
    win = range(j, k)
    if not win: return 0, k
    up = S[k]["m"] - min(S[i]["m"] for i in win); dn = max(S[i]["m"] for i in win) - S[k]["m"]
    if up >= dn: return up, min(win, key=lambda i: (S[i]["m"], -i))
    return -dn, max(win, key=lambda i: (S[i]["m"], i))


def wp_at(plays, cummax_wall, params, pre_logit, when):
    """Baseline home win prob. for the game state at real time `when` (last play with wallclock <= when)."""
    i = bisect.bisect_right(cummax_wall, when) - 1
    if i < 0: return None, None
    x = plays[i]
    return float(model.predict(params, [x["margin"]], [x["secs_left"]], [pre_logit])[0]), i


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="data/raw"); ap.add_argument("--res", default="results")
    a = ap.parse_args()
    L = json.load(open(f"{a.res}/lag_estimate.json"))["L_seconds"]; params = model.load(f"{a.res}/baseline_params.json")
    elo = json.load(open(f"{a.res}/elo_ratings_dec18.json")); rng = np.random.default_rng(20261220)
    runs, cand, log = [], [], {"detected": 0, "after_spacing": 0}
    G = {}
    for g, (away, home) in GAMES.items():
        plays = load_plays(f"{a.raw}/{g}_pbp.jsonl"); t, m, sp = load_market(f"{a.raw}/{g}_market.jsonl")
        pre_p, pre_l = elo_pre(elo, home, away); cm = np.maximum.accumulate([x["wall"] for x in plays])
        G[g] = dict(plays=plays, t=t, m=m, pre_p=pre_p, pre_l=pre_l, cm=cm)
        S = states(plays); cond = [run_cond(S, k) for k in range(len(S))]
        last_ev = -1e9
        def wp(sl, mg): return float(model.predict(params, [mg], [max(sl, 0)], [pre_l])[0])
        # the registered run test applies at every state; run_ok marks states inside a run-qualifying swing
        run_state_el = [S[k]["el"] for k in range(len(S)) if abs(cond[k][0]) >= RUN_PTS]
        for k in range(1, len(S)):
            sw, st = cond[k]
            if abs(sw) < RUN_PTS: continue
            log["detected"] += 1
            if S[k]["el"] < last_ev + SPACING: continue
            last_ev = S[k]["el"]; log["after_spacing"] += 1
            x = plays[S[k]["i"]]; t0 = x["wall"]
            flags = sorted({q["type"] for q in plays if t0 - 90 <= q["wall"] <= t0 and FLAG.search((q["type"] or "") + " " + (q["text"] or ""))})
            wb, wa = wp(S[st]["sl"], S[st]["m"]), wp(S[k]["sl"], S[k]["m"])
            reasons = []
            if S[k].get("per", 1) > 4: reasons.append("overtime")
            if not (120 <= S[k]["sl"] <= 2640): reasons.append("outside_2_44min")
            if not (0.03 <= wb <= 0.97 and 0.03 <= wa <= 0.97): reasons.append("wp_extreme")
            if abs(S[k]["m"]) > 20: reasons.append("margin_gt20")
            if flags: reasons.append("flag:" + "|".join(flags))
            row = dict(game=g, away=away, home=home, direction="home" if sw > 0 else "away", sign=1 if sw > 0 else -1, swing=abs(sw),
                       t0=t0, secs_left=S[k]["sl"], period=S[k].get("per"), margin=S[k]["m"], game_secs=min(S[k]["el"] - S[st]["el"], RUN_WIN),
                       wp_before=wb, wp_after=wa, home_fav=int(pre_p > 0.5), pre_prob=pre_p, eligible=int(not reasons), excluded_because=";".join(reasons))
            for o in OFFS:
                T = t0 + o
                mk = asof(t, m, T + L); bs, _ = wp_at(plays, cm, params, pre_l, T)
                row[f"mkt_{o}"], row[f"base_{o}"] = mk, bs
                row[f"gap_{o}"] = None if mk is None or bs is None else row["sign"] * (mk - bs)
            runs.append(row)
        # placebo candidates: every play-state in the registered study window with no run-qualifying swing in the previous 180 game-s
        for k in range(1, len(S)):
            el = S[k]["el"]
            if S[k].get("per", 1) > 4 or not (120 <= S[k]["sl"] <= 2640) or abs(S[k]["m"]) > 20: continue
            if any(el - RUN_WIN <= e <= el for e in run_state_el): continue
            w = wp(S[k]["sl"], S[k]["m"])
            if not (0.03 <= w <= 0.97): continue
            cand.append(dict(game=g, t0=S[k]["wall"], secs_left=S[k]["sl"], margin=S[k]["m"], home_fav=int(pre_p > 0.5), wp=w, elapsed=el))
    R = pd.DataFrame(runs); C = pd.DataFrame(cand)
    R.insert(0, "run_id", range(1, len(R) + 1)); pl = []
    for r in R[R.eligible == 1].itertuples():
        pool = C[(C.home_fav == r.home_fav) & ((C.secs_left - r.secs_left).abs() <= 120) & ((C.margin - r.margin).abs() <= 3) & ~((C.game == r.game) & ((C.t0 - r.t0).abs() < 300))]
        pick = pool.iloc[rng.permutation(len(pool))[:5]]
        for c in pick.itertuples():
            row = dict(run_id=r.run_id, game=c.game, sign=r.sign, t0=c.t0, secs_left=c.secs_left, margin=c.margin, wp=c.wp, n_pool=len(pool))
            G_ = G[c.game]
            for o in OFFS:
                T = c.t0 + o; mk = asof(G_["t"], G_["m"], T + L); bs, _ = wp_at(G_["plays"], G_["cm"], params, G_["pre_l"], T)
                row[f"mkt_{o}"], row[f"base_{o}"] = mk, bs; row[f"gap_{o}"] = None if mk is None or bs is None else r.sign * (mk - bs)
            pl.append(row)
    P = pd.DataFrame(pl)
    R.to_csv(f"{a.res}/events.csv", index=False); P.to_csv(f"{a.res}/placebo.csv", index=False)
    print("lag L used: %+d s" % L)
    print("run-qualifying states detected:", log["detected"], "| events after 300-s spacing:", len(R))
    print("eligible events:", int(R.eligible.sum()), "| excluded reasons:", R[R.eligible == 0].excluded_because.str.split(";").explode().str.replace(r"flag:.*", "flag", regex=True).value_counts().to_dict())
    print("eligible per game:", R[R.eligible == 1].game.value_counts().to_dict(), "| direction:", R[R.eligible == 1].direction.value_counts().to_dict())
    ok = R[R.eligible == 1]; need = [f"gap_{o}" for o in OFFS]
    print("eligible with all 5 offsets available (price+baseline):", int(ok[need].notna().all(axis=1).sum()), "of", len(ok))
    print("placebo rows:", len(P), "| runs with >=1 placebo:", P.run_id.nunique(), "| median pool size:", None if P.empty else int(P.n_pool.median()), "| placebo rows with all offsets:", int(P[need].notna().all(axis=1).sum()))
    print("candidate placebo moments:", len(C))

if __name__ == "__main__":
    main()
