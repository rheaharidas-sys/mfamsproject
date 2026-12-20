#!/usr/bin/env python3
"""Run detection + placebo table for BOTH samples (Amendment 2): live (second-level book) and backfill (1-minute history).
    python analysis/build_events_v2.py --pts 8  --tag primary
    python analysis/build_events_v2.py --pts 10 --tag robust10
Writes results/events_<tag>.csv and results/placebo_<tag>.csv (column `source` = live | backfill). No price-reaction summaries here."""
import argparse, glob, json, os, sys
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import build_events as be, model
from gamedata import GAMES, load_plays, load_market, asof, ts

OFFS = be.OFFS


def oof_params(snap_csv):
    """game_id -> params from a model that never saw that game (5-fold GroupKFold by game, same as fit_baseline.py)."""
    df = pd.read_csv(snap_csv, dtype={"game_id": str}).reset_index(drop=True); out, pre = {}, {}
    for tr, te in GroupKFold(5).split(df, groups=df.game_id):
        prm = model.fit(df.iloc[tr])
        for g in df.game_id.iloc[te].unique(): out[g] = prm
    for g, v in df.groupby("game_id").pre_logit.first().items(): pre[g] = float(v)
    return out, pre


def load_backfill_game(g, d):
    meta = json.load(open(f"{d}/{g}_prices.json"))
    pl = [json.loads(l) for l in open(f"{d}/{g}_pbp.jsonl")]
    pl = [x for x in pl if x.get("period") and x.get("clock") and x.get("wallclock") and x.get("seq") not in (None, "")]
    tmp = f"/tmp/_pbp_{g}.jsonl"; open(tmp, "w").write("\n".join(json.dumps(x) for x in pl))
    plays = load_plays(tmp); pr = np.array(meta["prices"], float)
    return meta, plays, pr[:, 0], pr[:, 1]


def games_iter(a, L):
    """yield dict(source, g, away, home, plays, t, m, params, pre_l, pre_p, stale)"""
    elo = json.load(open(f"{a.res}/elo_ratings_dec18.json")); full = model.load(f"{a.res}/baseline_params.json")
    if a.source in ("live", "both"):
        for g, (away, home) in GAMES.items():
            plays = load_plays(f"{a.raw}/{g}_pbp.jsonl"); t, m, _ = load_market(f"{a.raw}/{g}_market.jsonl")
            p, l = be.elo_pre(elo, home, away)
            yield dict(source="live", g=g, away=away, home=home, plays=plays, t=t, m=m, params=full, pre_l=l, pre_p=p, stale=30.0)
    if a.source in ("backfill", "both"):
        oof, pre = oof_params(a.snap)
        for f in sorted(glob.glob(f"{a.backfill}/*_prices.json")):
            g = os.path.basename(f)[:9]
            if g not in oof: continue
            meta, plays, t, m = load_backfill_game(g, a.backfill)
            l = pre[g]; p = 1 / (1 + np.exp(-l))
            yield dict(source="backfill", g=g, away=meta["away"].upper(), home=meta["home"].upper(), plays=plays, t=t, m=m, params=oof[g], pre_l=l, pre_p=p, stale=900.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pts", type=int, default=8); ap.add_argument("--tag", default="primary"); ap.add_argument("--source", default="both")
    ap.add_argument("--raw", default="data/raw"); ap.add_argument("--backfill", default="data/backfill"); ap.add_argument("--res", default="results")
    ap.add_argument("--snap", default="data/hist/snapshots.csv")
    a = ap.parse_args(); be.RUN_PTS = a.pts
    L = json.load(open(f"{a.res}/lag_estimate.json"))["L_seconds"]; rng = np.random.default_rng(20261220 + a.pts)
    runs, cand, G = [], [], {}
    for gm in games_iter(a, L):
        g, plays, params, pre_l, pre_p = gm["g"], gm["plays"], gm["params"], gm["pre_l"], gm["pre_p"]
        cm = np.maximum.accumulate([x["wall"] for x in plays]); G[g] = dict(gm, cm=cm)
        S = be.states(plays); cond = [be.run_cond(S, k) for k in range(len(S))]; last_ev = -1e9
        wp = lambda sl, mg: float(model.predict(params, [mg], [max(sl, 0)], [pre_l])[0])
        run_el = [S[k]["el"] for k in range(len(S)) if abs(cond[k][0]) >= a.pts]
        for k in range(1, len(S)):
            sw, st = cond[k]
            if abs(sw) < a.pts or S[k]["el"] < last_ev + be.SPACING: continue
            last_ev = S[k]["el"]; x = plays[S[k]["i"]]; t0 = x["wall"]
            flags = sorted({q["type"] for q in plays if t0 - 90 <= q["wall"] <= t0 and be.FLAG.search((q["type"] or "") + " " + (q["text"] or ""))})
            wb, wa = wp(S[st]["sl"], S[st]["m"]), wp(S[k]["sl"], S[k]["m"]); why = []
            if S[k].get("per", 1) > 4: why.append("overtime")
            if not (120 <= S[k]["sl"] <= 2640): why.append("outside_2_44min")
            if not (0.03 <= wb <= 0.97 and 0.03 <= wa <= 0.97): why.append("wp_extreme")
            if abs(S[k]["m"]) > 20: why.append("margin_gt20")
            if flags: why.append("flag:" + "|".join(flags))
            row = dict(source=gm["source"], game=g, away=gm["away"], home=gm["home"], direction="home" if sw > 0 else "away", sign=1 if sw > 0 else -1,
                       swing=abs(sw), t0=t0, secs_left=S[k]["sl"], period=S[k].get("per"), margin=S[k]["m"], game_secs=min(S[k]["el"] - S[st]["el"], be.RUN_WIN),
                       wp_before=wb, wp_after=wa, home_fav=int(pre_p > 0.5), pre_prob=pre_p, eligible=int(not why), excluded_because=";".join(why))
            for o in OFFS:
                T = t0 + o; mk = asof(gm["t"], gm["m"], T + L, gm["stale"]); bs, _ = be.wp_at(plays, cm, params, pre_l, T)
                row[f"mkt_{o}"], row[f"base_{o}"] = mk, bs; row[f"gap_{o}"] = None if mk is None or bs is None else row["sign"] * (mk - bs)
            runs.append(row)
        for k in range(1, len(S)):
            el = S[k]["el"]
            if S[k].get("per", 1) > 4 or not (120 <= S[k]["sl"] <= 2640) or abs(S[k]["m"]) > 20: continue
            if any(el - be.RUN_WIN <= e <= el for e in run_el): continue
            w = wp(S[k]["sl"], S[k]["m"])
            if 0.03 <= w <= 0.97: cand.append(dict(game=g, t0=S[k]["wall"], secs_left=S[k]["sl"], margin=S[k]["m"], home_fav=int(pre_p > 0.5), wp=w))
    R = pd.DataFrame(runs); C = pd.DataFrame(cand); R.insert(0, "run_id", range(1, len(R) + 1)); pl = []
    for r in R[R.eligible == 1].itertuples():
        pool = C[(C.home_fav == r.home_fav) & ((C.secs_left - r.secs_left).abs() <= 120) & ((C.margin - r.margin).abs() <= 3) & ~((C.game == r.game) & ((C.t0 - r.t0).abs() < 300))]
        pool = pool[pool.game.map(lambda x: G[x]["source"]) == r.source]          # placebo comes from the same data source as its run
        for c in pool.iloc[rng.permutation(len(pool))[:5]].itertuples():
            g_ = G[c.game]; row = dict(run_id=r.run_id, source=r.source, game=c.game, sign=r.sign, t0=c.t0, secs_left=c.secs_left, margin=c.margin, wp=c.wp, n_pool=len(pool))
            for o in OFFS:
                T = c.t0 + o; mk = asof(g_["t"], g_["m"], T + L, g_["stale"]); bs, _ = be.wp_at(g_["plays"], g_["cm"], g_["params"], g_["pre_l"], T)
                row[f"mkt_{o}"], row[f"base_{o}"] = mk, bs; row[f"gap_{o}"] = None if mk is None or bs is None else r.sign * (mk - bs)
            pl.append(row)
    P = pd.DataFrame(pl); R.to_csv(f"{a.res}/events_{a.tag}.csv", index=False); P.to_csv(f"{a.res}/placebo_{a.tag}.csv", index=False)
    need = [f"gap_{o}" for o in OFFS]; ok = R[R.eligible == 1]
    print(f"== {a.tag}: run >= {a.pts} pts in <= {be.RUN_WIN} game-s, L={L:+d}s ==")
    for s in sorted(R.source.unique()):
        e = ok[ok.source == s]; print(f"  [{s}] games {R[R.source==s].game.nunique()} | events {int((R.source==s).sum())} | eligible {len(e)} in {e.game.nunique()} games | all-offsets ok {int(e[need].notna().all(axis=1).sum())} | placebo rows {int((P.source==s).sum()) if len(P) else 0}")
    print("  excluded reasons:", R[R.eligible == 0].excluded_because.str.split(";").explode().str.replace(r"flag:.*", "flag", regex=True).value_counts().to_dict())
    print("  eligible events per game (mean):", round(len(ok) / max(R.game.nunique(), 1), 2), "| direction:", ok.direction.value_counts().to_dict())

if __name__ == "__main__":
    main()
