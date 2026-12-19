"""Shared helpers: timestamps, game-clock parsing, play-by-play -> snapshots."""
import datetime as dt
import re

import requests

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


def utcnow_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


_clk = re.compile(r"PT(?:(\d+)M)?(?:([\d.]+)S)?")


def parse_clock(s):
    """'PT04M12.00S' -> 252.0 seconds remaining in the period."""
    m = _clk.fullmatch(s or "")
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2) or 0)


def secs_left(period, clock_s):
    """Seconds of game time remaining. Regulation = 4x12min; OT = 5min each,
    and we only count the current OT period (the game ends when it ends)."""
    if period <= 4:
        return (4 - period) * 720 + clock_s
    return clock_s


def get_json(url, params=None, timeout=10):
    r = requests.get(url, params=params, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r.json()


def pbp_to_snapshots(pbp, every_s=20):
    """Turn a cdn.nba.com play-by-play JSON into a list of dict snapshots.

    A snapshot is kept (a) whenever the score changes and (b) at least every
    `every_s` seconds of game time. Returns (rows, final_home, final_away).
    Each row: period, secs_left, home, away, margin (home-away), t_utc.
    """
    actions = pbp.get("game", {}).get("actions", [])
    rows, home, away, last_kept = [], 0, 0, None
    for a in actions:
        try:
            h = int(a.get("scoreHome", home) or home)
            w = int(a.get("scoreAway", away) or away)
        except ValueError:
            h, w = home, away
        per, clk = a.get("period"), parse_clock(a.get("clock"))
        if per is None or clk is None:
            continue
        sl = secs_left(per, clk)
        changed = (h != home) or (w != away)
        home, away = h, w
        if changed or last_kept is None or (last_kept - sl) >= every_s or sl == 0:
            rows.append(dict(period=per, secs_left=sl, home=home, away=away,
                             margin=home - away, t_utc=a.get("timeActual")))
            last_kept = sl
    return rows, home, away
