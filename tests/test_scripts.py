"""Offline tests for the desk scripts. Run: python3 tests/test_scripts.py"""
import ast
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


def run(script, *args, ok=True, env=None):
    r = subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True,
                       env=env or ENV)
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
    order("CCC", 200, 190, 213, sector="Tech"),       # R:R 1.3 -> veto
    order("DDD", 80, 79.5, 90, sector="Energy"),      # stop 0.6% -> veto
    order("EEE", 5, 4.7, 6, sector="Energy"),         # price < 10 -> veto
    order("FFF", 60, 57, 70, sector="Energy", avg_dollar_volume=1e6),  # illiquid -> veto
    order("GGG", 40, 38, 46, sector="Tech"),          # ok: 500 sh -> capped 375 (15%)
    order("HHH", 30, 28.5, 35, sector="Tech"),        # ok: 666 sh -> capped 500 (15%)
    {"symbol": "ZZZ", "side": "sell"},                # nothing held -> veto
    {"symbol": "III", "side": "buy", "entry": 20, "stop": 19, "target": 23},  # missing fields
])
out = gate("check", "--portfolio", pf, "--orders", orders, "--regime", "risk_on", "--date", D1)
ap = {o["symbol"]: o for o in out["approved"]}
vt = {o["symbol"]: o["reason"] for o in out["vetoed"]}
assert ap["AAA"]["shares"] == 150 and ap["AAA"]["binding_limit"] == "position_cap", ap["AAA"]
assert ap["BBB"]["shares"] == 300
assert ap["GGG"]["shares"] == 375
assert ap["HHH"]["shares"] == 500
assert "reward:risk" in vt["CCC"] and "stop distance" in vt["DDD"] and "below minimum" in vt["EEE"]
assert "dollar volume" in vt["FFF"]
assert "no long position" in vt["ZZZ"] and "missing fields" in vt["III"]
assert out["gross_exposure_after_pct"] == 60.0

# risk-sized (not capped) case: 1% of 100k = 1000 / (100-92) = 125 shares = 12.5%
o2 = write("o2.json", [order("JJJ", 100, 92, 120)])
assert gate("check", "--portfolio", pf, "--orders", o2, "--regime", "risk_on", "--date", D1)["approved"][0]["shares"] == 125

# sector limit: five Tech names held blocks a sixth
pf4 = write("pf4.json", {"equity": 100000, "cash": 25000, "positions": [
    {"symbol": f"T{i}", "qty": 100, "last": 100, "sector": "Tech"} for i in range(5)]})
r = gate("check", "--portfolio", pf4, "--orders", o2, "--regime", "risk_on", "--date", D1)
assert "sector limit" in r["vetoed"][0]["reason"]

# regime caps: neutral 75% and risk_off 70% gross; the exposure cap binds when the book is full
pf2 = write("pf2.json", {"equity": 100000, "cash": 55000, "positions": [
    {"symbol": "AAA", "qty": 150, "last": 100, "sector": "Tech"},
    {"symbol": "BBB", "qty": 300, "last": 50, "sector": "Health"},
    {"symbol": "GGG", "qty": 375, "last": 40, "sector": "Energy"}]})
r = gate("check", "--portfolio", pf2, "--orders", o2, "--regime", "neutral", "--date", D1)
assert r["approved"][0]["shares"] == 125 and r["approved"][0]["binding_limit"] == "risk"
pf2b = write("pf2b.json", {"equity": 100000, "cash": 35000, "positions": [
    {"symbol": "AAA", "qty": 500, "last": 100, "sector": "Tech"},
    {"symbol": "BBB", "qty": 300, "last": 50, "sector": "Health"}]})
r = gate("check", "--portfolio", pf2b, "--orders", o2, "--regime", "neutral", "--date", D1)
assert r["approved"][0]["shares"] == 100 and r["approved"][0]["binding_limit"] == "exposure_cap"
r = gate("check", "--portfolio", pf2b, "--orders", o2, "--regime", "risk_off", "--date", D1)
assert r["approved"][0]["shares"] == 50 and r["approved"][0]["binding_limit"] == "exposure_cap"
pf5 = write("pf5.json", {"equity": 100000, "cash": 30000, "positions": [
    {"symbol": "AAA", "qty": 700, "last": 100, "sector": "Tech"}]})
r = gate("check", "--portfolio", pf5, "--orders", o2, "--regime", "risk_off", "--date", D1)
assert not r["approved"] and "rounds to zero" in r["vetoed"][0]["reason"]

# options: sized in contracts from the premium budget, stop and target set by the gate
def option(sym, entry, **kw):
    o = {"symbol": sym, "side": "buy", "is_option": True, "entry": entry, "bid": round(entry - 0.05, 2),
         "ask": entry, "delta": 0.5, "open_interest": 5000, "underlying_price": 150,
         "setup": "long_call", "thesis": "t", "invalidation": "i"}
    o.update(kw)
    return o

r = gate("check", "--portfolio", pf, "--orders", write("op.json", [
    option("US.NVDA261218P150000", 8.30, delta=-0.44, setup="long_put"),   # 830 a contract -> 1
    option("AMD261218C250000", 3.00, underlying_price=250),                # 300 a contract -> 1 by the name cap
    option("QQQ261218C600000", 2.00, underlying_price=100),                # third option of the day -> 4 by the name cap
    option("PLTR261218C200000", 2.00, underlying_price=200),               # fourth new option -> daily limit veto
    option("NVDA261218C150000", 9.50),                                     # second NVDA option -> veto
    option("AAPL261127C230000", 4.00),                                     # 10 days to expiry -> veto
    option("IBM261218C300000", 4.00),                                      # not on the list -> veto
    option("MSFT261218C500000", 4.00, bid=3.00),                           # wide spread -> veto
    option("META261218C700000", 4.00, delta=0.10),                         # far out of the money -> veto
    order("NVDA261218C160000", 4, 2, 8, bid=3.95, ask=4, delta=0.4, open_interest=900,
          underlying_price=150),                                           # no is_option flag: still an option
]), "--regime", "risk_off", "--date", D1)
ap = {o["symbol"]: o for o in r["approved"]}
vt = {o["symbol"]: o["reason"] for o in r["vetoed"]}
nv = ap["NVDA261218P150000"]
assert nv["contracts"] == 1 and nv["stop"] == 4.15 and nv["target"] == 16.6 and nv["premium_usd"] == 830, nv
assert ap["AMD261218C250000"]["contracts"] == 1 and ap["AMD261218C250000"]["binding_limit"] == "name_notional"
assert ap["QQQ261218C600000"]["contracts"] == 4 and ap["QQQ261218C600000"]["binding_limit"] == "name_notional"
assert "daily new-option limit" in vt["PLTR261218C200000"] and "already held" in vt["NVDA261218C150000"]
assert "days to expiry" in vt["AAPL261127C230000"] and "underlying list" in vt["IBM261218C300000"]
assert "spread" in vt["MSFT261218C500000"] and "delta" in vt["META261218C700000"]
assert "already held" in vt["NVDA261218C160000"]
big = gate("check", "--portfolio", pf, "--orders", write("op1.json", [option("AVGO261218C400000", 16.00)]),
         "--regime", "risk_on", "--date", D1)                              # one contract costs 1,600 -> veto
assert "premium_per_trade" in big["vetoed"][0]["reason"]
assert "shares" not in nv and r["gross_exposure_after_pct"] == 1.93, r["gross_exposure_after_pct"]
# held options count at 100 per contract and cap the total premium at 5,000
pfo = write("pfo.json", {"equity": 100000, "cash": 95000, "positions": [
    {"symbol": "US.NVDA261218P150000", "qty": 1, "last": 9.00},
    {"symbol": "AMD261218C250000", "qty": 2, "last": 17.00}]})
r = gate("check", "--portfolio", pfo, "--orders", write("op2.json", [
    option("QQQ261218C600000", 8.00, underlying_price=100),                # 800 of premium room left -> veto
    {"symbol": "US.NVDA261218P150000", "side": "sell"}]), "--regime", "risk_on", "--date", D1)
assert "total_premium" in r["vetoed"][0]["reason"] and r["approved"][0]["contracts"] == 1, r
assert r["gross_exposure_after_pct"] == 4.3
# options switched off, and the options close-out date
lim0 = json.load(open(os.path.join(ROOT, "skills/risk-gate/risk_limits.json")))
lim0["allow_options"] = False
r = json.loads(run(GATE, "check", "--portfolio", pf, "--orders", write("op3.json", [option("NVDA261218C150000", 9.5)]),
                   "--regime", "risk_on", "--date", D1, env=dict(ENV, RISK_LIMITS=write("lim0.json", lim0))).stdout)
assert "options are disabled" in r["vetoed"][0]["reason"]
assert gate("status", "--equity", 100000, "--date", D1)["close_options"] is False

# sells of held positions are always approved, capped at the held quantity
sells = write("sells.json", [{"symbol": "AAA", "side": "sell", "qty": 999}])
assert gate("check", "--portfolio", pf2, "--orders", sells, "--regime", "risk_off", "--date", D1)["approved"][0]["shares"] == 150

# daily entry limit: six recorded entries block a seventh
for sym in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF"):
    gate("record", "--event", "entry", "--symbol", sym, "--date", D1)
r = gate("check", "--portfolio", pf2, "--orders", o2, "--regime", "risk_on", "--date", D1)
assert "daily new-entry limit" in r["vetoed"][0]["reason"]

# stop-outs: four in a day halt the day, and the halt clears next day
for sym in ("AAA", "BBB", "CCC", "DDD"):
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

assert gate("status", "--equity", 95000, "--date", "2026-11-25")["close_options"] is True
# calendar overlays: 25 and 27 Nov block new entries, other dates do not
for d in ("2026-11-25", "2026-11-27"):
    r = gate("check", "--portfolio", pf, "--orders", o2, "--regime", "risk_on", "--date", d)
    assert not r["approved"] and "calendar blackout" in r["vetoed"][0]["reason"], r
r = gate("check", "--portfolio", pf, "--orders", o2, "--regime", "risk_on", "--date", "2026-11-23")
assert r["approved"][0]["shares"] == 125
# a gross_factor of 0.5 halves the risk-on cap: 65% gross + 12.5% new order no longer fits
lim = json.load(open(os.path.join(ROOT, "skills/risk-gate/risk_limits.json")))
lim["calendar_overlays"] = {"2026-11-23": {"gross_factor": 0.5}}
ENV2 = dict(ENV, RISK_LIMITS=write("limits.json", lim))
r = json.loads(run(GATE, "check", "--portfolio", pf2b, "--orders", o2, "--regime", "risk_on",
                   "--date", "2026-11-23", env=ENV2).stdout)
assert not r["approved"] and "exposure_cap" in r["vetoed"][0]["reason"], r

# audit: fills must be covered by approvals
appr = write("appr.json", {"approved": [{"symbol": "AAA", "side": "buy", "shares": 150},
                                        {"symbol": "NVDA261218P150000", "side": "buy", "contracts": 1}]})
assert run(GATE, "audit", "--approved", appr, "--fills",
           write("f0.json", [{"symbol": "US.NVDA261218P150000", "side": "buy", "qty": 2}]), ok=False).returncode == 2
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
assert sess("2026-11-25T10:00:00-05:00")["is_pre_holiday"] is True
assert sess("2026-11-24T10:00:00-05:00")["is_pre_holiday"] is False
assert sess("2026-11-27T10:00:00-05:00")["is_pre_holiday"] is False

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

setup_tree = ast.parse(open(os.path.join(ROOT, "setup.py")).read())
deployments = next(ast.literal_eval(node.value) for node in setup_tree.body
                   if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "DEPLOYMENTS" for t in node.targets))
ant_times = []
ant_names = set()
for name, agent, cron, message in deployments:
    if message != "ANT_CHECK":
        continue
    ant_names.add(name)
    assert agent == "desk-lead"
    minutes, hours, day, month, weekday = cron.split()
    assert (day, month, weekday) == ("20", "11", "*")
    endpoints = [int(h) for h in hours.split("-")]
    for hour in range(endpoints[0], endpoints[-1] + 1):
        ant_times.extend(hour * 60 + int(m) for m in minutes.split(","))
assert ant_names == {"desk-scan-ant", "desk-ant-check", "desk-ant-check-half"}
assert sorted(ant_times) == list(range(10 * 60 + 2, 15 * 60 + 23, 10))
assert len(ant_times) == len(set(ant_times)) == 33
assert all(t % 60 not in (0, 15, 30, 40, 45, 50) for t in ant_times)

print("all tests passed")
