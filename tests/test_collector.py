"""Spin up a fake NBA + Polymarket server, run collector.py against it, check output."""
import json, os, subprocess, sys, threading, time, shutil
from http.server import BaseHTTPRequestHandler, HTTPServer

T0 = time.time()
GAME = dict(gameId="0022600999", gameStatus=1, gameEt="2026-12-19T19:30:00-05:00",
            homeTeam=dict(teamTricode="BOS", teamName="Celtics", teamCity="Boston"),
            awayTeam=dict(teamTricode="LAL", teamName="Lakers", teamCity="Los Angeles"))


def phase():
    t = time.time() - T0
    return 1 if t < 3 else (2 if t < 10 else 3)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = self.path
        if "todaysScoreboard" in p:
            g = dict(GAME, gameStatus=phase()); return self.send(dict(scoreboard=dict(games=[g])))
        if "playbyplay_" in p:
            if phase() == 1: return self.send({}, 404)
            n = int((time.time() - T0 - 3) * 2) + 1
            acts = [dict(actionNumber=i, period=1, clock=f"PT{11 - i // 6:02d}M{(59 - 10 * (i % 6)) % 60:02d}.00S",
                         timeActual="2026-12-20T00:40:00.0Z", scoreHome=2 * i, scoreAway=i, actionType="2pt")
                    for i in range(1, n + 1)]
            return self.send(dict(game=dict(actions=acts)))
        if p.startswith("/events"):
            return self.send([dict(markets=[
                dict(question="Lakers vs Celtics: spread", slug="x-spread", outcomes='["Lakers","Celtics"]', clobTokenIds='["S1","S2"]'),
                dict(question="Lakers vs Celtics", slug="x", outcomes='["Lakers","Celtics"]', clobTokenIds='["A_LAL","B_BOS"]')])])
        if p.startswith("/book"):
            return self.send(dict(timestamp="123", bids=[dict(price="0.40", size="10"), dict(price="0.55", size="5")],
                                  asks=[dict(price="0.60", size="7"), dict(price="0.58", size="3")]))
        if p.startswith("/last-trade-price"):
            return self.send(dict(price="0.57", side="BUY"))
        self.send({}, 404)


srv = HTTPServer(("127.0.0.1", 8765), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
out = "/tmp/coll_test"; shutil.rmtree(out, ignore_errors=True)
env = dict(os.environ, NBA_BASE="http://127.0.0.1:8765", CLOB_BASE="http://127.0.0.1:8765", GAMMA_BASE="http://127.0.0.1:8765")
# scoreboard path in collector is NBA_BASE + /scoreboard/..., mock matches on substring
r = subprocess.run([sys.executable, "collector.py", "--out", out, "--poll", "1", "--sb-poll", "2"],
                   env=env, capture_output=True, text=True, timeout=60, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
print(r.stderr[-900:])
m = [json.loads(l) for l in open(f"{out}/0022600999_market.jsonl")]
p = [json.loads(l) for l in open(f"{out}/0022600999_pbp.jsonl")]
meta = json.load(open(f"{out}/0022600999_meta.json"))
print("market rows", len(m), "| pbp rows", len(p), "| unique actions", len({x['actionNumber'] for x in p}))
print("meta token_home:", meta["token_home"], "(expect B_BOS)")
print("first market row:", {k: m[0][k] for k in ("best_bid", "best_ask", "mid", "last_trade", "game_status")})
assert meta["token_home"] == "B_BOS" and abs(m[0]["mid"] - 0.565) < 1e-9
assert len(p) == len({x["actionNumber"] for x in p}) > 5
assert {x["game_status"] for x in m} >= {1, 2}
print("COLLECTOR TEST PASSED")
