#!/usr/bin/env python3
"""Fit the baseline win-probability model.

1. Honest accuracy check: 5-fold cross-validation SPLIT BY GAME (every game is predicted by a model that never saw it).
   A single 20% test split is only ~60 games, too noisy to judge calibration by eye; this uses all games.
2. Final model: refit on ALL games, saved to data/baseline_params.json (this is what the study uses).
"""
import argparse
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.model_selection import GroupKFold
import model


def calib(p, y, bins=10):
    b = pd.cut(p, np.linspace(0, 1, bins + 1), include_lowest=True)
    return pd.DataFrame(dict(p=p, y=y, b=b)).groupby("b", observed=True).agg(pred=("p", "mean"), obs=("y", "mean"), n=("y", "size"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/hist/snapshots.csv")
    ap.add_argument("--out-model", default="data/baseline_params.json")
    ap.add_argument("--out-plot", default="data/calibration.png")
    a = ap.parse_args()
    df = pd.read_csv(a.data).reset_index(drop=True)
    p = np.zeros(len(df))
    for tr, te in GroupKFold(5).split(df, groups=df.game_id):
        prm = model.fit(df.iloc[tr])
        p[te] = model.predict(prm, df.margin.iloc[te], df.secs_left.iloc[te], df.pre_logit.iloc[te])
    y = df.home_win.values
    study = ((df.secs_left >= 120) & (df.secs_left <= 2640)).values
    print(f"{df.game_id.nunique()} games, {len(df)} rows. Cross-validated by game:")
    print(f"  Brier all moments {np.mean((p-y)**2):.4f} | study window (2-44 min left) {np.mean((p[study]-y[study])**2):.4f} | always-predict-average {np.mean((y.mean()-y)**2):.4f}")
    print(f"  mean predicted {p.mean():.3f} vs mean actual {y.mean():.3f}")
    t = calib(p[study], y[study]); print(t.round(3))
    print("  worst bin gap (study window, bins with n>200): %.3f" % max(abs(r.pred - r.obs) for r in t.itertuples() if r.n > 200))
    params = model.fit(df); model.save(params, a.out_model)
    print("final params (all games):", {k: round(v, 3) for k, v in params.items()}, "->", a.out_model)
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    for axi, mask, title, c in ((ax[0], study, "Study window (2-44 min left)", "C0"), (ax[1], (df.secs_left < 360).values, "Last 6 minutes (noisier)", "C1")):
        tt = calib(p[mask], y[mask]); axi.plot([0, 1], [0, 1], "k--", lw=1); axi.plot(tt.pred, tt.obs, "o-", color=c)
        axi.set(xlabel="model probability", title=title + ", cross-validated")
    ax[0].set_ylabel("how often home team actually won")
    plt.tight_layout(); plt.savefig(a.out_plot, dpi=130); print("saved", a.out_plot)


if __name__ == "__main__":
    main()
