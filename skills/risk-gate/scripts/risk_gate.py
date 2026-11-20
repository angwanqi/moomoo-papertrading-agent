#!/usr/bin/env python3
"""Deterministic risk gate for the trading desk.

No model decides anything in here. Agents propose; this script sizes, approves or vetoes.
State lives in $DESK_HOME/state/risk_state.json so it survives across sessions.

Commands:
  status  --equity E [--date YYYY-MM-DD]        update peak/day state, print the desk mode
  check   --portfolio P --orders O --regime R   size and approve/veto proposed orders
  record  --event entry|stopout|exit --symbol S [--r X]   (an option contract symbol is detected)
  audit   --approved A --fills F                reconcile fills against approvals
  pause | resume [--equity E] | kill            human controls
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
DESK_HOME = os.environ.get("DESK_HOME", "/mnt/memory/trading-desk-state/desk")
STATE_PATH = os.path.join(DESK_HOME, "state", "risk_state.json")
LIMITS_PATH = os.environ.get("RISK_LIMITS", os.path.join(HERE, "..", "risk_limits.json"))
REGIMES = ("risk_on", "neutral", "risk_off")
# Option contract code as the broker writes it: root, YYMMDD, C or P, strike x 1000.
OPTION_RE = re.compile(r"^([A-Z]{1,6})(\d{6})([CP])(\d+)$")
OPTION_MULTIPLIER = 100


def norm(symbol):
    return str(symbol or "").upper().split(".")[-1].strip()


def parse_option(symbol):
    """Contract details from the symbol itself, so a missing flag cannot turn contracts into shares."""
    m = OPTION_RE.match(norm(symbol))
    if not m:
        return None
    return {"underlying": m.group(1), "expiry": dt.datetime.strptime(m.group(2), "%y%m%d").date(),
            "option_type": "call" if m.group(3) == "C" else "put", "strike": int(m.group(4)) / 1000}


def position_value(p):
    return abs(float(p["qty"]) * float(p["last"])) * (OPTION_MULTIPLIER if parse_option(p["symbol"]) else 1)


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
        "stopouts_today": 0, "entries_today": 0, "option_entries_today": 0,
        "paused": False, "killed": False, "last_equity": None,
        "closed_trades": 0, "sum_r": 0.0,
    })


def evaluate(state, limits, equity, date):
    """Roll the day if needed, update peak, and return the desk mode."""
    if state.get("date") != date:
        state.update(date=date, day_start_equity=equity, stopouts_today=0, entries_today=0,
                     option_entries_today=0)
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
        "option_entries_today": state.get("option_entries_today", 0),
        "close_options": bool(limits.get("options")) and date >= limits["options"]["exit_by_date"],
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
    date = a.date or today_et()
    status = evaluate(state, limits, equity, date)
    save_state(state)
    overlay = limits.get("calendar_overlays", {}).get(date, {})

    positions = {norm(p["symbol"]): dict(p, symbol=norm(p["symbol"]))
                 for p in pf.get("positions", []) if float(p.get("qty", 0)) != 0}
    gross = sum(position_value(p) for p in positions.values())
    cash = float(pf.get("cash", equity - gross))
    sectors = {}
    for p in positions.values():
        if parse_option(p["symbol"]):
            continue
        s = p.get("sector") or "unknown"
        sectors[s] = sectors.get(s, 0) + 1
    opt = limits.get("options", {})
    option_entries_left = opt.get("max_new_per_day", 0) - state.get("option_entries_today", 0)
    gross_cap = equity * limits["gross_exposure_pct"][a.regime] / 100 * overlay.get("gross_factor", 1.0)
    entries_left = limits["max_new_entries_per_day"] - state["entries_today"]
    n_positions = len([p for p in positions.values() if not parse_option(p["symbol"])])

    approved, vetoed = [], []
    for o in orders:
        sym = norm(o.get("symbol"))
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
            unit = "contracts" if parse_option(sym) else "shares"
            approved.append({"symbol": sym, "side": "sell", unit: int(min(want, held)),
                             "reason": o.get("reason", "exit")})
            continue
        if side != "buy":
            veto("side must be buy or sell")
            continue

        if not status["new_entries_allowed"]:
            veto(f"desk mode {status['mode']}: no new entries"); continue
        if overlay.get("no_new_entries"):
            veto(f"calendar blackout on {date}: no new entries"); continue
        contract = parse_option(sym)
        if contract or o.get("is_option"):
            if not limits["allow_options"] or not opt:
                veto("options are disabled"); continue
            if not contract:
                veto("option symbol must look like NVDA261218P150000"); continue
            missing = [k for k in ("entry", "bid", "ask", "delta", "open_interest", "underlying_price",
                                   "thesis", "invalidation", "setup") if o.get(k) in (None, "")]
            if missing:
                veto("missing fields: " + ", ".join(missing)); continue
            premium, bid, ask = float(o["entry"]), float(o["bid"]), float(o["ask"])
            under, spot = contract["underlying"], float(o["underlying_price"])
            days = (contract["expiry"] - dt.date.fromisoformat(date)).days
            if under not in opt["underlyings"]:
                veto(f"{under} is not on the options underlying list"); continue
            if date >= opt["exit_by_date"]:
                veto(f"no new options on or after {opt['exit_by_date']}"); continue
            if days < opt["min_days_to_expiry"]:
                veto(f"{days} days to expiry, minimum {opt['min_days_to_expiry']}"); continue
            if not 0 < bid <= ask or premium < opt["min_premium"]:
                veto(f"bad quote or premium below {opt['min_premium']}"); continue
            if premium > ask * 1.02:
                veto(f"entry {premium} is above the ask {ask}"); continue
            spread = 100 * (ask - bid) / ((ask + bid) / 2)
            if spread > opt["max_spread_pct"]:
                veto(f"bid-ask spread {spread:.1f}% above {opt['max_spread_pct']}%"); continue
            if not opt["min_abs_delta"] <= abs(float(o["delta"])) <= opt["max_abs_delta"]:
                veto(f"delta {o['delta']} outside {opt['min_abs_delta']}-{opt['max_abs_delta']}"); continue
            if float(o["open_interest"]) < opt["min_open_interest"]:
                veto(f"open interest below {opt['min_open_interest']}"); continue
            held_options = [p for p in positions.values() if parse_option(p["symbol"])]
            if any(parse_option(p["symbol"])["underlying"] == under for p in held_options):
                veto(f"an option on {under} is already held"); continue
            if len(held_options) >= opt["max_positions"]:
                veto("maximum number of option positions reached"); continue
            if option_entries_left <= 0:
                veto("daily new-option limit reached"); continue
            cost = premium * OPTION_MULTIPLIER
            premium_held = sum(position_value(p) for p in held_options)
            name_notional = sum(position_value(p) for p in positions.values() if p["symbol"] == under)
            caps = {"premium_per_trade": math.floor(opt["max_premium_per_trade_usd"] * status["size_factor"] / cost),
                    "total_premium": math.floor(max(0.0, opt["max_total_premium_usd"] - premium_held) / cost),
                    "name_notional": math.floor(max(0.0, equity * opt["max_name_notional_pct"] / 100 - name_notional)
                                                / (spot * OPTION_MULTIPLIER)),
                    "exposure_cap": math.floor(max(0.0, gross_cap - gross) / cost),
                    "cash": math.floor(max(0.0, cash) / cost)}
            contracts = min(caps.values())
            if contracts < 1:
                binding = min(caps, key=caps.get)
                veto(f"size rounds to zero (binding limit: {binding}, regime {a.regime})"); continue
            gross += contracts * cost
            cash -= contracts * cost
            option_entries_left -= 1
            positions[sym] = {"symbol": sym, "qty": contracts, "last": premium}
            approved.append({
                "symbol": sym, "side": "buy", "is_option": True, "contracts": contracts,
                "entry_limit": premium, "stop": round(premium * (1 - opt["stop_loss_pct"] / 100), 2),
                "target": round(premium * (1 + opt["profit_target_pct"] / 100), 2),
                "premium_usd": round(contracts * cost, 2),
                "risk_usd": round(contracts * cost * opt["stop_loss_pct"] / 100, 2),
                "pct_of_equity": round(100 * contracts * cost / equity, 2),
                "underlying": under, "option_type": contract["option_type"], "strike": contract["strike"],
                "expiry": contract["expiry"].isoformat(), "days_to_expiry": days,
                "exit_by_date": opt["exit_by_date"], "binding_limit": min(caps, key=caps.get),
                "setup": o["setup"],
            })
            continue

        missing = [k for k in ("entry", "stop", "target", "thesis", "invalidation", "setup", "sector")
                   if o.get(k) in (None, "")]
        if missing:
            veto("missing fields: " + ", ".join(missing)); continue
        entry, stop, target = float(o["entry"]), float(o["stop"]), float(o["target"])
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
        if stop_pct < limits["min_stop_pct"] - 0.01 or stop_pct > limits["max_stop_pct"] + 0.01:
            veto(f"stop distance {stop_pct:.2f}% outside {limits['min_stop_pct']}-{limits['max_stop_pct']}%"); continue
        rr = (target - entry) / (entry - stop)
        # A target rounded to the cent can compute a hair under the floor; allow 1% of R.
        if rr < limits["min_reward_risk"] - 0.01:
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
        key = "option_entries_today" if parse_option(a.symbol) else "entries_today"
        state[key] = state.get(key, 0) + 1
    else:
        if a.event == "stopout":
            state["stopouts_today"] += 1
        state["closed_trades"] = state.get("closed_trades", 0) + 1
        state["sum_r"] = round(state.get("sum_r", 0.0) + (a.r or 0.0), 4)
    save_state(state)
    print(json.dumps({"ok": True, "event": a.event, "symbol": a.symbol,
                      "stopouts_today": state["stopouts_today"],
                      "entries_today": state["entries_today"],
                      "option_entries_today": state.get("option_entries_today", 0),
                      "closed_trades": state["closed_trades"], "sum_r": state["sum_r"]}))


def cmd_audit(a, limits):
    approved = load_json(a.approved).get("approved", [])
    fills = load_json(a.fills)
    allowed = {}
    for o in approved:
        if o["side"] == "buy":
            allowed[o["symbol"]] = allowed.get(o["symbol"], 0) + o.get("shares", o.get("contracts", 0))
    bought, breaches = {}, []
    for f in fills:
        if str(f.get("side", "")).lower() == "buy":
            s = norm(f["symbol"])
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
