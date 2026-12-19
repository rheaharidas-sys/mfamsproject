#!/usr/bin/env python3
"""Live collector using ESPN for scores/play-by-play (cdn.nba.com blocks some networks) + Polymarket prices.

    python collector_espn.py                 # all of today's NBA games
    python collector_espn.py --only LAL,DEN  # only games involving these team abbreviations

Output in data/raw/ (append-only JSONL, UTC stamps):
    <espnId>_market.jsonl  best bid/ask, mid, last trade, request send/recv times (HOME team token)
    <espnId>_pbp.jsonl     each NEW play, with ESPN's own real-world `wallclock` (1-second resolution)
    <espnId>_meta.json     which Polymarket market/token was matched (verify by eye once)
"""
import argparse, datetime as dt, json, logging, os, threading, time

from collector import Writer, book_snapshot  # reuse
from common import get_json, utcnow_iso

ESPN = os.environ.get("ESPN_BASE", "https://site.api.espn.com/apis/site/v2/sports/basketball/nba")
GAMMA = os.environ.get("GAMMA_BASE", "https://gamma-api.polymarket.com")
ABBR = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}  # ESPN -> usual
log = logging.getLogger("espn")
state = {}  # espn id -> pre/in/post


def parse_clock(disp):
    """'11:17' -> 677.0 ; '45.3' -> 45.3 ; '0.0' -> 0.0"""
    try:
        if ":" in disp:
            m, s = disp.split(":")
            return int(m) * 60 + float(s)
        return float(disp)
    except Exception:
        return None


def teams(ev):
    out = {}
    for c in ev["competitions"][0]["competitors"]:
        t = c["team"]
        out[c["homeAway"]] = dict(abbr=ABBR.get(t["abbreviation"], t["abbreviation"]).lower(),
                                  names={x.lower() for x in (t.get("name"), t.get("shortDisplayName"),
                                         t.get("displayName"), t.get("location")) if x})
    return out


def find_market(ev):
    tm = teams(ev)
    start = dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
    dates = {(start - dt.timedelta(hours=h)).strftime("%Y-%m-%d") for h in (4, 5)}  # ET date, DST-proof
    for d in sorted(dates):
        slug = f"nba-{tm['away']['abbr']}-{tm['home']['abbr']}-{d}"
        try:
            evs = get_json(f"{GAMMA}/events", {"slug": slug})
        except Exception as e:
            log.warning("gamma err %s: %s", slug, e); continue
        for e in evs or []:
            for m in e.get("markets", []):
                if m.get("sportsMarketType") != "moneyline" or m.get("slug") != e.get("slug"):
                    continue
                outs = json.loads(m["outcomes"]) if isinstance(m["outcomes"], str) else m["outcomes"]
                toks = json.loads(m["clobTokenIds"]) if isinstance(m["clobTokenIds"], str) else m["clobTokenIds"]
                hi = next((i for i, o in enumerate(outs) if o.lower() in tm["home"]["names"]), None)
                if hi is None:
                    log.warning("moneyline found but home team not in outcomes %s vs %s", outs, tm["home"]["names"]); continue
                return dict(token_home=toks[hi], token_away=toks[1 - hi], outcomes=outs, slug=slug, question=m.get("question"))
    log.warning("no Polymarket moneyline matched for %s@%s", tm["away"]["abbr"], tm["home"]["abbr"])
    return None


def worker(ev, out, poll):
    gid, tm = ev["id"], teams(ev)
    label = f"{tm['away']['abbr'].upper()}@{tm['home']['abbr'].upper()}"
    mw, pw = Writer(f"{out}/{gid}_market.jsonl"), Writer(f"{out}/{gid}_pbp.jsonl")
    market, last_try, seen, meta_done = None, 0, set(), False
    while True:
        st = state.get(gid, "pre")
        if market is None and time.time() - last_try > 60:
            last_try = time.time(); market = find_market(ev)
            if market: log.info("%s matched: %s %s", label, market["question"], market["outcomes"])
        if market and not meta_done:
            json.dump(dict(game=label, espn_id=gid, **market), open(f"{out}/{gid}_meta.json", "w"), indent=1); meta_done = True
        if market:
            try:
                row = book_snapshot(market["token_home"]); row.update(game_id=gid, game_status=st); mw.write(row)
            except Exception as e:
                log.warning("%s market err: %s", label, e)
        try:
            t_send = utcnow_iso()
            s = get_json(f"{ESPN}/summary", {"event": gid})
            t_recv = utcnow_iso()
            st = s.get("header", {}).get("competitions", [{}])[0].get("status", {}).get("type", {}).get("state", st)
            state[gid] = st
            for p in s.get("plays", []):
                if p["id"] in seen: continue
                seen.add(p["id"])
                pw.write(dict(id=p["id"], seq=p.get("sequenceNumber"), period=p.get("period", {}).get("number"),
                              clock=p.get("clock", {}).get("displayValue"), wallclock=p.get("wallclock"),
                              home=p.get("homeScore"), away=p.get("awayScore"), scoring=p.get("scoringPlay"),
                              score_value=p.get("scoreValue"), type=p.get("type", {}).get("text"),
                              text=p.get("text"), team_id=(p.get("team") or {}).get("id"),
                              t_send=t_send, t_recv=t_recv, game_id=gid))
        except Exception as e:
            log.warning("%s espn err: %s", label, e)
        if st == "post":
            log.info("%s final; done", label); return
        time.sleep(poll if st == "in" else max(poll, 15))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw"); ap.add_argument("--poll", type=float, default=3.0)
    ap.add_argument("--only", default=""); ap.add_argument("--sb-poll", type=float, default=60.0)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.makedirs(a.out, exist_ok=True)
    only = {x.strip().upper() for x in a.only.split(",") if x.strip()}
    threads = {}
    while True:
        try:
            evs = get_json(f"{ESPN}/scoreboard")["events"]
        except Exception as e:
            log.warning("scoreboard err: %s", e); time.sleep(a.sb_poll); continue
        for ev in evs:
            gid = ev["id"]; state[gid] = ev["status"]["type"]["state"]
            tm = teams(ev)
            if gid in threads or state[gid] == "post" or (only and not (only & {tm["home"]["abbr"].upper(), tm["away"]["abbr"].upper()})):
                continue
            t = threading.Thread(target=worker, args=(ev, a.out, a.poll), daemon=True); t.start(); threads[gid] = t
            log.info("tracking %s@%s (%s)", tm["away"]["abbr"].upper(), tm["home"]["abbr"].upper(), gid)
        if threads and not any(t.is_alive() for t in threads.values()) and all(s == "post" for s in state.values()):
            log.info("all games finished"); break
        time.sleep(a.sb_poll)


if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: pass
