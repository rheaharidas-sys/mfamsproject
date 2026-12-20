# Results: do prices overreact to scoring runs? (pre-registered test; see DEFINITIONS.md incl. Amendments 1-2)

Primary sample: 161 runs (>= 8 points in <= 3 min) in 57 games, 772 matched placebo moments. 156 runs come from the 1-minute
backfill (out-of-fold baseline), 5 from the live second-level recordings. Game-level bootstrap, 2000 draws.

| seconds after run | gap, runs | gap, placebo | excess (95% CI) |
|---|---|---|---|
| -60 | -0.6 pts | +0.3 | -0.9 [-2.0, +0.3] |
| 0 | -5.3 | -0.3 | -5.0 [-6.1, -3.8] |
| +60 | -1.4 | -0.1 | **-1.3 [-2.4, -0.2]** |
| +180 | -0.8 | +0.1 | -0.9 [-2.0, +0.3] |
| +300 | -0.2 | +0.2 | -0.4 [-1.7, +0.9] |

gap > 0 means the market favours the running team more than the baseline model. Placebo gaps stay within +/-0.3 pts at every offset,
so the baseline is not itself biased in the matched states.

**Overreaction (excess at +60 s > 0): not found.** The point estimate is negative (market *behind* the baseline) with 99% of bootstrap
draws below zero. **Reversal:** no shrinking of an overreaction; the negative excess shrinks toward zero (+0.9 pts from +60 to +300 s,
CI [+0.1, +1.6]), i.e. a catch-up. The registered reversal slope is +0.06 [-0.06, +0.16] (no evidence of a reversal).
Robustness (>= 10 pts): same signs, excess(+60) = -1.4 [-3.1, +0.4], no catch-up (n = 84 runs).

## Caveats that decide how this is read
* **Minute resolution.** The backfill price at offset k is the last 1-minute point at or before t0+3+k, so it can be up to 60 s old.
  The large dip at 0 s and much of the dip at +60 s may simply be this staleness (price not yet updated), not a slow market.
  Do not claim "underreaction" from the backfill alone.
* **Live sample too small** (5 runs) to separate it. The confirmatory test is the live second-level data being recorded now.
* Runs within a game are correlated; the bootstrap resamples games (57), which is the honest unit.
* Eligibility, 8-point threshold and the sample split were fixed before any reaction was looked at (Amendment 2 and erratum).
