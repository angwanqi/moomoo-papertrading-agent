#!/usr/bin/env python3
"""Deterministic risk gate for the trading desk.

No model decides anything in here. Agents propose; this script sizes, approves or vetoes.
State lives in $DESK_HOME/state/risk_state.json so it survives across sessions.

Commands:
  status  --equity E [--date YYYY-MM-DD]        update peak/day state, print the desk mode
  check   --portfolio P --orders O --regime R   size and approve/veto proposed orders
  record  --event entry|stopout|exit --symbol S [--r X]
  audit   --approved A --fills F                reconcile fills against approvals
  pause | resume [--equity E] | kill            human controls
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
DESK_HOME = os.environ.get("DESK_HOME", "/data/.qoder/awareness/desk")
STATE_PATH = os.path.join(DESK_HOME, "state", "risk_state.json")
LIMITS_PATH = os.environ.get("RISK_LIMITS", os.path.join(HERE, "..", "risk_limits.json"))
REGIMES = ("risk_on", "neutral", "risk_off")


def today_et():
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        if default is None:
            raise
        return default


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_PATH)


def load_state():
    return load_json(STATE_PATH, default={
        "peak_equity": None, "date": None, "day_start_equity": None,
        "stopouts_today": 0, "entries_today": 0,
        "paused": False, "killed": False, "last_equity": None,
        "closed_trades": 0, "sum_r": 0.0,
    })


def evaluate(state, limits, equity, date):
    """Roll the day if needed, update peak, and return the desk mode."""
    if state.get("date") != date:
        state.update(date=date, day_start_equity=equity, stopouts_today=0, entries_today=0)
    if state.get("peak_equity") is None or equity > state["peak_equity"]:
        state["peak_equity"] = equity
    state["last_equity"] = equity

    dd = 100 * (state["peak_equity"] - equity) / state["peak_equity"]
    day_loss = 100 * (state["day_start_equity"] - equity) / state["day_start_equity"]
    reasons = []
    if dd >= limits["drawdown_kill_pct"]:
        state["killed"] = True

    if state.get("killed"):
        mode = "KILLED"
        reasons.append(f"kill switch: drawdown {dd:.2f}% (limit {limits['drawdown_kill_pct']}%) or manual kill")
    elif state.get("paused"):
        mode = "PAUSED"
        reasons.append("paused by human")
    elif day_loss >= limits["daily_loss_halt_pct"]:
        mode = "HALT_DAY"
        reasons.append(f"daily loss {day_loss:.2f}% >= {limits['daily_loss_halt_pct']}%")
    elif state["stopouts_today"] >= limits["max_stopouts_per_day"]:
        mode = "HALT_DAY"
        reasons.append(f"{state['stopouts_today']} stop-outs today")
    elif dd >= limits["drawdown_reduce_pct"]:
        mode = "REDUCED"
        reasons.append(f"drawdown {dd:.2f}% >= {limits['drawdown_reduce_pct']}%: size x{limits['reduce_factor']}")
    else:
        mode = "NORMAL"

    return {
        "mode": mode,
        "new_entries_allowed": mode in ("NORMAL", "REDUCED"),
        "flatten_all": mode == "KILLED",
        "size_factor": limits["reduce_factor"] if mode == "REDUCED" else 1.0,
        "equity": equity,
        "peak_equity": state["peak_equity"],
        "drawdown_pct": round(dd, 3),
        "day_loss_pct": round(day_loss, 3),
        "stopouts_today": state["stopouts_today"],
        "entries_today": state["entries_today"],
        "reasons": reasons,
        "date": date,
    }


def cmd_status(a, limits):
    state = load_state()
    out = evaluate(state, limits, a.equity, a.date or today_et())
    save_state(state)
    print(json.dumps(out, indent=2))


def cmd_check(a, limits):
    if a.regime not in REGIMES:
        sys.exit(f"regime must be one of {REGIMES}")
    pf = load_json(a.portfolio)
    orders = load_json(a.orders)
    if isinstance(orders, dict):
        orders = orders.get("orders", [])
    state = load_state()
    equity = float(pf["equity"])
    status = evaluate(state, limits, equity, a.date or today_et())
    save_state(state)

    positions = {p["symbol"]: p for p in pf.get("positions", []) if float(p.get("qty", 0)) != 0}
    gross = sum(abs(float(p["qty"]) * float(p["last"])) for p in positions.values())
    cash = float(pf.get("cash", equity - gross))
    sectors = {}
    for p in positions.values():
        s = p.get("sector") or "unknown"
        sectors[s] = sectors.get(s, 0) + 1
    gross_cap = equity * limits["gross_exposure_pct"][a.regime] / 100
    entries_left = limits["max_new_entries_per_day"] - state["entries_today"]
    n_positions = len(positions)

    approved, vetoed = [], []
    for o in orders:
        sym = str(o.get("symbol", "")).upper()
        side = str(o.get("side", "")).lower()

        def veto(reason):
            vetoed.append({"symbol": sym, "side": side, "reason": reason})

        if side == "sell":
            held = float(positions.get(sym, {}).get("qty", 0))
            if held <= 0:
                veto("no long position to sell (shorting is disabled)" if not limits["allow_short"]
                     else "short selling not implemented in this gate")
                continue
            want = float(o.get("qty") or held)
            approved.append({"symbol": sym, "side": "sell", "shares": int(min(want, held)),
                             "reason": o.get("reason", "exit")})
            continue
        if side != "buy":
            veto("side must be buy or sell")
            continue

        if not status["new_entries_allowed"]:
            veto(f"desk mode {status['mode']}: no new entries"); continue
        missing = [k for k in ("entry", "stop", "target", "thesis", "invalidation", "setup", "sector")
                   if o.get(k) in (None, "")]
        if missing:
            veto("missing fields: " + ", ".join(missing)); continue
        entry, stop, target = float(o["entry"]), float(o["stop"]), float(o["target"])
        if o.get("is_option") and not limits["allow_options"]:
            veto("options are disabled"); continue
        if o.get("is_leveraged_etf") and not limits["allow_leveraged_etfs"]:
            veto("leveraged ETFs are disabled"); continue
        if entry < limits["min_price"]:
            veto(f"price {entry} below minimum {limits['min_price']}"); continue
        adv = float(o.get("avg_dollar_volume") or 0)
        if adv < limits["min_avg_dollar_volume"]:
            veto(f"average dollar volume {adv:,.0f} below minimum"); continue
        if not stop < entry < target:
            veto("need stop < entry < target for a long"); continue
        stop_pct = 100 * (entry - stop) / entry
        if stop_pct < limits["min_stop_pct"] or stop_pct > limits["max_stop_pct"]:
            veto(f"stop distance {stop_pct:.2f}% outside {limits['min_stop_pct']}-{limits['max_stop_pct']}%"); continue
        rr = (target - entry) / (entry - stop)
        if rr < limits["min_reward_risk"]:
            veto(f"reward:risk {rr:.2f} below {limits['min_reward_risk']}"); continue
        if sym in positions:
            veto("already held: adding to positions is not allowed"); continue
        if entries_left <= 0:
            veto("daily new-entry limit reached"); continue
        if n_positions >= limits["max_positions"]:
            veto("maximum number of positions reached"); continue
        sector = o["sector"]
        if sectors.get(sector, 0) >= limits["max_per_sector"]:
            veto(f"sector limit reached for {sector}"); continue

        risk_budget = equity * limits["risk_per_trade_pct"] / 100 * status["size_factor"]
        shares = math.floor(risk_budget / (entry - stop))
        caps = {"risk": shares,
                "position_cap": math.floor(equity * limits["max_position_pct"] / 100 / entry),
                "exposure_cap": math.floor(max(0.0, gross_cap - gross) / entry),
                "cash": math.floor(max(0.0, cash) / entry)}
        shares = min(caps.values())
        if shares < 1:
            binding = min(caps, key=caps.get)
            veto(f"size rounds to zero (binding limit: {binding}, regime {a.regime})"); continue

        notional = shares * entry
        gross += notional
        cash -= notional
        n_positions += 1
        entries_left -= 1
        sectors[sector] = sectors.get(sector, 0) + 1
        positions[sym] = {"symbol": sym, "qty": shares, "last": entry, "sector": sector}
        approved.append({
            "symbol": sym, "side": "buy", "shares": shares, "entry_limit": entry,
            "stop": stop, "target": target, "risk_usd": round(shares * (entry - stop), 2),
            "notional_usd": round(notional, 2), "pct_of_equity": round(100 * notional / equity, 2),
            "reward_risk": round(rr, 2), "binding_limit": min(caps, key=caps.get),
            "setup": o["setup"], "sector": sector,
        })

    out = {"status": status, "regime": a.regime, "approved": approved, "vetoed": vetoed,
           "gross_exposure_after_pct": round(100 * gross / equity, 2)}
    if a.out:
        with open(a.out, "w") as f:
            json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


def cmd_record(a, limits):
    state = load_state()
    if state.get("date") != (a.date or today_et()):
        sys.exit("run `status` first today so the day state is initialised")
    if a.event == "entry":
        state["entries_today"] += 1
    else:
        if a.event == "stopout":
            state["stopouts_today"] += 1
        state["closed_trades"] = state.get("closed_trades", 0) + 1
        state["sum_r"] = round(state.get("sum_r", 0.0) + (a.r or 0.0), 4)
    save_state(state)
    print(json.dumps({"ok": True, "event": a.event, "symbol": a.symbol,
                      "stopouts_today": state["stopouts_today"],
                      "entries_today": state["entries_today"],
                      "closed_trades": state["closed_trades"], "sum_r": state["sum_r"]}))


def cmd_audit(a, limits):
    approved = load_json(a.approved).get("approved", [])
    fills = load_json(a.fills)
    allowed = {}
    for o in approved:
        if o["side"] == "buy":
            allowed[o["symbol"]] = allowed.get(o["symbol"], 0) + o["shares"]
    bought, breaches = {}, []
    for f in fills:
        if str(f.get("side", "")).lower() == "buy":
            s = str(f["symbol"]).upper()
            bought[s] = bought.get(s, 0) + float(f["qty"])
    for s, q in bought.items():
        if q > allowed.get(s, 0):
            breaches.append({"symbol": s, "bought": q, "approved": allowed.get(s, 0)})
    print(json.dumps({"clean": not breaches, "breaches": breaches}, indent=2))
    sys.exit(0 if not breaches else 2)


def cmd_control(a, limits):
    state = load_state()
    if a.cmd == "pause":
        state["paused"] = True
    elif a.cmd == "kill":
        state["killed"] = True
    elif a.cmd == "resume":
        state["paused"] = False
        if state.get("killed"):
            state["killed"] = False
            # Restart drawdown tracking from here, otherwise the kill re-triggers at once.
            eq = a.equity or state.get("last_equity")
            if eq:
                state["peak_equity"] = eq
    save_state(state)
    print(json.dumps({"ok": True, "paused": state["paused"], "killed": state["killed"],
                      "peak_equity": state.get("peak_equity")}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status"); s.add_argument("--equity", type=float, required=True); s.add_argument("--date")
    c = sub.add_parser("check")
    c.add_argument("--portfolio", required=True); c.add_argument("--orders", required=True)
    c.add_argument("--regime", required=True); c.add_argument("--out"); c.add_argument("--date")
    r = sub.add_parser("record")
    r.add_argument("--event", choices=["entry", "stopout", "exit"], required=True)
    r.add_argument("--symbol", required=True); r.add_argument("--r", type=float); r.add_argument("--date")
    au = sub.add_parser("audit"); au.add_argument("--approved", required=True); au.add_argument("--fills", required=True)
    sub.add_parser("pause"); sub.add_parser("kill")
    rs = sub.add_parser("resume"); rs.add_argument("--equity", type=float)
    a = p.parse_args()
    limits = load_json(LIMITS_PATH)
    {"status": cmd_status, "check": cmd_check, "record": cmd_record, "audit": cmd_audit,
     "pause": cmd_control, "kill": cmd_control, "resume": cmd_control}[a.cmd](a, limits)


if __name__ == "__main__":
    main()
