#!/usr/bin/env python3
"""Append-only trade journal, metrics and dashboard for the trading desk.

Everything is written under $DESK_HOME/journal so it survives across sessions.

Commands:
  decision --agent A --type T [--symbol S] --text "..." [--data '{"k":1}']
  fill     --symbol S --side buy|sell --qty N --price P [--order-id X] [--note "..."]
  equity   --value E [--phase open|midday|preclose|close]
  metrics                         print performance metrics as JSON
  day      [--date YYYY-MM-DD]    print that day's decisions and fills
  dashboard --out FILE.html       write a self-contained HTML dashboard
"""
import argparse
import csv
import datetime as dt
import html
import json
import math
import os
from zoneinfo import ZoneInfo

DESK_HOME = os.environ.get("DESK_HOME", "/mnt/memory/trading-desk-state/desk")
JOURNAL = os.path.join(DESK_HOME, "journal")
EQUITY_CSV = os.path.join(JOURNAL, "equity.csv")
START_EQUITY = float(os.environ.get("START_EQUITY", "100000"))
ET = ZoneInfo("America/New_York")


def now():
    return dt.datetime.now(ET)


def day_dir(date=None):
    d = os.path.join(JOURNAL, date or now().date().isoformat())
    os.makedirs(d, exist_ok=True)
    return d


def append_jsonl(path, obj):
    with open(path, "a") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def read_equity():
    if not os.path.exists(EQUITY_CSV):
        return []
    with open(EQUITY_CSV) as f:
        return [{"ts": r["ts"], "date": r["date"], "phase": r["phase"], "equity": float(r["equity"])}
                for r in csv.DictReader(f)]


def all_days():
    if not os.path.isdir(JOURNAL):
        return []
    return sorted(d for d in os.listdir(JOURNAL) if os.path.isdir(os.path.join(JOURNAL, d)))


def compute_metrics():
    pts = read_equity()
    fills = [f for d in all_days() for f in read_jsonl(os.path.join(JOURNAL, d, "fills.jsonl"))]
    if not pts:
        return {"points": 0, "fills": len(fills), "note": "no equity snapshots yet"}
    series = [START_EQUITY] + [p["equity"] for p in pts]
    peak, max_dd = series[0], 0.0
    for v in series:
        peak = max(peak, v)
        max_dd = max(max_dd, (peak - v) / peak)
    closes = {}
    for p in pts:  # last snapshot of each day is that day's close
        closes[p["date"]] = p["equity"]
    days = sorted(closes)
    prev, rets = START_EQUITY, []
    for d in days:
        rets.append(closes[d] / prev - 1)
        prev = closes[d]
    mean = sum(rets) / len(rets)
    sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)) if len(rets) > 1 else 0.0
    total = series[-1] / START_EQUITY - 1
    return {
        "equity": round(series[-1], 2),
        "total_return_pct": round(100 * total, 3),
        "max_drawdown_pct": round(100 * max_dd, 3),
        "return_over_max_drawdown": round(total / max_dd, 2) if max_dd > 0 else None,
        "trading_days": len(days),
        "daily_returns_pct": {d: round(100 * r, 3) for d, r in zip(days, rets)},
        "daily_vol_pct": round(100 * sd, 3),
        "sharpe_annualised": round(mean / sd * math.sqrt(252), 2) if sd > 0 else None,
        "best_day_pct": round(100 * max(rets), 3),
        "worst_day_pct": round(100 * min(rets), 3),
        "fills": len(fills),
        "points": len(pts),
    }


def svg_line(values, w=860, h=240, pad=36):
    if len(values) < 2:
        return "<p>Not enough equity snapshots for a chart yet.</p>"
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    xs = [pad + i * (w - 2 * pad) / (len(values) - 1) for i in range(len(values))]
    ys = [h - pad - (v - lo) * (h - 2 * pad) / span for v in values]
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    base = h - pad - (START_EQUITY - lo) * (h - 2 * pad) / span
    base_line = (f'<line x1="{pad}" x2="{w - pad}" y1="{base:.1f}" y2="{base:.1f}" class="base"/>'
                 if lo <= START_EQUITY <= hi else "")
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Equity curve">{base_line}'
            f'<polyline points="{pts}" class="line"/>'
            f'<text x="{pad}" y="{pad - 12}">High {hi:,.0f}</text>'
            f'<text x="{pad}" y="{h - 8}">Low {lo:,.0f}</text></svg>')


def cmd_dashboard(a):
    m = compute_metrics()
    pts = read_equity()
    e = html.escape
    rows_f, rows_d = [], []
    for d in reversed(all_days()):
        for f in reversed(read_jsonl(os.path.join(JOURNAL, d, "fills.jsonl"))):
            rows_f.append(f"<tr><td>{e(f['ts'][:16])}</td><td>{e(f['symbol'])}</td><td>{e(f['side'])}</td>"
                          f"<td>{f['qty']:g}</td><td>{f['price']:.2f}</td><td>{e(f.get('note', ''))}</td></tr>")
        for x in reversed(read_jsonl(os.path.join(JOURNAL, d, "decisions.jsonl"))):
            rows_d.append(f"<tr><td>{e(x['ts'][:16])}</td><td>{e(x['agent'])}</td><td>{e(x['type'])}</td>"
                          f"<td>{e(x.get('symbol') or '')}</td><td>{e(x['text'])}</td></tr>")

    def tile(label, key, suffix=""):
        v = m.get(key)
        return f'<div class="tile"><span>{label}</span><b>{"n/a" if v is None else f"{v:,}{suffix}"}</b></div>'

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Trading desk dashboard</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;margin:24px auto;max-width:920px;padding:0 16px;color:#1c1c1a;background:#fafaf7}}
h1{{font-size:22px}} h2{{font-size:17px;margin-top:28px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.tile{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px}}
.tile span{{display:block;color:#666;font-size:13px}} .tile b{{font-size:20px;font-weight:600}}
svg{{width:100%;background:#fff;border:1px solid #ddd;border-radius:8px}}
.line{{fill:none;stroke:#0f6e56;stroke-width:2}} .base{{stroke:#999;stroke-dasharray:4 4}}
svg text{{font-size:12px;fill:#666}}
table{{border-collapse:collapse;width:100%;background:#fff}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #eee;font-size:13px;vertical-align:top}}
.wrap{{overflow-x:auto}}
</style></head><body>
<h1>Trading desk dashboard</h1>
<p>Generated {e(now().isoformat(timespec="minutes"))} ET. Paper account, starting equity {START_EQUITY:,.0f} USD.</p>
<div class="tiles">{tile("Equity (USD)", "equity")}{tile("Total return", "total_return_pct", "%")}
{tile("Max drawdown", "max_drawdown_pct", "%")}{tile("Return / max drawdown", "return_over_max_drawdown")}
{tile("Daily volatility", "daily_vol_pct", "%")}{tile("Sharpe (annualised)", "sharpe_annualised")}
{tile("Trading days", "trading_days")}{tile("Fills", "fills")}</div>
<h2>Equity curve</h2>{svg_line([START_EQUITY] + [p["equity"] for p in pts])}
<h2>Fills</h2><div class="wrap"><table><tr><th>Time (ET)</th><th>Symbol</th><th>Side</th><th>Qty</th><th>Price</th><th>Note</th></tr>
{"".join(rows_f) or '<tr><td colspan="6">No fills yet.</td></tr>'}</table></div>
<h2>Decision log</h2><div class="wrap"><table><tr><th>Time (ET)</th><th>Agent</th><th>Type</th><th>Symbol</th><th>Decision</th></tr>
{"".join(rows_d) or '<tr><td colspan="5">No decisions yet.</td></tr>'}</table></div>
</body></html>"""
    with open(a.out, "w") as f:
        f.write(doc)
    print(f"wrote {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decision")
    d.add_argument("--agent", required=True); d.add_argument("--type", required=True)
    d.add_argument("--symbol"); d.add_argument("--text", required=True); d.add_argument("--data")
    f = sub.add_parser("fill")
    f.add_argument("--symbol", required=True); f.add_argument("--side", choices=["buy", "sell"], required=True)
    f.add_argument("--qty", type=float, required=True); f.add_argument("--price", type=float, required=True)
    f.add_argument("--order-id"); f.add_argument("--note", default="")
    q = sub.add_parser("equity")
    q.add_argument("--value", type=float, required=True); q.add_argument("--phase", default="snapshot")
    sub.add_parser("metrics")
    dd = sub.add_parser("day"); dd.add_argument("--date")
    db = sub.add_parser("dashboard"); db.add_argument("--out", required=True)
    a = p.parse_args()
    ts = now().isoformat(timespec="seconds")

    if a.cmd == "decision":
        rec = {"ts": ts, "agent": a.agent, "type": a.type, "symbol": (a.symbol or "").upper() or None,
               "text": a.text}
        if a.data:
            rec["data"] = json.loads(a.data)
        append_jsonl(os.path.join(day_dir(), "decisions.jsonl"), rec)
        print("logged decision")
    elif a.cmd == "fill":
        append_jsonl(os.path.join(day_dir(), "fills.jsonl"),
                     {"ts": ts, "symbol": a.symbol.upper(), "side": a.side, "qty": a.qty,
                      "price": a.price, "order_id": a.order_id, "note": a.note})
        print("logged fill")
    elif a.cmd == "equity":
        os.makedirs(JOURNAL, exist_ok=True)
        new = not os.path.exists(EQUITY_CSV)
        with open(EQUITY_CSV, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["ts", "date", "phase", "equity"])
            w.writerow([ts, now().date().isoformat(), a.phase, a.value])
        print("logged equity")
    elif a.cmd == "metrics":
        print(json.dumps(compute_metrics(), indent=2))
    elif a.cmd == "day":
        date = a.date or now().date().isoformat()
        base = os.path.join(JOURNAL, date)
        print(json.dumps({"date": date,
                          "decisions": read_jsonl(os.path.join(base, "decisions.jsonl")),
                          "fills": read_jsonl(os.path.join(base, "fills.jsonl"))}, indent=2))
    elif a.cmd == "dashboard":
        cmd_dashboard(a)


if __name__ == "__main__":
    main()
