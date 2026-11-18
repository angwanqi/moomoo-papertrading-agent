"""Offline tests for the desk scripts. Run: python3 tests/test_scripts.py"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "skills/risk-gate/scripts/risk_gate.py")
JOURNAL = os.path.join(ROOT, "skills/trade-journal/scripts/journal.py")
SESSION = os.path.join(ROOT, "skills/market-calendar/scripts/session.py")
tmp = tempfile.mkdtemp()
ENV = dict(os.environ, DESK_HOME=os.path.join(tmp, "desk"))
ENV.pop("TELEGRAM_BOT_TOKEN", None)


def run(script, *args, ok=True):
    r = subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True, env=ENV)
    if ok and r.returncode != 0:
        raise AssertionError(r.stderr)
    return r


def gate(*args):
    return json.loads(run(GATE, *args).stdout)


def write(name, obj):
    path = os.path.join(tmp, name)
    with open(path, "w") as f:
        json.dump(obj, f)
    return path


def order(sym, entry, stop, target, sector="Tech", **kw):
    o = {"symbol": sym, "side": "buy", "entry": entry, "stop": stop, "target": target, "sector": sector,
         "setup": "breakout", "thesis": "t", "invalidation": "i", "avg_dollar_volume": 5e8}
    o.update(kw)
    return o


D1, D2 = "2026-11-17", "2026-11-18"

# status: fresh state is NORMAL
s = gate("status", "--equity", 100000, "--date", D1)
assert s["mode"] == "NORMAL" and s["new_entries_allowed"]

# check: sizing and vetoes
pf = write("pf.json", {"equity": 100000, "cash": 100000, "positions": []})
orders = write("orders.json", [
    order("AAA", 100, 96, 110),                       # risk-sized: 1000/4 = 250 sh = 25% -> capped at 15% = 150
    order("BBB", 50, 49, 53, sector="Health"),        # 1000/1 = 1000 sh = 50% -> capped 15% = 300
    order("CCC", 200, 190, 215, sector="Tech"),       # R:R 1.5 -> veto
    order("DDD", 80, 79.5, 90, sector="Energy"),      # stop 0.6% -> veto
    order("EEE", 5, 4.7, 6, sector="Energy"),         # price < 10 -> veto
    order("FFF", 60, 57, 70, sector="Energy", avg_dollar_volume=1e6),  # illiquid -> veto
    order("GGG", 40, 38, 46, sector="Tech"),          # ok: 500 sh -> capped 375 (15%)
    order("HHH", 30, 28.5, 35, sector="Tech"),        # fourth entry of the day -> entry-limit veto
    {"symbol": "ZZZ", "side": "sell"},                # nothing held -> veto
    {"symbol": "III", "side": "buy", "entry": 20, "stop": 19, "target": 23},  # missing fields
])
out = gate("check", "--portfolio", pf, "--orders", orders, "--regime", "risk_on", "--date", D1)
ap = {o["symbol"]: o for o in out["approved"]}
vt = {o["symbol"]: o["reason"] for o in out["vetoed"]}
assert ap["AAA"]["shares"] == 150 and ap["AAA"]["binding_limit"] == "position_cap", ap["AAA"]
assert ap["BBB"]["shares"] == 300
assert ap["GGG"]["shares"] == 375
assert "reward:risk" in vt["CCC"] and "stop distance" in vt["DDD"] and "below minimum" in vt["EEE"]
assert "dollar volume" in vt["FFF"] and "daily new-entry limit" in vt["HHH"]
assert "no long position" in vt["ZZZ"] and "missing fields" in vt["III"]
assert out["gross_exposure_after_pct"] == 45.0

# risk-sized (not capped) case: 1% of 100k = 1000 / (100-92) = 125 shares = 12.5%
o2 = write("o2.json", [order("JJJ", 100, 92, 120)])
assert gate("check", "--portfolio", pf, "--orders", o2, "--regime", "risk_on", "--date", D1)["approved"][0]["shares"] == 125

# sector limit: two Tech names held blocks a third
pf4 = write("pf4.json", {"equity": 100000, "cash": 80000, "positions": [
    {"symbol": "T1", "qty": 100, "last": 100, "sector": "Tech"},
    {"symbol": "T2", "qty": 100, "last": 100, "sector": "Tech"}]})
r = gate("check", "--portfolio", pf4, "--orders", o2, "--regime", "risk_on", "--date", D1)
assert "sector limit" in r["vetoed"][0]["reason"]

# regime caps: neutral = 50% gross with 45% already held -> only 5% room; risk_off -> veto
pf2 = write("pf2.json", {"equity": 100000, "cash": 55000, "positions": [
    {"symbol": "AAA", "qty": 150, "last": 100, "sector": "Tech"},
    {"symbol": "BBB", "qty": 300, "last": 50, "sector": "Health"},
    {"symbol": "GGG", "qty": 375, "last": 40, "sector": "Energy"}]})
r = gate("check", "--portfolio", pf2, "--orders", o2, "--regime", "neutral", "--date", D1)
assert r["approved"][0]["shares"] == 50 and r["approved"][0]["binding_limit"] == "exposure_cap"
r = gate("check", "--portfolio", pf2, "--orders", o2, "--regime", "risk_off", "--date", D1)
assert not r["approved"] and "rounds to zero" in r["vetoed"][0]["reason"]

# sells of held positions are always approved, capped at the held quantity
sells = write("sells.json", [{"symbol": "AAA", "side": "sell", "qty": 999}])
assert gate("check", "--portfolio", pf2, "--orders", sells, "--regime", "risk_off", "--date", D1)["approved"][0]["shares"] == 150

# daily entry limit: three recorded entries block a fourth
for sym in ("AAA", "BBB", "GGG"):
    gate("record", "--event", "entry", "--symbol", sym, "--date", D1)
r = gate("check", "--portfolio", pf2, "--orders", o2, "--regime", "risk_on", "--date", D1)
assert "daily new-entry limit" in r["vetoed"][0]["reason"]

# stop-outs: three in a day halt the day, and the halt clears next day
for sym in ("AAA", "BBB", "GGG"):
    gate("record", "--event", "stopout", "--symbol", sym, "--r", -1, "--date", D1)
assert gate("status", "--equity", 99000, "--date", D1)["mode"] == "HALT_DAY"
assert gate("status", "--equity", 99000, "--date", D2)["mode"] == "NORMAL"

# daily loss halt (2.5% from day start 99,000 -> 96,525)
assert gate("status", "--equity", 96500, "--date", D2)["mode"] == "HALT_DAY"
# drawdown from peak 100k: 5% -> REDUCED with half size on a new day
s = gate("status", "--equity", 94900, "--date", "2026-11-19")
assert s["mode"] == "REDUCED" and s["size_factor"] == 0.5
pf3 = write("pf3.json", {"equity": 94900, "cash": 94900, "positions": []})
assert gate("check", "--portfolio", pf3, "--orders", o2, "--regime", "risk_on",
            "--date", "2026-11-19")["approved"][0]["shares"] == 59  # 474.5 / 8
# 8% -> KILLED, sticky until resume
s = gate("status", "--equity", 91900, "--date", "2026-11-20")
assert s["mode"] == "KILLED" and s["flatten_all"]
assert gate("status", "--equity", 95000, "--date", "2026-11-20")["mode"] == "KILLED"
assert gate("resume", "--equity", 95000)["killed"] is False
assert gate("status", "--equity", 95000, "--date", "2026-11-20")["mode"] == "NORMAL"
# pause / resume
gate("pause")
assert gate("status", "--equity", 95000, "--date", "2026-11-20")["mode"] == "PAUSED"
gate("resume")

# audit: fills must be covered by approvals
appr = write("appr.json", {"approved": [{"symbol": "AAA", "side": "buy", "shares": 150}]})
assert run(GATE, "audit", "--approved", appr, "--fills",
           write("f1.json", [{"symbol": "AAA", "side": "buy", "qty": 150}])).returncode == 0
bad = run(GATE, "audit", "--approved", appr, "--fills",
          write("f2.json", [{"symbol": "AAA", "side": "buy", "qty": 151},
                            {"symbol": "XXX", "side": "buy", "qty": 1}]), ok=False)
assert bad.returncode == 2 and len(json.loads(bad.stdout)["breaches"]) == 2

# session clock
def sess(ts):
    return json.loads(run(SESSION, "--now", ts).stdout)

a = sess("2026-11-17T22:50:00+08:00")
assert a["phase"] == "open" and a["minutes_since_open"] == 20 and a["trading_date"] == "2026-11-17"
assert sess("2026-11-26T11:00:00-05:00")["is_trading_day"] is False
h = sess("2026-11-27T12:40:00-05:00")
assert h["is_half_day"] and h["minutes_to_close"] == 20 and h["is_last_session"]
assert sess("2026-11-27T13:05:00-05:00")["phase"] == "after_close"
assert sess("2026-11-21T11:00:00-05:00")["closed_reason"] == "weekend"

# journal + metrics + dashboard
run(JOURNAL, "decision", "--agent", "desk-lead", "--type", "plan", "--symbol", "aaa",
    "--text", "Buy <AAA> breakout", "--data", '{"conviction": 8}')
run(JOURNAL, "fill", "--symbol", "AAA", "--side", "buy", "--qty", 150, "--price", 100.05, "--note", "entry")
for v in (100000, 101000, 99990):
    run(JOURNAL, "equity", "--value", v, "--phase", "close")
m = json.loads(run(JOURNAL, "metrics").stdout)
assert m["equity"] == 99990 and m["fills"] == 1 and m["max_drawdown_pct"] == 1.0, m
dash = os.path.join(tmp, "dash.html")
run(JOURNAL, "dashboard", "--out", dash)
page = open(dash).read()
assert "&lt;AAA&gt;" in page and "<polyline" in page
day = json.loads(run(JOURNAL, "day").stdout)
assert day["decisions"][0]["symbol"] == "AAA" and day["fills"][0]["qty"] == 150

# notify without credentials must not fail
assert "not sent" in run(os.path.join(ROOT, "skills/telegram-notify/scripts/notify.py"), "hi").stdout
print("all tests passed")
