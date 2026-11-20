#!/usr/bin/env python3
"""Build data/dashboard.html and data/digest.md from the local mirror in data/.

  python3 tools/desk_report.py --sync --open     refresh the mirror, rebuild, open in a browser
  python3 tools/desk_report.py                   rebuild from what is already mirrored

Prices are the broker's values as of the desk's most recent cloud run, not live quotes.
For a live page use tools/desk_serve.py.
"""
import csv
import glob
import html
import json
import os
import re
import sys
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DESK = os.path.join(DATA, "desk")
TRAIL = os.path.join(DATA, "live_equity.csv")
NY = ZoneInfo("America/New_York")
ACCOUNT = "5829751"
SESSIONS = ["2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24",
            "2026-11-25", "2026-11-27"]
CREDIT_BUDGET = 1500
REJECT_TAGS = [
    ("entry not triggered", r"below (the )?(orh|opening)|never triggered|failed to exceed|below ?orh"),
    ("no 20-day high", r"prior ?-?20|20-?d(ay)? high|20d high"),
    ("volume too low", r"rvol ?(insufficient|0\.\d)|estimatedrvol ?0\.\d|volume gates"),
    ("reward:risk", r"\b2r\b|reward|resistance"),
    ("stop distance", r"stop.{0,40}(%|band|minimum|gate)"),
    ("liquidity", r"adv.{0,20}(below|<)|dollar volume"),
    ("down on the day", r"negative[- ]day|red on the day|day -\d"),
    ("catalyst unverified", r"unverified|not independently|no verified catalyst"),
    ("conviction below minimum", r"minimum ?8|conviction (not|misses)|none scores"),
]


def ts(s):
    m = re.match(r"(.*?T\d\d:\d\d:\d\d)(\.\d+)?(Z|[+-]\d\d:?\d\d)?$", s)
    base, frac, zone = m.group(1), (m.group(2) or ".0")[1:7].ljust(6, "0"), m.group(3) or "+00:00"
    zone = "+00:00" if zone == "Z" else zone
    return datetime.fromisoformat(f"{base}.{frac}{zone}")


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def read_jsonl(path):
    out = []
    if os.path.exists(path):
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def read_text(path):
    return open(path).read() if os.path.exists(path) else ""


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def sym(s):
    return (s or "").split(".")[-1].upper()


def text_of(content):
    if isinstance(content, str):
        return content
    return " ".join(c.get("text", "") for c in content or [] if isinstance(c, dict))


def load_runs():
    deps = {d["id"]: d["name"] for d in read_json(os.path.join(DATA, "deployments.json"), [])}
    runs = []
    for path in glob.glob(os.path.join(DATA, "sessions", "*.json")):
        j = read_json(path)
        if not j:
            continue
        s, ev = j["session"], j["events"]
        uses = {e["id"]: e for e in ev if e["type"] in ("agent.tool_use", "agent.mcp_tool_use")}
        main = s["agent"]["name"]
        errors, by_agent, tools = [], Counter(), Counter()
        for e in ev:
            who = e.get("thread_agent") or main
            if e["type"] == "session.error":
                errors.append("session: " + str((e.get("error") or {}).get("message", ""))[:160])
            elif e["type"].endswith("tool_result") and e.get("is_error"):
                u = uses.get(e.get("tool_use_id") or e.get("mcp_tool_use_id"), {})
                errors.append(f"{who} {u.get('name', 'tool')}: {text_of(e.get('content'))[:160]}")
            elif e["type"] == "span.model_request_end":
                by_agent[who] += num((e.get("model_usage") or {}).get("credits"))
            elif e["type"] in ("agent.tool_use", "agent.mcp_tool_use"):
                tools[(who, e.get("name", "?"))] += 1
        messages = [text_of(e["content"]) for e in ev
                    if e["type"] == "agent.message" and (e.get("thread_agent") or main) == main]
        prompts = [text_of(e["content"]) for e in ev if e["type"] == "user.message"]
        usage = s.get("usage") or {}
        runs.append({
            "id": s["id"], "start": ts(s["created_at"]), "agent": s["agent"]["name"],
            "agent_version": s["agent"].get("version"), "status": s["status"],
            "trigger": deps.get(s.get("deployment_id")) or "manual",
            "prompt": prompts[0] if prompts else "", "final": messages[-1] if messages else "",
            "credits": num(usage.get("total_credits")),
            "active_s": num((s.get("stats") or {}).get("active_seconds")),
            "children": sorted({e.get("agent_name") for e in ev
                                if e["type"] == "session.thread_created" and e.get("agent_name")}),
            "tool_calls": len(uses), "errors": errors, "events": ev, "uses": uses,
            "by_agent": by_agent, "tools": tools,
        })
    return sorted(runs, key=lambda r: r["start"])


OPTION_RE = re.compile(r"^([A-Z]{1,6})(\d{6})([CP])(\d+)$")


def mult(s):
    """Dollars per unit of quoted price: 100 for an option contract, 1 for a share."""
    return 100 if OPTION_RE.match(sym(s)) else 1


def label(s):
    m = OPTION_RE.match(sym(s))
    if not m:
        return sym(s)
    d = datetime.strptime(m.group(2), "%y%m%d")
    return f"{m.group(1)} {d.day} {d:%b} {int(m.group(4)) / 1000:g} {'call' if m.group(3) == 'C' else 'put'}"


def reprice(p, last):
    units = p["shares"] * mult(p["symbol"])
    p.update(last=last, value=units * last, pnl=(last - p["entry"]) * units,
             pnl_pct=(last / p["entry"] - 1) * 100 if p["entry"] else 0.0,
             r=(last - p["entry"]) / p["risk"] if p["risk"] > 0 else None,
             to_stop_pct=(last - p["stop"]) / last * 100 if p["stop"] and last else None)
    return p


def broker_snapshots(runs):
    """Cash and position readings for the contest account, taken from the runs' own broker calls."""
    cash, pos = [], []
    for r in runs:
        for e in r["events"]:
            if e["type"] != "agent.mcp_tool_result" or e.get("is_error"):
                continue
            u = r["uses"].get(e.get("mcp_tool_use_id"))
            if not u or u["name"] not in ("sim_trade_cash_info", "sim_trade_position_list"):
                continue
            if ACCOUNT not in json.dumps(u.get("input")):
                continue
            try:
                d = json.loads(text_of(e["content"]))["data"]
            except (ValueError, KeyError, TypeError):
                continue
            when = ts(e["processed_at"])
            if u["name"] == "sim_trade_cash_info" and d.get("total_asset") is not None:
                cash.append({"ts": when, "equity": num(d["total_asset"]), "cash": num(d.get("balance")),
                             "mv": num(d.get("long_mv") or d.get("mv"))})
            elif u["name"] == "sim_trade_position_list":
                pos.append({"ts": when, "positions": {
                    sym(p["symbol"]): {"qty": num(p.get("qty")), "last": num(p.get("cur_price")),
                                       "cost": num(p.get("cost_price")), "mv": num(p.get("mv")),
                                       "name": p.get("stock_name") or ""}
                    for p in d.get("positions", []) if num(p.get("qty"))}})
    return sorted(cash, key=lambda c: c["ts"]), sorted(pos, key=lambda p: p["ts"])


def build(quotes=None):
    """quotes: {symbol: {"price", "time", "prev_close"}} from a market data source, or None."""
    limits = read_json(os.path.join(ROOT, "skills/risk-gate/risk_limits.json"), {})
    start_eq = limits.get("starting_equity", 100000)
    now = datetime.now(timezone.utc)
    runs = load_runs()
    cash, pos = broker_snapshots(runs)

    points = {}
    path = os.path.join(DESK, "journal", "equity.csv")
    if os.path.exists(path):
        for row in csv.DictReader(open(path)):
            if not row["phase"].startswith(("probe", "preflight")):
                points[ts(row["ts"]).replace(microsecond=0)] = num(row["equity"])
    for c in cash:
        points[c["ts"].replace(microsecond=0)] = c["equity"]
    series = sorted(points.items())
    equity = series[-1][1] if series else start_eq
    rs = read_json(os.path.join(DESK, "state", "risk_state.json"), {})

    decisions, fills, vetoes = [], [], []
    jdir = os.path.join(DESK, "journal")
    for day in sorted(d for d in (os.listdir(jdir) if os.path.isdir(jdir) else [])
                      if os.path.isdir(os.path.join(jdir, d))):
        for d in read_jsonl(os.path.join(jdir, day, "decisions.jsonl")):
            decisions.append(dict(d, day=day))
        for f in read_jsonl(os.path.join(jdir, day, "fills.jsonl")):
            fills.append(dict(f, day=day))
        for v in (read_json(os.path.join(jdir, day, "approved.json"), {}) or {}).get("vetoed", []):
            vetoes.append(dict(v, day=day))

    regimes = [d for d in decisions if d["type"] == "regime" and (d.get("data") or {}).get("regime")]
    regime = regimes[-1]["data"]["regime"] if regimes else "unknown"
    today = now.astimezone(NY).strftime("%Y-%m-%d")
    overlay = (limits.get("calendar_overlays") or {}).get(today, {})
    gross_cap = (limits.get("gross_exposure_pct") or {}).get(regime, 0) * overlay.get("gross_factor", 1)
    spy = [(d["ts"], num(d["data"].get("spy"))) for d in regimes if d["data"].get("spy")]

    plans = read_json(os.path.join(DESK, "state", "positions.json"), {}) or {}
    held = pos[-1]["positions"] if pos else {}
    positions = []
    for s in sorted(set(plans) | set(held)):
        p, b = plans.get(s, {}), held.get(s, {})
        entry = num(p.get("entry") or b.get("cost"))
        held_days = [d for d in SESSIONS if p.get("entry_date", today) <= d <= today]
        positions.append(reprice({
            "symbol": s, "name": b.get("name", ""),
            "shares": num(b.get("qty") or p.get("shares") or p.get("contracts")),
            "entry": entry, "risk": entry - num(p.get("initial_stop") or p.get("stop")),
            "stop": num(p.get("stop")), "target": num(p.get("target")),
            "setup": p.get("setup", "no plan on file"),
            "sessions": max(0, len(held_days) - 1), "scaled": p.get("scaled", False),
            "invalidation": p.get("invalidation", ""), "has_plan": s in plans, "at_broker": s in held,
        }, num(b.get("last")) or entry))
    cash_now = cash[-1]["cash"] if cash else equity - sum(p["value"] for p in positions)
    priced_at = pos[-1]["ts"] if pos else (series[-1][0] if series else None)
    if cash and pos and pos[-1]["ts"] > cash[-1]["ts"]:
        # The position reading is newer than the cash reading: roll cash forward through later fills.
        for f in fills:
            if ts(f["ts"]) > cash[-1]["ts"]:
                cash_now += num(f["qty"]) * num(f["price"]) * mult(f["symbol"]) * (-1 if f["side"].lower() == "buy" else 1)
        series.append((pos[-1]["ts"].replace(microsecond=0), cash_now + sum(b["mv"] for b in held.values())))
    live_at = None
    if quotes is not None:
        if os.path.exists(TRAIL):
            series += [(ts(r["ts"]), num(r["equity"])) for r in csv.DictReader(open(TRAIL))]
        fresh = {p["symbol"]: quotes[p["symbol"]] for p in positions if p["symbol"] in quotes
                 and (not priced_at or quotes[p["symbol"]]["time"] > priced_at)}
        if fresh:
            for p in positions:
                if p["symbol"] in fresh:
                    reprice(p, fresh[p["symbol"]]["price"])
            live_at = min(q["time"] for q in fresh.values())
            series.append((live_at.replace(microsecond=0), cash_now + sum(p["value"] for p in positions)))
    series = sorted(dict(series).items())
    equity = series[-1][1] if series else equity
    closes = {}
    for t, v in series:
        closes[t.astimezone(NY).strftime("%Y-%m-%d")] = v
    days = sorted(closes)
    prev_close = closes[days[-2]] if len(days) > 1 else start_eq
    peak, max_dd = start_eq, 0.0
    for _, v in series:
        peak = max(peak, v)
        max_dd = max(max_dd, (peak - v) / peak * 100)
    peak = max(peak, num(rs.get("peak_equity")))
    dd = (peak - equity) / peak * 100
    day_loss = max(0.0, (prev_close - equity) / prev_close * 100)
    invested = sum(p["value"] for p in positions)
    for p in positions:
        p["weight"] = p["value"] / equity * 100 if equity else 0.0
    if rs.get("killed") or dd >= limits.get("drawdown_kill_pct", 8):
        mode = "KILLED"
    elif rs.get("paused"):
        mode = "PAUSED"
    elif day_loss >= limits.get("daily_loss_halt_pct", 2.5) or \
            num(rs.get("stopouts_today")) >= limits.get("max_stopouts_per_day", 3):
        mode = "HALT_DAY"
    elif dd >= limits.get("drawdown_reduce_pct", 5):
        mode = "REDUCED"
    else:
        mode = "NORMAL"

    stops = {}
    lots, closed = defaultdict(list), []
    events = sorted([("d", d["ts"], d) for d in decisions] + [("f", f["ts"], f) for f in fills],
                    key=lambda x: ts(x[1]))
    for kind, _, item in events:
        s = sym(item.get("symbol"))
        if kind == "d":
            if s and (item.get("data") or {}).get("stop") and s not in stops:
                stops[s] = {"stop": num(item["data"]["stop"]), "setup": item["data"].get("setup", "")}
            continue
        qty, price = num(item["qty"]), num(item["price"])
        if item["side"].lower() == "buy":
            lots[s].append([qty, price])
            continue
        cost = matched = 0.0
        while qty > 0 and lots[s]:
            take = min(qty, lots[s][0][0])
            cost += take * lots[s][0][1]
            matched += take
            lots[s][0][0] -= take
            qty -= take
            if lots[s][0][0] <= 0:
                lots[s].pop(0)
        if matched:
            avg = cost / matched
            risk = avg - stops.get(s, {}).get("stop", avg)
            closed.append({"day": item["day"], "symbol": s, "qty": matched, "entry": avg, "exit": price,
                           "pnl": (price - avg) * matched * mult(s), "r": (price - avg) / risk if risk > 0 else None,
                           "setup": stops.get(s, {}).get("setup", ""), "note": item.get("note", "")})
            if not lots[s]:
                stops.pop(s, None)

    ideas = {}
    for d in decisions:
        data = d.get("data") or {}
        if d["type"] == "idea" and d["agent"] == "desk-lead" and d.get("symbol") and "conviction" in data:
            tags = [name for name, rx in REJECT_TAGS if re.search(rx, d["text"], re.I)]
            ideas[(d["day"], sym(d["symbol"]))] = {
                "day": d["day"], "symbol": sym(d["symbol"]), "conviction": data.get("conviction"),
                "accepted": bool(data.get("accepted")), "components": data.get("score_components") or {},
                "text": d["text"], "tags": tags}
    ideas = sorted(ideas.values(), key=lambda i: (i["day"], -(i["conviction"] or 0)), reverse=False)

    credits_day, credits_agent = Counter(), Counter()
    for r in runs:
        credits_day[r["start"].astimezone(NY).strftime("%Y-%m-%d")] += r["credits"]
        credits_agent[r["agent"]] += r["credits"]
    used = sum(credits_day.values())
    left_sessions = [d for d in SESSIONS if d >= today]
    upcoming = sorted((ts(t), d["name"], d["agent"]) for d in read_json(os.path.join(DATA, "deployments.json"), [])
                      if d["status"] == "active" for t in d.get("upcoming", []) if ts(t) > now)
    reviews = sorted(glob.glob(os.path.join(jdir, "*", "review.md")))
    return {
        "now": now, "start_eq": start_eq, "equity": equity, "series": series, "days": days, "closes": closes,
        "total_pct": (equity / start_eq - 1) * 100, "day_pct": (equity / prev_close - 1) * 100,
        "day_label": days[-1] if days else today, "peak": peak, "dd": dd, "max_dd": max(max_dd, dd),
        "day_loss": day_loss, "mode": mode, "regime": regime, "gross_cap": gross_cap, "limits": limits,
        "risk_state": rs, "cash": cash_now, "invested": invested,
        "gross": invested / equity * 100 if equity else 0.0, "positions": positions,
        "priced_at": priced_at, "live_at": live_at, "quotes": quotes,
        "fills": fills, "closed": closed, "decisions": decisions, "ideas": ideas, "vetoes": vetoes,
        "runs": runs, "credits_day": credits_day, "credits_agent": credits_agent, "credits_used": used,
        "left_sessions": left_sessions, "upcoming": upcoming[:8], "spy": spy, "today": today,
        "session_no": len([d for d in SESSIONS if d <= today]),
        "lessons": read_text(os.path.join(DESK, "lessons.md")),
        "review": read_text(reviews[-1]) if reviews else "",
        "review_day": os.path.basename(os.path.dirname(reviews[-1])) if reviews else "",
        "strategy_flag": read_json(os.path.join(DESK, "state", "strategy_flag.json")),
        "improvements": read_text(os.path.join(ROOT, "improvements", "log.md")),
    }


# ---------- rendering ----------

e = html.escape


def money(v, cents=False):
    return f"${v:,.2f}" if cents else f"${v:,.0f}"


def signed(v, suffix="%", digits=2):
    cls = "pos" if v > 0 else "neg" if v < 0 else "flat"
    return f'<span class="{cls}">{v:+.{digits}f}{suffix}</span>'


def et(t, fmt="%a %d %b %H:%M"):
    return t.astimezone(NY).strftime(fmt)


def ago(t, now):
    m = int((now - t).total_seconds() // 60)
    return f"{m} min ago" if m < 90 else f"{m // 60} h ago" if m < 2880 else f"{m // 1440} days ago"


def short(text, n=160):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 1] + "…"


def rail(label, value, limit, caption, warn=0.6):
    frac = min(1.0, value / limit) if limit else 0.0
    cls = "bad" if frac >= 1 else "warn" if frac >= warn else "ok"
    return (f'<div class="rail"><div class="rail-top"><span>{e(label)}</span><span>{caption}</span></div>'
            f'<div class="track"><div class="fill {cls}" style="width:{frac * 100:.1f}%"></div></div></div>')


def chart(m, w=900, h=260, left=64, right=16, top=16, bottom=28):
    series = m["series"]
    if len(series) < 2:
        return '<p class="muted">The chart appears once the desk has recorded two equity readings.</p>'
    t0, t1 = series[0][0].timestamp(), series[-1][0].timestamp()
    vals = [v for _, v in series] + [m["start_eq"]]
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.15, m["start_eq"] * 0.002)
    lo, hi = lo - pad, hi + pad
    x = lambda t: left + (t.timestamp() - t0) / ((t1 - t0) or 1) * (w - left - right)
    y = lambda v: top + (hi - v) / (hi - lo) * (h - top - bottom)
    pts = [(x(t), y(v)) for t, v in series]
    line = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    area = f"{pts[0][0]:.1f},{h - bottom} {line} {pts[-1][0]:.1f},{h - bottom}"
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Account equity over time">']
    for v in (lo + (hi - lo) * k / 4 for k in range(5)):
        out.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text class="axis" x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v:,.0f}</text>')
    out.append(f'<line class="base" x1="{left}" x2="{w - right}" y1="{y(m["start_eq"]):.1f}" '
               f'y2="{y(m["start_eq"]):.1f}"/><text class="axis" x="{w - right}" '
               f'y="{y(m["start_eq"]) - 6:.1f}" text-anchor="end">start {m["start_eq"]:,.0f}</text>')
    seen = set()
    for t, _ in series:
        d = t.astimezone(NY).strftime("%d %b")
        if d not in seen:
            seen.add(d)
            out.append(f'<text class="axis" x="{x(t):.1f}" y="{h - 8}">{d}</text>')
    out.append(f'<polygon class="area" points="{area}"/><polyline class="line" points="{line}"/>')
    for (a, b), (t, v) in zip(pts, series) if len(series) <= 150 else []:
        out.append(f'<circle class="dot" cx="{a:.1f}" cy="{b:.1f}" r="2.5"><title>{et(t)} ET: {v:,.2f}</title></circle>')
    out.append(f'<circle class="last" cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4.5"/></svg>')
    return "".join(out)


def position_card(p):
    bar = ""
    if p["stop"] and p["target"] > p["stop"]:
        at = lambda v: max(0.0, min(100.0, (v - p["stop"]) / (p["target"] - p["stop"]) * 100))
        cls = "pos" if p["last"] >= p["entry"] else "neg"
        a, b = sorted((at(p["entry"]), at(p["last"])))
        bar = (f'<div class="range"><div class="span {cls}" style="left:{a:.1f}%;width:{b - a:.1f}%"></div>'
               f'<div class="tick" style="left:{at(p["entry"]):.1f}%"></div>'
               f'<div class="mark {cls}" style="left:{at(p["last"]):.1f}%"></div></div>'
               f'<div class="range-labels"><span>Stop {p["stop"]:,.2f}</span><span>Entry {p["entry"]:,.2f}'
               f'</span><span>Target {p["target"]:,.2f}</span></div>')
    r = f' · {signed(p["r"], "R")}' if p["r"] is not None else ""
    to_stop = f'{p["to_stop_pct"]:.1f}% above stop' if p["to_stop_pct"] is not None else "no stop on file"
    flags = ""
    if p["to_stop_pct"] is not None and p["to_stop_pct"] <= 0:
        flags += '<p class="alert">Price is at or below the stop and the position is still held.</p>'
    if not p["has_plan"]:
        flags += '<p class="alert">Held at the broker with no plan in positions.json.</p>'
    if not p["at_broker"]:
        flags += '<p class="muted">Not in the latest broker position reading; values use the plan.</p>'
    unit = "contract" + "s" * (p["shares"] != 1) if mult(p["symbol"]) > 1 else "sh"
    return (f'<div class="card pos-card"><div class="pos-head"><div><b>{e(label(p["symbol"]))}</b> '
            f'<span class="muted">{e(p["name"])}</span></div><div class="big">{signed(p["pnl"], "", 0).replace(">+", ">+$").replace(">-", ">-$")}'
            f' <span class="small">{signed(p["pnl_pct"])}{r}</span></div></div>'
            f'<div class="muted">{p["shares"]:,.0f} {unit} @ {p["entry"]:,.2f} · last {p["last"]:,.2f} · '
            f'{money(p["value"])} ({p["weight"]:.1f}% of equity) · {e(p["setup"])} · '
            f'{p["sessions"]} session{"s" * (p["sessions"] != 1)} held · {to_stop}</div>{bar}{flags}'
            + (f'<div class="small muted">Invalidation: {e(short(p["invalidation"], 220))}</div>'
               if p["invalidation"] else "") + "</div>")


def table(headers, rows, empty):
    if not rows:
        return f'<p class="muted">{e(empty)}</p>'
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    return f'<div class="scroll"><table><tr>{head}</tr>' + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows) + "</table></div>"


def render(m):
    lim, now = m["limits"], m["now"]
    alerts = []
    if m["mode"] != "NORMAL":
        alerts.append(f'Desk mode is {m["mode"]}.')
    if m["strategy_flag"]:
        alerts.append("The reviewer has flagged the strategy: " + short(json.dumps(m["strategy_flag"]), 200))
    if m["priced_at"] and (now - m["priced_at"]).total_seconds() > 26 * 3600:
        alerts.append(f'The last broker reading is {ago(m["priced_at"], now)}. Run with --sync to refresh.')
    failed = [r for r in m["runs"] if any(x.startswith("session:") for x in r["errors"])
              and r["trigger"] != "manual"
              and r["start"].astimezone(NY).strftime("%Y-%m-%d") == m["today"]]
    if failed:
        alerts.append(f"{len(failed)} scheduled run(s) today hit a session error. See the run log.")

    spy = ""
    q = (m["quotes"] or {}).get("SPY")
    if q and q["prev_close"]:
        spy = (f'<div class="tile"><div class="label">SPY today</div>'
               f'<div class="value">{signed((q["price"] / q["prev_close"] - 1) * 100)}</div>'
               f'<div class="sub">{q["price"]:,.2f} at {et(q["time"], "%H:%M")} ET</div></div>')
    elif len(m["spy"]) > 1 and m["spy"][0][1]:
        chg = (m["spy"][-1][1] / m["spy"][0][1] - 1) * 100
        spy = (f'<div class="tile"><div class="label">SPY since first desk reading</div>'
               f'<div class="value">{signed(chg)}</div><div class="sub">{m["spy"][0][1]:,.2f} → '
               f'{m["spy"][-1][1]:,.2f}</div></div>')
    per_session = (CREDIT_BUDGET - m["credits_used"]) / max(1, len(m["left_sessions"]))
    tiles = f"""
    <div class="tile hero"><div class="label">Account equity</div><div class="value">{money(m["equity"], True)}</div>
      <div class="sub">started at {money(m["start_eq"])} · peak {money(m["peak"])}</div></div>
    <div class="tile"><div class="label">Total return</div><div class="value">{signed(m["total_pct"])}</div>
      <div class="sub">{signed(m["equity"] - m["start_eq"], "", 0)} USD</div></div>
    <div class="tile"><div class="label">Day ({e(m["day_label"][5:])})</div><div class="value">{signed(m["day_pct"])}</div>
      <div class="sub">vs previous close</div></div>
    <div class="tile"><div class="label">Max drawdown</div><div class="value">{m["max_dd"]:.2f}%</div>
      <div class="sub">now {m["dd"]:.2f}% below peak</div></div>
    <div class="tile"><div class="label">Invested</div><div class="value">{m["gross"]:.1f}%</div>
      <div class="sub">{money(m["invested"])} in {len(m["positions"])} position{"s" * (len(m["positions"]) != 1)} · cash {money(m["cash"])}</div></div>
    <div class="tile"><div class="label">Desk mode</div><div class="value mode-{m["mode"]}">{m["mode"]}</div>
      <div class="sub">regime {e(m["regime"].replace("_", " "))} · {m["risk_state"].get("closed_trades", 0)} closed trades</div></div>
    {spy}"""
    opt = lim.get("options") or {}
    stocks = [p for p in m["positions"] if mult(p["symbol"]) == 1]
    premium = sum(p["value"] for p in m["positions"] if mult(p["symbol"]) > 1)
    rails = (
        rail("Drawdown from peak", m["dd"], lim.get("drawdown_kill_pct", 8),
             f'{m["dd"]:.2f}% · size halves at {lim.get("drawdown_reduce_pct", 5)}%, kill switch at {lim.get("drawdown_kill_pct", 8)}%')
        + rail("Loss today", m["day_loss"], lim.get("daily_loss_halt_pct", 2.5),
               f'{m["day_loss"]:.2f}% · new entries stop at {lim.get("daily_loss_halt_pct", 2.5)}%')
        + rail("Gross exposure", m["gross"], m["gross_cap"],
               f'{m["gross"]:.1f}% of a {m["gross_cap"]:.0f}% cap in {e(m["regime"].replace("_", " "))}', warn=0.85)
        + rail("Stock positions", len(stocks), lim.get("max_positions", 6),
               f'{len(stocks)} of {lim.get("max_positions", 6)}', warn=0.85)
        + (rail("Option premium", premium, opt.get("max_total_premium_usd", 3000),
                f'{money(premium)} of {money(opt.get("max_total_premium_usd", 3000))} · {len(m["positions"]) - len(stocks)}'
                f' of {opt.get("max_positions", 3)} positions · all closed by {e(opt.get("exit_by_date", ""))}', warn=0.85)
           if lim.get("allow_options") else "")
        + rail("Cloud credits", m["credits_used"], CREDIT_BUDGET,
               f'{m["credits_used"]:,.0f} of {CREDIT_BUDGET:,} used · {per_session:,.0f} per remaining session', warn=0.8))

    fills = [[e(f["day"][5:]), et(ts(f["ts"]), "%H:%M"), e(f["side"].upper()), e(label(f["symbol"])),
              f'{num(f["qty"]):,.0f}', f'{num(f["price"]):,.3f}', e(short(f.get("note", ""), 90))]
             for f in reversed(m["fills"])]
    closed = [[e(c["day"][5:]), e(c["symbol"]), e(c["setup"]), f'{c["qty"]:,.0f}', f'{c["entry"]:,.2f}',
               f'{c["exit"]:,.2f}', signed(c["pnl"], "", 0), signed(c["r"], "R") if c["r"] is not None else "",
               e(short(c["note"], 70))] for c in reversed(m["closed"])]
    ideas = [[e(i["day"][5:]), f'<b>{e(i["symbol"])}</b>', f'{i["conviction"]}/10',
              "taken" if i["accepted"] else "rejected", e(", ".join(i["tags"]) or "see note"),
              f'<span class="small">{e(short(i["text"], 230))}</span>'] for i in reversed(m["ideas"])]
    vetoes = [[e(v["day"][5:]), e(sym(v.get("symbol"))), e(short(v.get("reason", ""), 200))] for v in reversed(m["vetoes"])]

    by_day = defaultdict(list)
    for r in m["runs"]:
        by_day[r["start"].astimezone(NY).strftime("%Y-%m-%d")].append(r)
    run_html = ""
    for i, day in enumerate(sorted(by_day, reverse=True)):
        rows = [[et(r["start"], "%H:%M"), e(r["agent"]) + (f' <span class="small muted">+ {e(", ".join(r["children"]))}</span>' if r["children"] else ""),
                 e(r["trigger"]), e(short(r["prompt"], 50)), f'{r["credits"]:.1f}',
                 f'<span class="{"neg" if r["errors"] else "muted"}" title="{e(" | ".join(r["errors"][:6]))}">{len(r["errors"])}</span>',
                 f'<span class="small">{e(short(r["final"], 260))}</span>'] for r in reversed(by_day[day])]
        run_html += (f'<details {"open" if i == 0 else ""}><summary>{e(day)} · {len(rows)} runs · '
                     f'{m["credits_day"][day]:.0f} credits</summary>'
                     + table(["ET", "Agent", "Trigger", "Message", "Credits", "Errors", "Outcome"], rows, "") + "</details>")
    key = [d for d in m["decisions"] if d["type"] in ("regime", "order", "exit", "human_intervention", "error", "plan")]
    log = [[e(d["day"][5:]) + " " + et(ts(d["ts"]), "%H:%M"), e(d["agent"]), e(d["type"]), e(sym(d.get("symbol"))),
            f'<span class="small">{e(short(d["text"], 300))}</span>'] for d in reversed(key[-40:])]
    local = datetime.now().astimezone().tzinfo
    upcoming = [[et(t, "%a %d %b %H:%M"), t.astimezone(local).strftime("%a %H:%M"), e(name), e(agent)]
                for t, name, agent in m["upcoming"]]
    timeline, prev = "", m["start_eq"]
    for d in SESSIONS:
        cls = "done" if d < m["today"] else "today" if d == m["today"] else ""
        ret = ""
        if d in m["closes"]:
            ret = "<i>" + signed((m["closes"][d] / prev - 1) * 100) + "</i>"
            prev = m["closes"][d]
        timeline += f'<span class="day {cls}" title="{e(d)}">{d[8:]}{ret}</span>'
    notes = ""
    for title, body in ((f"Reviewer's notes for {m['review_day']}", m["review"]), ("Lessons the desk carries forward", m["lessons"]),
                        ("Improvement log", m["improvements"])):
        if body.strip():
            notes += f'<details><summary>{e(title)}</summary><pre>{e(body.strip())}</pre></details>'
    priced = f'{et(m["priced_at"])} ET ({ago(m["priced_at"], now)})' if m["priced_at"] else "no broker reading yet"
    if m["live_at"]:
        stamp = (f'<b class="pos">● Live</b> · prices as of {et(m["live_at"], "%H:%M:%S")} ET from Yahoo Finance'
                 f'<br>Positions and cash from the desk\'s broker reading, {priced}')
    elif m["quotes"] is not None:
        newest = max((q["time"] for q in m["quotes"].values()), default=None)
        stamp = f'Broker values as of {priced}<br>' + (
            f'Yahoo Finance quotes are older ({et(newest, "%a %H:%M")} ET), so the broker values are shown'
            if newest else "Yahoo Finance quotes are unavailable, so the broker values are shown")
    else:
        stamp = (f'Broker values as of {priced}<br>Built {et(now)} ET · refresh with '
                 f'<code>python3 tools/desk_report.py --sync --open</code>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Trading desk · {money(m["equity"])}</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#16202c;--muted:#66727f;--line:#e3e7ec;--accent:#2f6fde;--pos:#12805c;--neg:#c2362b;--warn:#b7791f}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0f1419;--card:#182029;--ink:#e6ebf0;--muted:#93a0ad;--line:#2a3541;--accent:#6ea3ff;--pos:#3ecf8e;--neg:#ff7a6b;--warn:#e0a84a}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:24px 20px 60px}}h1{{font-size:20px;margin:0}}h2{{font-size:14px;margin:28px 0 10px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}}
.top{{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px}}.muted{{color:var(--muted)}}.small{{font-size:12px}}
.pos{{color:var(--pos)}}.neg{{color:var(--neg)}}.flat{{color:var(--muted)}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:12px;margin-top:16px}}
.tile,.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
.tile .label{{color:var(--muted);font-size:12px}}.tile .value{{font-size:24px;font-weight:650;margin:2px 0;font-variant-numeric:tabular-nums}}.tile .sub{{color:var(--muted);font-size:12px}}
.hero{{grid-column:span 2}}.hero .value{{font-size:32px}}.mode-NORMAL{{color:var(--pos)}}.mode-REDUCED,.mode-HALT_DAY,.mode-PAUSED{{color:var(--warn)}}.mode-KILLED{{color:var(--neg)}}
.alertbox{{background:color-mix(in srgb,var(--neg) 12%,var(--card));border:1px solid var(--neg);border-radius:10px;padding:10px 14px;margin-top:14px}}.alert{{color:var(--neg);margin:6px 0 0}}
.two{{display:grid;grid-template-columns:3fr 2fr;gap:12px}}@media(max-width:860px){{.two{{grid-template-columns:1fr}}.hero{{grid-column:span 1}}}}
svg{{width:100%;height:auto;display:block}}.grid{{stroke:var(--line)}}.base{{stroke:var(--muted);stroke-dasharray:4 4}}.axis{{fill:var(--muted);font-size:11px}}
.line{{fill:none;stroke:var(--accent);stroke-width:2}}.area{{fill:var(--accent);opacity:.1}}.dot{{fill:var(--accent);opacity:.55}}.last{{fill:var(--accent)}}
.rail{{margin:0 0 12px}}.rail-top{{display:flex;justify-content:space-between;gap:10px;font-size:12px}}.rail-top span:last-child{{color:var(--muted);text-align:right}}
.track{{height:8px;background:var(--line);border-radius:4px;margin-top:4px;overflow:hidden}}.fill{{height:100%;border-radius:4px;min-width:2px}}.fill.ok{{background:var(--accent)}}.fill.warn{{background:var(--warn)}}.fill.bad{{background:var(--neg)}}
.pos-card{{margin-bottom:10px}}.pos-head{{display:flex;justify-content:space-between;align-items:baseline;font-size:16px}}.big{{font-weight:650;font-variant-numeric:tabular-nums}}
.range{{position:relative;height:8px;background:var(--line);border-radius:4px;margin:16px 0 4px}}.range .span{{position:absolute;top:0;height:100%;opacity:.45}}.span.pos{{background:var(--pos)}}.span.neg{{background:var(--neg)}}
.tick{{position:absolute;top:-4px;width:2px;height:16px;background:var(--muted)}}.mark{{position:absolute;top:-5px;width:12px;height:18px;margin-left:-6px;border-radius:3px}}.mark.pos{{background:var(--pos)}}.mark.neg{{background:var(--neg)}}
.range-labels{{display:flex;justify-content:space-between;font-size:12px;color:var(--muted);margin-bottom:6px}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}}th{{color:var(--muted);font-weight:500;font-size:12px;white-space:nowrap}}td:first-child{{white-space:nowrap}}
details{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin-bottom:8px}}summary{{cursor:pointer;font-weight:600}}pre{{white-space:pre-wrap;font:12px/1.5 ui-monospace,Menlo,monospace;margin:10px 0 0}}
.days{{display:flex;gap:6px;flex-wrap:wrap}}.day{{border:1px solid var(--line);border-radius:8px;padding:6px 10px;min-width:58px;text-align:center;background:var(--card);color:var(--muted)}}.day i{{display:block;font-style:normal;font-size:11px}}
.day.done{{color:var(--ink)}}.day.today{{border-color:var(--accent);color:var(--ink);font-weight:650}}
</style></head><body><main>
<div class="top"><div><h1>Paper trading desk · account {ACCOUNT}</h1>
<div class="muted">Moomoo x Qoder challenge · session {m["session_no"]} of {len(SESSIONS)} · ends Fri 27 Nov 13:00 New York</div></div>
<div class="muted small">{stamp}</div></div>
{"<div class='alertbox'>" + "<br>".join(e(a) for a in alerts) + "</div>" if alerts else ""}
<div class="tiles">{tiles}</div>
<h2>Equity and risk limits</h2>
<div class="two"><div class="card">{chart(m)}</div><div class="card">{rails}</div></div>
<h2>Contest sessions (November)</h2><div class="days">{timeline}</div>
<p class="muted small">The contest leaderboard is not available through any API the desk can read, so rank is not shown here. Scoring favours risk-adjusted return, which is why drawdown sits next to return above.</p>
<h2>Open positions</h2>{"".join(position_card(p) for p in m["positions"]) or '<p class="muted">The desk is flat.</p>'}
<h2>Closed trades</h2>{table(["Day", "Symbol", "Setup", "Qty", "Entry", "Exit", "P&L $", "Result", "Note"], closed, "No closed trades yet.")}
<h2>Fills</h2>{table(["Day", "ET", "Side", "Symbol", "Qty", "Price", "Note"], fills, "No fills yet.")}
<h2>Ideas the desk scored</h2>{table(["Day", "Symbol", "Conviction", "Verdict", "Why (keyword tags)", "Desk lead's note"], ideas, "No scored ideas yet.")}
{"<h2>Risk gate vetoes</h2>" + table(["Day", "Symbol", "Reason"], vetoes, "") if vetoes else ""}
<h2>Next scheduled runs</h2>{table(["New York", "Your time", "Deployment", "Agent"], upcoming, "No active schedules found.")}
<h2>Cloud runs</h2>{run_html or '<p class="muted">No runs mirrored yet.</p>'}
<h2>Key decisions</h2>{table(["When (ET)", "Agent", "Type", "Symbol", "Text"], log, "No decisions logged yet.")}
{"<h2>Reviews, lessons and improvements</h2>" + notes if notes else ""}
</main></body></html>"""


def digest(m):
    """Facts for the improvement loop. Everything here is computed, nothing is interpreted."""
    out = [f"# Desk digest · built {et(m['now'])} ET", "",
           f"- Equity {m['equity']:,.2f} ({m['total_pct']:+.2f}% total, {m['day_pct']:+.2f}% on {m['day_label']}), "
           f"max drawdown {m['max_dd']:.2f}%, mode {m['mode']}, regime {m['regime']}.",
           f"- Session {m['session_no']} of {len(SESSIONS)}; sessions left including today: {len(m['left_sessions'])}.",
           f"- Invested {m['gross']:.1f}% against a {m['gross_cap']:.0f}% cap; {len(m['positions'])} open, "
           f"{len(m['closed'])} closed, {len(m['fills'])} fills.",
           f"- Credits: {m['credits_used']:.0f} of {CREDIT_BUDGET} used.", "", "## Open positions", ""]
    for p in m["positions"]:
        r = f"{p['r']:+.2f}R" if p["r"] is not None else "R n/a"
        out.append(f"- {p['symbol']} ({p['setup']}): {p['shares']:.0f} sh, entry {p['entry']:.2f}, last {p['last']:.2f}, "
                   f"{r}, stop {p['stop']:.2f}, target {p['target']:.2f}, {p['sessions']} sessions held.")
    out += ["", "## Closed trades by setup", ""]
    by_setup = defaultdict(list)
    for c in m["closed"]:
        by_setup[c["setup"] or "unknown"].append(c)
    for setup, cs in by_setup.items():
        rs = [c["r"] for c in cs if c["r"] is not None]
        avg = f"{sum(rs) / len(rs):+.2f}R average" if rs else "R n/a"
        out.append(f"- {setup}: {len(cs)} trades, {sum(1 for c in cs if c['pnl'] > 0)} winners, {avg}, "
                   f"P&L {sum(c['pnl'] for c in cs):+,.0f}.")
        out += [f"  - {c['day']} {c['symbol']} {c['entry']:.2f} -> {c['exit']:.2f}"
                + (f" ({c['r']:+.2f}R)" if c["r"] is not None else "") + f" · {short(c['note'], 80)}" for c in cs]
    if not m["closed"]:
        out.append("- None yet.")
    out += ["", "## Idea funnel", ""]
    for day in sorted({i["day"] for i in m["ideas"]}):
        day_ideas = [i for i in m["ideas"] if i["day"] == day]
        tags = Counter(t for i in day_ideas if not i["accepted"] for t in i["tags"])
        out.append(f"### {day}: {len(day_ideas)} scored, {sum(i['accepted'] for i in day_ideas)} accepted, "
                   f"{len([f for f in m['fills'] if f['day'] == day and f['side'].lower() == 'buy'])} buys filled")
        out.append("Rejection keyword tags (heuristic): " + (", ".join(f"{t} x{n}" for t, n in tags.most_common()) or "none"))
        out += [f"- {i['symbol']} conviction {i['conviction']} {'ACCEPTED' if i['accepted'] else 'rejected'} "
                f"{json.dumps(i['components'])}: {short(i['text'], 320)}" for i in day_ideas] + [""]
    if m["vetoes"]:
        out += ["## Risk gate vetoes", ""] + [f"- {v['day']} {sym(v.get('symbol'))}: {v.get('reason', '')}" for v in m["vetoes"]] + [""]
    out += ["## Runs and credits", "", "| Day | Runs | Credits |", "|---|---|---|"]
    days = Counter(r["start"].astimezone(NY).strftime("%Y-%m-%d") for r in m["runs"])
    out += [f"| {d} | {days[d]} | {m['credits_day'][d]:.1f} |" for d in sorted(days)]
    kinds = defaultdict(list)
    for r in m["runs"]:
        kinds[(r["agent"], r["trigger"])].append(r["credits"])
    out += ["", "| Agent | Trigger | Runs | Average credits | Total |", "|---|---|---|---|---|"]
    out += [f"| {a} | {t} | {len(c)} | {sum(c) / len(c):.1f} | {sum(c):.1f} |" for (a, t), c in sorted(kinds.items())]
    errors = Counter()
    for r in m["runs"]:
        for x in r["errors"]:
            errors[short(re.sub(r"\d{4}-\d\d-\d\d", "<date>", x), 170)] += 1
    out += ["", "## Tool and session errors (all mirrored runs)", ""]
    out += [f"- x{n} {x}" for x, n in errors.most_common(25)] or ["- None."]
    full = [r for r in m["runs"] if len(r["by_agent"]) > 1][-6:]
    out += ["", "## Where the credits go inside the last full desk runs (model credits per agent)", ""]
    out += [f"- {et(r['start'])} ({r['trigger']}, {r['credits']:.1f} total): "
            + ", ".join(f"{a} {c:.1f}" for a, c in r["by_agent"].most_common()) for r in full] or ["- No multi-agent runs yet."]
    out += ["", "## Broker and data tools each agent called in those runs", ""]
    for r in full:
        per = defaultdict(list)
        for (a, name), n in sorted(r["tools"].items()):
            if name.startswith(("quote_", "sim_trade_", "news_")) or name in ("WebSearch", "WebFetch"):
                per[a].append(f"{name} x{n}")
        out.append(f"- {et(r['start'])}: " + "; ".join(f"**{a}**: {', '.join(v)}" for a, v in per.items()))
    recent = m["runs"][-12:]
    out += ["", "## Last 12 runs", ""]
    out += [f"- {et(r['start'])} {r['agent']} v{r['agent_version']} ({r['trigger']}, {r['credits']:.1f} cr, "
            f"{len(r['errors'])} errors, id {r['id']}): {short(r['final'], 260)}" for r in recent]
    out += ["", "## Lessons file", "", m["lessons"].strip() or "Not written yet.", ""]
    return "\n".join(out)


def main():
    if "--sync" in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import desk_sync
        desk_sync.main()
    m = build()
    os.makedirs(DATA, exist_ok=True)
    page = os.path.join(DATA, "dashboard.html")
    with open(page, "w") as f:
        f.write(render(m))
    with open(os.path.join(DATA, "digest.md"), "w") as f:
        f.write(digest(m))
    print(f"equity {m['equity']:,.2f} ({m['total_pct']:+.2f}%), {len(m['positions'])} open, "
          f"{len(m['runs'])} runs, {m['credits_used']:.0f} credits\n{page}")
    if "--open" in sys.argv:
        webbrowser.open("file://" + page)


if __name__ == "__main__":
    main()
