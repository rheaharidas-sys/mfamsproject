"""Fake season in the cdn.nba.com formats. Team strengths are hidden; scoring odds depend on them."""
import json, os, datetime as dt
import numpy as np

rng = np.random.default_rng(1)
teams = [f"T{i:02d}" for i in range(30)]
strength = dict(zip(teams, rng.normal(0, 1, 30)))
os.makedirs("/tmp/synth/pbp", exist_ok=True)
dates, start = {}, dt.datetime(2026, 10, 22, 23, tzinfo=dt.timezone.utc)
gid = 0
for day in range(150):
    order = rng.permutation(teams)
    games = []
    for k in range(0, 30, 2):
        h, a = order[k], order[k + 1]
        gid += 1; g = f"00226{gid:05d}"
        hs = as_ = 0; acts = []; t = start + dt.timedelta(days=day)
        n = 0
        for poss in range(220):                      # ~220 scoring chances per game
            per, left = 1 + poss // 55, 720 - (poss % 55) * 13
            home_ball = poss % 2 == 0
            s = strength[h] - strength[a]
            p = 0.46 + 0.012 * (s if home_ball else -s) + (0.006 if home_ball else 0)
            if rng.random() < p:
                pts = 3 if rng.random() < .3 else 2
                if home_ball: hs += pts
                else: as_ += pts
                n += 1
                acts.append(dict(actionNumber=n, period=per, clock=f"PT{left // 60:02d}M{left % 60:02d}.00S",
                                 timeActual=(t + dt.timedelta(seconds=poss * 30)).isoformat().replace("+00:00", "Z"),
                                 scoreHome=str(hs), scoreAway=str(as_), actionType="2pt"))
        if hs == as_: hs += 1; acts[-1]["scoreHome"] = str(hs)
        json.dump(dict(game=dict(actions=acts)), open(f"/tmp/synth/pbp/{g}.json", "w"))
        games.append(dict(gameId=g, gameStatus=3, gameDateTimeUTC=t.isoformat().replace("+00:00", "Z"),
                          homeTeam=dict(teamTricode=h, score=hs), awayTeam=dict(teamTricode=a, score=as_)))
    dates[day] = dict(games=games)
json.dump(dict(leagueSchedule=dict(gameDates=list(dates.values()))), open("/tmp/synth/schedule.json", "w"))
print("synthetic games:", gid)
