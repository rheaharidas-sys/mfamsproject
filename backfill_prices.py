#!/usr/bin/env python3
"""Backfill: download Polymarket 1-minute price history + ESPN play-by-play for FINISHED games.

    python backfill_prices.py                       # Dec 12 - Dec 18 (the days that still have 1-minute prices)
    python backfill_prices.py --start 20261212 --end 20261218

Polymarket keeps 1-minute history only for roughly the last 8 days, so run this as soon as possible.
Output (resumable, skips games already saved):
    data/backfill/<espnId>_prices.json   {meta..., "prices": [[unix_ts, price], ...]}  (home-team token midpoint, 60 s buckets)
    data/backfill/<espnId>_pbp.jsonl     play-by-play in the same format as the live collector
"""
import argparse, datetime as dt, json, logging, os, time

from common import get_json
from collector_espn import ESPN, teams, find_market

DATA_API = os.environ.get("DATA_API", "https://data-api.polymarket.com")
log = logging.getLogger("backfill")


def days(a, b):
    d = dt.datetime.strptime(a, "%Y%m%d")
    while d <= dt.datetime.strptime(b, "%Y%m%d"):
        yield d.strftime("%Y%m%d"); d += dt.timedelta(days=1)


def price_history(token, t0):
    out, cursor = [], None
    while True:
        q = {"tokenId": token, "start": t0 - 900, "end": t0 + 4 * 3600, "bucketSeconds": 60, "limit": 1000}
        if cursor: q["cursor"] = cursor
        r = get_json(f"{DATA_API}/v2/prices-history", q, timeout=30)
        out += [[x["timestamp"], x["price"]] for x in r.get("data", [])]
        pg = r.get("pagination", {})
        if not pg.get("has_more") or not pg.get("next_cursor"): break
        cursor = pg["next_cursor"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="20261212"); ap.add_argument("--end", default="20261218"); ap.add_argument("--out", default="data/backfill")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    os.makedirs(a.out, exist_ok=True)
    stats = dict(games=0, saved=0, skipped_existing=0, no_market=0, thin_prices=0)
    for day in days(a.start, a.end):
        try:
            evs = get_json(f"{ESPN}/scoreboard", {"dates": day, "limit": 100}).get("events", [])
        except Exception as e:
            log.warning("scoreboard %s failed: %s", day, e); continue
        for ev in evs:
            if ev["status"]["type"]["state"] != "post": continue
            gid = ev["id"]; stats["games"] += 1
            if os.path.exists(f"{a.out}/{gid}_prices.json") and os.path.exists(f"{a.out}/{gid}_pbp.jsonl"):
                stats["skipped_existing"] += 1; continue
            tm = teams(ev); label = f"{tm['away']['abbr'].upper()}@{tm['home']['abbr'].upper()} {day}"
            mk = None
            for attempt in range(4):          # Polymarket sometimes answers slowly or refuses a request; retry with a pause
                mk = find_market(ev)
                if mk: break
                time.sleep(3 * (attempt + 1))
            if not mk: stats["no_market"] += 1; log.warning("%s: no Polymarket moneyline market", label); continue
            t0 = int(dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).timestamp())
            try:
                prices = price_history(mk["token_home"], t0)
                s = get_json(f"{ESPN}/summary", {"event": gid}, timeout=30)
            except Exception as e:
                log.warning("%s: download failed: %s", label, e); continue
            if len(prices) < 100: stats["thin_prices"] += 1
            c = {x["homeAway"]: x for x in ev["competitions"][0]["competitors"]}
            meta = dict(game_id=gid, away=tm["away"]["abbr"], home=tm["home"]["abbr"], start=t0, token_home=mk["token_home"],
                        question=mk["question"], final_home=int(c["home"]["score"]), final_away=int(c["away"]["score"]), n_prices=len(prices))
            with open(f"{a.out}/{gid}_pbp.jsonl", "w") as f:
                for p in s.get("plays", []):
                    f.write(json.dumps(dict(id=p["id"], seq=p.get("sequenceNumber"), period=(p.get("period") or {}).get("number"),
                        clock=(p.get("clock") or {}).get("displayValue"), wallclock=p.get("wallclock"), home=p.get("homeScore"), away=p.get("awayScore"),
                        scoring=p.get("scoringPlay"), score_value=p.get("scoreValue"), type=(p.get("type") or {}).get("text"), text=p.get("text"),
                        team_id=(p.get("team") or {}).get("id"), t_send=None, t_recv=p.get("wallclock"), game_id=gid)) + "\n")
            json.dump(dict(meta, prices=prices), open(f"{a.out}/{gid}_prices.json", "w"))
            stats["saved"] += 1; log.info("%s: saved (%d price points, %d plays)", label, len(prices), len(s.get("plays", [])))
            time.sleep(1.0)
    print("DONE", stats)


if __name__ == "__main__":
    main()
