#!/usr/bin/env python3
"""Day 3: the pre-registered test (DEFINITIONS.md + Amendments 1-2).
For each run, excess(k) = gap_run(k) - mean(gap over its matched placebos)(k). Overreaction = mean excess(+60).
Reversal = slope of [gap(+300)-gap(+60)] on gap(+60) for runs minus the same slope for placebos.
Uncertainty: bootstrap resampling whole GAMES (2000 draws). Writes results/day3_results.json and results/day3_gap_paths.png."""
import json, sys
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

OFFS = [-60, 0, 60, 180, 300]; B = 2000; rng = np.random.default_rng(20261220)
G = [f"gap_{o}" for o in OFFS]


def prep(tag):
    R = pd.read_csv(f"results/events_{tag}.csv", dtype={"game": str}); P = pd.read_csv(f"results/placebo_{tag}.csv", dtype={"game": str})
    R = R[R.eligible == 1].dropna(subset=G).reset_index(drop=True); P = P.dropna(subset=G)
    pm = P.groupby("run_id")[G].mean().add_suffix("_pl"); R = R.merge(pm, left_on="run_id", right_index=True, how="inner")   # runs with >=1 placebo
    return R, P[P.run_id.isin(R.run_id)]


def slope(x, y):
    x = np.asarray(x); y = np.asarray(y)
    return np.nan if len(x) < 3 or x.std() == 0 else float(np.cov(x, y, bias=True)[0, 1] / x.var())


def stats(R, P):
    out = {f"gap{o}": R[f"gap_{o}"].mean() for o in OFFS}
    out.update({f"plac{o}": R[f"gap_{o}_pl"].mean() for o in OFFS})
    out.update({f"excess{o}": (R[f"gap_{o}"] - R[f"gap_{o}_pl"]).mean() for o in OFFS})
    out["rev_slope_run"] = slope(R["gap_60"], R["gap_300"] - R["gap_60"])
    Pm = P.merge(R[["run_id"]], on="run_id")
    out["rev_slope_plac"] = slope(Pm["gap_60"], Pm["gap_300"] - Pm["gap_60"])
    out["rev_slope_diff"] = out["rev_slope_run"] - out["rev_slope_plac"]
    out["reversal_mean_run"] = (R["gap_300"] - R["gap_60"]).mean(); out["reversal_mean_plac"] = (R["gap_300_pl"] - R["gap_60_pl"]).mean()
    out["reversal_mean_diff"] = out["reversal_mean_run"] - out["reversal_mean_plac"]
    return out


def boot(R, P):
    games = R.game.unique(); byg = {g: R[R.game == g] for g in games}; pby = {g: P[P.run_id.isin(byg[g].run_id)] for g in games}; res = []
    for _ in range(B):
        pick = rng.choice(games, len(games)); r = pd.concat([byg[g] for g in pick]); p = pd.concat([pby[g] for g in pick])
        s = stats(r, p); res.append(s)
    return pd.DataFrame(res)


def summarize(name, R, P, paths=False):
    s = stats(R, P); b = boot(R, P); keys = ["excess-60", "excess0", "excess60", "excess180", "excess300", "reversal_mean_diff", "rev_slope_diff"]
    out = dict(n_runs=len(R), n_games=int(R.game.nunique()), n_placebo=len(P), stats=s,
               ci={k: [float(b[k].quantile(.025)), float(b[k].quantile(.975))] for k in b.columns if k in s}, boot_share_pos_excess60=float((b["excess60"] > 0).mean()))
    print(f"\n--- {name}: {len(R)} runs in {R.game.nunique()} games, {len(P)} placebo moments ---")
    print("   mean gap, runs / placebo / excess [95% CI]   (gap > 0 = market favours the running team MORE than the baseline)")
    for o in OFFS:
        lo, hi = out["ci"][f"excess{o}"]; print(f"   t={o:+4d}s  runs {s[f'gap{o}']:+.4f}  placebo {s[f'plac{o}']:+.4f}  excess {s[f'excess{o}']:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    for k, lab in (("reversal_mean_diff", "excess drift +60 -> +300 s (runs minus placebo)"), ("rev_slope_diff", "reversal slope (runs minus placebo; negative = excess shrinks)")):
        lo, hi = out["ci"][k]; print(f"   {lab}: {s[k]:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    print(f"   share of bootstrap draws with excess(+60) > 0: {out['boot_share_pos_excess60']:.2f}")
    return out


def main():
    res = {}; R8, P8 = prep("primary"); R10, P10 = prep("robust10")
    res["primary_all"] = summarize("PRIMARY (>=8 pts) pooled", R8, P8)
    res["primary_backfill"] = summarize("PRIMARY backfill only (1-min prices)", R8[R8.source == "backfill"], P8[P8.source == "backfill"])
    res["primary_live"] = summarize("PRIMARY live only (second-level prices)", R8[R8.source == "live"], P8[P8.source == "live"]) if (R8.source == "live").sum() >= 5 else None
    res["robust10_all"] = summarize("ROBUSTNESS (>=10 pts) pooled", R10, P10)
    for nm, m in (("home runs", R8.direction == "home"), ("away runs", R8.direction == "away"), ("favourite running", (R8.sign * (R8.pre_prob - .5) > 0)), ("underdog running", (R8.sign * (R8.pre_prob - .5) <= 0))):
        res["primary_" + nm.replace(" ", "_")] = summarize(f"PRIMARY split: {nm}", R8[m], P8[P8.run_id.isin(R8[m].run_id)])
    json.dump(res, open("results/day3_results.json", "w"), indent=1, default=float)
    # picture: mean gap path, runs vs placebo, with game-bootstrap band on the difference shown in the title numbers
    fig, ax = plt.subplots(figsize=(7.2, 4.2)); s = res["primary_all"]["stats"]
    ax.axhline(0, color="#9c9c9c", lw=1)
    ax.plot(OFFS, [s[f"gap{o}"] for o in OFFS], "-o", color="#257de0", lw=2, ms=6); ax.plot(OFFS, [s[f"plac{o}"] for o in OFFS], "-o", color="#f47230", lw=2, ms=6)
    ax.text(OFFS[-1] + 8, s["gap300"], "after a run", color="#191919", va="center", fontsize=10); ax.text(OFFS[-1] + 8, s["plac300"], "matched placebo", color="#191919", va="center", fontsize=10)
    ax.set(xlabel="seconds after the run ends", ylabel="market minus baseline, signed toward the running team", xlim=(-80, 430))
    ax.set_title(f"Primary sample: {res['primary_all']['n_runs']} runs, {res['primary_all']['n_games']} games", fontsize=11, loc="left")
    for sp in ("top", "right"): ax.spines[sp].set_visible(False)
    plt.tight_layout(); plt.savefig("results/day3_gap_paths.png", dpi=140)

if __name__ == "__main__":
    main()
