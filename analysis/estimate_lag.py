#!/usr/bin/env python3
"""Estimate the single feed-delay L (DEFINITIONS.md): the shift in -90..+60 s that maximises the correlation between
|score change| and |price change|, pooled over all study games. Uses ONLY scoring events and price moves around them;
it never looks at what happens after runs. L means: a play with ESPN wallclock w is reflected in the price at w + L."""
import argparse, json
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from gamedata import GAMES, load_plays, load_market, asof

W = 6.0  # half-width (s) of the window over which a price change is measured


def events(plays):
    out, last = [], 0
    for x in plays:
        d = abs(x["margin"] - last)
        if d > 0: out.append((x["wall"], d))
        last = x["margin"]
    return out


def curve(ev, t, m, shifts):
    res = []
    for s in shifts:
        d, y = [], []
        for w, dm in ev:
            a, b, mid = asof(t, m, w + s - W), asof(t, m, w + s + W), asof(t, m, w + s)
            if None in (a, b, mid) or not (0.05 < mid < 0.95): continue
            d.append(dm); y.append(abs(b - a))
        res.append(np.corrcoef(d, y)[0, 1] if len(d) > 30 else np.nan)
    return np.array(res)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="data/raw"); ap.add_argument("--out", default="results")
    a = ap.parse_args()
    shifts = np.arange(-90, 61)
    pooled = {"d": {s: [] for s in shifts}, "y": {s: [] for s in shifts}}
    per = {}
    for g in GAMES:
        plays = load_plays(f"{a.raw}/{g}_pbp.jsonl"); t, m, _ = load_market(f"{a.raw}/{g}_market.jsonl"); ev = events(plays)
        per[g] = curve(ev, t, m, shifts)
        for s in shifts:
            for w, dm in ev:
                p0, p1, mid = asof(t, m, w + s - W), asof(t, m, w + s + W), asof(t, m, w + s)
                if None in (p0, p1, mid) or not (0.05 < mid < 0.95): continue
                pooled["d"][s].append(dm); pooled["y"][s].append(abs(p1 - p0))
    pool = np.array([np.corrcoef(pooled["d"][s], pooled["y"][s])[0, 1] for s in shifts])
    L = int(shifts[np.nanargmax(pool)])
    print("pooled argmax shift L = %+d s (corr %.3f); n events at L: %d" % (L, np.nanmax(pool), len(pooled["d"][L])))
    for g, c in per.items(): print("  game", g, GAMES[g], "own argmax %+d s (corr %.3f)" % (shifts[np.nanargmax(c)], np.nanmax(c)))
    near = shifts[pool >= np.nanmax(pool) - 0.02]
    print("  shifts within 0.02 of the max corr: %+d..%+d" % (near.min(), near.max()))
    # simple bootstrap over events (resampling plays) for the argmax
    rng = np.random.default_rng(0); idx_all = {s: np.array(pooled["d"][s]) for s in shifts}
    boots = []
    for _ in range(200):
        best, bs = -9, None
        for s in shifts[::3]:
            d, y = idx_all[s], np.array(pooled["y"][s]); k = rng.integers(0, len(d), len(d)); c = np.corrcoef(d[k], y[k])[0, 1]
            if c > best: best, bs = c, s
        boots.append(bs)
    print("  bootstrap (events resampled, 3-s grid) 5/50/95th pct of argmax: %s" % np.percentile(boots, [5, 50, 95]))
    json.dump({"L_seconds": L, "corr_at_L": float(np.nanmax(pool)), "range_within_0.02": [int(near.min()), int(near.max())],
               "per_game_argmax": {g: int(shifts[np.nanargmax(c)]) for g, c in per.items()}}, open(f"{a.out}/lag_estimate.json", "w"), indent=1)
    fig, ax = plt.subplots(figsize=(8, 4))
    for g, c in per.items(): ax.plot(shifts, c, lw=0.8, alpha=.6, label=f"{GAMES[g][0]}@{GAMES[g][1]}")
    ax.plot(shifts, pool, "k", lw=2, label="pooled"); ax.axvline(L, color="r", ls="--")
    ax.set(xlabel="shift s (price reacts at ESPN wallclock + s), seconds", ylabel="corr(|score change|, |price change|)", title=f"Feed-lag estimate: L = {L:+d} s"); ax.legend(fontsize=7)
    plt.tight_layout(); plt.savefig(f"{a.out}/lag_estimate.png", dpi=130)


if __name__ == "__main__":
    main()
