#!/usr/bin/env python3
"""Live collector: Polymarket NBA moneyline prices + NBA play-by-play.

Run it BEFORE tip-off and leave it alone:
    python collector.py                 # all of today's games
    python collector.py --only LAL,BOS  # only games involving these tricodes
    python collector.py --map map.json  # manual market mapping (see README)

Output (append-only JSONL, every row stamped in UTC):
    data/raw/<gameId>_market.jsonl   best bid/ask, mid, last trade, request send/recv times
    data/raw/<gameId>_pbp.jsonl      each NEW play-by-play action, with the NBA's own timeActual
    data/raw/<gameId>_meta.json      which market/token was matched (VERIFY THIS BY EYE)
Raw data is never edited; all cleaning happens in later scripts.
"""
import argparse
import json
import logging
import os
import threading
import time

import requests

from common import UA, get_json, utcnow_iso

NBA_BASE = os.environ.get("NBA_BASE", "https://cdn.nba.com/static/json/liveData")
CLOB_BASE = os.environ.get("CLOB_BASE", "https://clob.polymarket.com")
GAMMA_BASE = os.environ.get("GAMMA_BASE", "https://gamma-api.polymarket.com")
NON_TEAM = {"yes", "no", "over", "under"}

log = logging.getLogger("collector")
stop_flag = threading.Event()
status = {}  # gameId -> gameStatus (1 scheduled, 2 live, 3 final), updated by main loop


class Writer:
    def __init__(self, path):
        self.f, self.lock = open(path, "a", buffering=1), threading.Lock()

    def write(self, obj):
        with self.lock:
            self.f.write(json.dumps(obj, separators=(",", ":")) + "\n")


def find_market(game):
    """Best-effort discovery of the Polymarket moneyline market for a game.
    Returns dict(token_home, token_away, outcomes, slug, question) or None."""
    home, away = game["homeTeam"], game["awayTeam"]
    date = game.get("gameEt", "")[:10]
    slug = f"nba-{away['teamTricode'].lower()}-{home['teamTricode'].lower()}-{date}"
    try:
        events = get_json(f"{GAMMA_BASE}/events", {"slug": slug})
    except Exception as e:  # noqa
        log.warning("gamma lookup failed for %s: %s", slug, e)
        return None
    if not events:
        log.warning("no Polymarket event for slug %s (use --map)", slug)
        return None
    home_names = {home["teamName"].lower(), home["teamCity"].lower(),
                  f"{home['teamCity']} {home['teamName']}".lower(), home["teamTricode"].lower()}
    for m in events[0].get("markets", []):
        try:
            outs = json.loads(m["outcomes"]) if isinstance(m["outcomes"], str) else m["outcomes"]
            toks = json.loads(m["clobTokenIds"]) if isinstance(m["clobTokenIds"], str) else m["clobTokenIds"]
        except Exception:
            continue
        if len(outs) != 2 or any(o.lower() in NON_TEAM for o in outs):
            continue
        if "spread" in (m.get("question", "") + m.get("slug", "")).lower():
            continue
        hi = next((i for i, o in enumerate(outs) if o.lower() in home_names), None)
        if hi is None:
            continue
        return dict(token_home=toks[hi], token_away=toks[1 - hi], outcomes=outs, slug=slug,
                    question=m.get("question"), market_slug=m.get("slug"))
    log.warning("event %s found but no moneyline market matched", slug)
    return None


def book_snapshot(token):
    t_send = utcnow_iso()
    b = get_json(f"{CLOB_BASE}/book", {"token_id": token})
    t_recv = utcnow_iso()
    bids = sorted(((float(x["price"]), float(x["size"])) for x in b.get("bids", [])), reverse=True)
    asks = sorted((float(x["price"]), float(x["size"])) for x in b.get("asks", []))
    bb, ba = (bids[0][0] if bids else None), (asks[0][0] if asks else None)
    row = dict(t_send=t_send, t_recv=t_recv, book_ts=b.get("timestamp"), best_bid=bb, best_ask=ba,
               mid=(bb + ba) / 2 if bb is not None and ba is not None else None,
               bids3=bids[:3], asks3=asks[:3])
    try:
        lt = get_json(f"{CLOB_BASE}/last-trade-price", {"token_id": token})
        row["last_trade"] = float(lt["price"]) if lt.get("price") not in (None, "") else None
        row["last_trade_side"] = lt.get("side")
    except Exception:
        row["last_trade"] = None
    return row


def worker(game, outdir, poll, manual):
    gid = game["gameId"]
    label = f"{game['awayTeam']['teamTricode']}@{game['homeTeam']['teamTricode']}"
    mw = Writer(os.path.join(outdir, f"{gid}_market.jsonl"))
    pw = Writer(os.path.join(outdir, f"{gid}_pbp.jsonl"))
    market, last_try, seen = None, 0, set()
    if gid in manual:
        market = dict(token_home=manual[gid]["token_home"], source="manual")
    while not stop_flag.is_set():
        st = status.get(gid, 1)
        now = time.time()
        if market is None and now - last_try > 60:
            last_try = now
            market = find_market(game)
            if market:
                log.info("%s matched market: %s | outcomes=%s", label, market["question"], market["outcomes"])
        if market and not os.path.exists(os.path.join(outdir, f"{gid}_meta.json")):
            json.dump(dict(game=label, **market), open(os.path.join(outdir, f"{gid}_meta.json"), "w"), indent=1)
        if market:
            try:
                row = book_snapshot(market["token_home"])
                row["game_id"], row["game_status"] = gid, st
                mw.write(row)
            except Exception as e:
                log.warning("%s market err: %s", label, e)
        if st >= 2 or True:  # try PBP always; it simply 404s before the game exists
            try:
                t_send = utcnow_iso()
                pbp = get_json(f"{NBA_BASE}/playbyplay/playbyplay_{gid}.json")
                t_recv = utcnow_iso()
                for a in pbp.get("game", {}).get("actions", []):
                    n = a.get("actionNumber")
                    if n in seen:
                        continue
                    seen.add(n)
                    keep = {k: a.get(k) for k in ("actionNumber", "period", "clock", "timeActual", "scoreHome",
                                                  "scoreAway", "actionType", "subType", "description",
                                                  "personId", "teamTricode", "isFieldGoal")}
                    keep.update(t_send=t_send, t_recv=t_recv, game_id=gid)
                    pw.write(keep)
            except requests.HTTPError:
                pass
            except Exception as e:
                log.warning("%s pbp err: %s", label, e)
        if st == 3:
            log.info("%s final; worker done", label)
            return
        time.sleep(poll if st == 2 else max(poll, 10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--poll", type=float, default=3.0, help="seconds between polls while live")
    ap.add_argument("--sb-poll", type=float, default=30.0, help="seconds between scoreboard checks")
    ap.add_argument("--only", default="", help="comma list of team tricodes")
    ap.add_argument("--map", default="", help="json {gameId: {token_home: ...}} manual mapping")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.makedirs(args.out, exist_ok=True)
    manual = json.load(open(args.map)) if args.map else {}
    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}

    threads = {}
    while not stop_flag.is_set():
        try:
            sb = get_json(f"{NBA_BASE}/scoreboard/todaysScoreboard_00.json")["scoreboard"]["games"]
        except Exception as e:
            log.warning("scoreboard err: %s", e)
            time.sleep(args.sb_poll)
            continue
        for g in sb:
            gid = g["gameId"]
            status[gid] = g["gameStatus"]
            tri = {g["homeTeam"]["teamTricode"], g["awayTeam"]["teamTricode"]}
            if gid in threads or g["gameStatus"] == 3 or (only and not (only & tri)):
                continue
            t = threading.Thread(target=worker, args=(g, args.out, args.poll, manual), daemon=True)
            t.start()
            threads[gid] = t
            log.info("tracking %s@%s (%s)", g["awayTeam"]["teamTricode"], g["homeTeam"]["teamTricode"], gid)
        if threads and not any(t.is_alive() for t in threads.values()):
            log.info("all tracked games finished")
            break
        if not threads and all(g["gameStatus"] == 3 for g in sb):
            log.info("no games left today")
            break
        time.sleep(args.sb_poll)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        stop_flag.set()
