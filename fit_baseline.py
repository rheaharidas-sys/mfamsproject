#!/usr/bin/env python3
"""Fit the baseline model on snapshots.csv, test on held-out GAMES, make the calibration plot."""
import argparse
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import model


def calib(p, y, bins=10):
    b = pd.cut(p, np.linspace(0, 1, bins + 1), include_lowest=True)
    t = pd.DataFrame(dict(p=p, y=y, b=b)).groupby("b", observed=True).agg(pred=("p", "mean"), obs=("y", "mean"), n=("y", "size"))
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/hist/snapshots.csv")
    ap.add_argument("--out-model", default="data/baseline_params.json")
    ap.add_argument("--out-plot", default="data/calibration.png")
    a = ap.parse_args()
    df = pd.read_csv(a.data)
    games = df.game_id.unique()
    rng = np.random.default_rng(0)
    test_g = set(rng.choice(games, size=max(1, len(games) // 5), replace=False))  # split BY GAME, never by row
    tr, te = df[~df.game_id.isin(test_g)], df[df.game_id.isin(test_g)]
    params = model.fit(tr)
    p = model.predict(params, te.margin, te.secs_left, te.pre_logit)
    y = te.home_win.values
    brier, base = np.mean((p - y) ** 2), np.mean((y.mean() - y) ** 2)
    print("params:", {k: round(v, 3) for k, v in params.items()})
    print(f"train games {tr.game_id.nunique()}, test games {te.game_id.nunique()}, test rows {len(te)}")
    print(f"Brier score {brier:.4f} (always-predict-average: {base:.4f})")
    t = calib(p, y); print(t.round(3))
    model.save(params, a.out_model)
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    ax[0].plot([0, 1], [0, 1], "k--", lw=1); ax[0].plot(t.pred, t.obs, "o-")
    ax[0].set(xlabel="model probability", ylabel="how often home team actually won", title="Calibration (held-out games)")
    late = te.secs_left < 360
    t2 = calib(p[late], y[late]); ax[1].plot([0, 1], [0, 1], "k--", lw=1); ax[1].plot(t2.pred, t2.obs, "o-", color="C1")
    ax[1].set(xlabel="model probability", title="Last 6 minutes only")
    plt.tight_layout(); plt.savefig(a.out_plot, dpi=130)
    print("saved", a.out_model, a.out_plot)


if __name__ == "__main__":
    main()
