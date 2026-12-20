# Day 1 data audit (collected Sat 2026-12-19, 4 games, ESPN play-by-play + Polymarket home-team token)

| Game | Plays | Live price rows | Longest price gap | Rows with no mid | Feed lag median (p10-p90) | Final price vs result |
|---|---|---|---|---|---|---|
| POR@CHA (went to OT) | 523 | 2411 | 12 s | 64 | 30 s (19-61) | home lost, 1.5c OK |
| ORL@ATL | 482 | 2336 | 14 s | 41 | 30 s (20-50) | home won, 99.8c OK |
| CHI@DAL | 501 | 2221 | 4 s | 295 | 30 s (21-59) | home won, 99.8c OK |
| LAL@DEN | 496 | 2443 | 7 s | 40 | 30 s (20-54) | home lost, 1.5c OK |

Notes
- "No mid" rows are one-sided books (mostly lopsided late game); per DEFINITIONS they are dropped, and those moments are outside the eligible window anyway.
- Median spread 1c while live. Two games' final play captured was end of 4th quarter, not "End of Game" (collector stops when ESPN flips to final); scores are correct.
- Four games is a pilot-sized sample for the run analysis: expect a few dozen eligible runs at most. More nights are the main way to strengthen it.
