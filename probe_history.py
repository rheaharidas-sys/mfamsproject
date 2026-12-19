#!/usr/bin/env python3
"""Day-1 feasibility probe: does Polymarket give minute-level price history for a FINISHED NBA game?

    python probe_history.py nba-lal-bos-2026-12-17
Prints how many points come back at 1-minute fidelity. If you get ~150+ points spanning the game,
you can backfill past games and need far less live collection. If you get 0 or a handful, record live.
"""
import json, sys
from common import get_json

slug = sys.argv[1]
ev = get_json("https://gamma-api.polymarket.com/events", {"slug": slug})
if not ev:
    sys.exit(f"no event for slug {slug}")
for m in ev[0]["markets"]:
    outs = json.loads(m["outcomes"]) if isinstance(m["outcomes"], str) else m["outcomes"]
    toks = json.loads(m["clobTokenIds"]) if isinstance(m["clobTokenIds"], str) else m["clobTokenIds"]
    if len(outs) != 2 or {o.lower() for o in outs} & {"yes", "no", "over", "under"}:
        continue
    print("market:", m.get("question"), outs)
    for fid in (1, 5, 60):
        h = get_json("https://clob.polymarket.com/prices-history",
                     {"market": toks[0], "interval": "max", "fidelity": fid}).get("history", [])
        span = (h[-1]["t"] - h[0]["t"]) / 3600 if len(h) > 1 else 0
        print(f"  fidelity={fid:>3} min -> {len(h):>5} points over {span:.1f} h")
