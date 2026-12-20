"""Loading and cleaning one game's recorded data (ESPN play-by-play + Polymarket home-team token)."""
import json, datetime as dt, bisect
import numpy as np

GAMES = {"401910145": ("POR", "CHA"), "401910146": ("ORL", "ATL"), "401910147": ("CHI", "DAL"), "401910148": ("LAL", "DEN")}  # (away, home)


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def clock_s(c):
    if ":" in c:
        m, s = c.split(":"); return int(m) * 60 + float(s)
    return float(c)


def elapsed(period, clock):
    c = clock_s(clock)
    return (period - 1) * 720 + (720 - c) if period <= 4 else 2880 + (period - 5) * 300 + (300 - c)


def secs_left(period, clock):
    c = clock_s(clock)
    return (4 - period) * 720 + c if period <= 4 else c


def load_plays(path):
    """Plays in GAME order = (elapsed game time, ESPN sequence). ESPN sometimes inserts/corrects plays late, with stale
    scores; scores never fall in real basketball, so each team's score is the running maximum in game order."""
    p = [json.loads(l) for l in open(path)]
    for x in p:
        x["elapsed"] = elapsed(x["period"], x["clock"]); x["secs_left"] = secs_left(x["period"], x["clock"]); x["wall"] = ts(x["wallclock"])
        x["recv"] = ts(x["t_recv"])
    p.sort(key=lambda x: (x["elapsed"], int(x["seq"])))
    h = a = 0
    for x in p:
        h, a = max(h, x["home"] or 0), max(a, x["away"] or 0)
        x["H"], x["A"], x["margin"] = h, a, h - a
    return p


def load_market(path):
    """Home-token midpoint series. Time = midpoint of request send/receive. Rows with no mid or spread > 0.10 are dropped."""
    t, m, sp = [], [], []
    for l in open(path):
        r = json.loads(l)
        if r["mid"] is None or (r["best_ask"] - r["best_bid"]) > 0.10:
            continue
        t.append((ts(r["t_send"]) + ts(r["t_recv"])) / 2); m.append(r["mid"]); sp.append(r["best_ask"] - r["best_bid"])
    return np.array(t), np.array(m), np.array(sp)


def asof(t_arr, v_arr, when, max_stale=30.0):
    """Last observation at or before `when`; None if none, or older than max_stale seconds."""
    i = bisect.bisect_right(t_arr, when) - 1
    if i < 0 or when - t_arr[i] > max_stale:
        return None
    return float(v_arr[i])
