#!/usr/bin/env python3
"""Read-only challenge dashboard. Stop with Ctrl-C.

  python3 tools/desk_serve.py [--open] [--port 8765]

The default launches the shared local/Sites dashboard with QCA status, decisions and logs,
and timestamped Moomoo paper-account responses from those logs. No trades or agent runs.
Use --legacy to run the previous Yahoo-marked report server instead.
"""
import csv
import os
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desk_report
import desk_sync

QUOTE_S, SYNC_S, IDLE_QUOTE_S, IDLE_SYNC_S, TRAIL_S = 30, 180, 300, 900, 120
CLIENT = """<style>body.lost::before{content:"Lost the local server. These are the last values it sent.";
display:block;background:var(--neg);color:#fff;padding:8px 20px}</style><script>
setInterval(async () => {
  try {
    const r = await fetch("/", {cache: "no-store"});
    const d = new DOMParser().parseFromString(await r.text(), "text/html");
    const open = [...document.querySelectorAll("details")].map(x => x.open);
    document.querySelector("main").innerHTML = d.querySelector("main").innerHTML;
    document.title = d.title;
    document.querySelectorAll("details").forEach((x, i) => { if (i < open.length) x.open = open[i]; });
    document.body.classList.remove("lost");
  } catch (err) { document.body.classList.add("lost"); }
}, 10000);
</script></body>"""
page = b'<meta http-equiv="refresh" content="3"><p>Starting. This page fills in after the first sync.</p>'


def log(msg):
    print(f"{datetime.now().strftime('%H:%M:%S')} {msg}", flush=True)


def market_open():
    t = datetime.now(desk_report.NY)
    return t.weekday() < 5 and (9, 25) <= (t.hour, t.minute) <= (16, 20)


def yahoo_symbol(s):
    m = desk_report.OPTION_RE.match(s)  # Yahoo pads the strike to eight digits
    return f"{m.group(1)}{m.group(2)}{m.group(3)}{int(m.group(4)):08d}" if m else s.replace(".", "-")


def fetch_quotes(symbols):
    out = {}
    for s in symbols:
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol(s)}",
                             params={"interval": "1m", "range": "1d"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            res = r.json()["chart"]["result"][0]
            meta = res["meta"]
            when, price = meta["regularMarketTime"], meta["regularMarketPrice"]
            closes = res["indicators"]["quote"][0].get("close") or []
            bars = [(t, c) for t, c in zip(res.get("timestamp") or [], closes) if c is not None]
            if bars and bars[-1][0] > when:
                when, price = bars[-1]
            out[s] = {"price": float(price), "time": datetime.fromtimestamp(when, timezone.utc),
                      "prev_close": float(meta.get("chartPreviousClose") or 0)}
        except Exception as ex:
            log(f"quote {s} failed: {type(ex).__name__}")
    return out


def record(m):
    last = None
    if os.path.exists(desk_report.TRAIL):
        rows = list(csv.DictReader(open(desk_report.TRAIL)))
        last = desk_report.ts(rows[-1]["ts"]) if rows else None
    if last and (m["live_at"] - last).total_seconds() < TRAIL_S:
        return
    with open(desk_report.TRAIL, "a") as f:
        if last is None:
            f.write("ts,equity\n")
        f.write(f"{m['live_at'].replace(microsecond=0).isoformat()},{m['equity']:.2f}\n")


def loop():
    global page
    quotes, symbols, last_sync, last_quote = {}, [], 0.0, 0.0
    while True:
        try:
            busy, synced = market_open(), False
            if time.time() - last_sync >= (SYNC_S if busy else IDLE_SYNC_S):
                last_sync = time.time()
                try:
                    desk_sync.main()
                    synced = True
                except (Exception, SystemExit) as ex:
                    log(f"sync failed, showing the last mirror: {desk_sync.redact(str(ex))[:200]}")
            if time.time() - last_quote >= (QUOTE_S if busy else IDLE_QUOTE_S):
                last_quote = time.time()
                quotes.update(fetch_quotes(symbols + ["SPY"]))
            m = desk_report.build(quotes)
            symbols = [p["symbol"] for p in m["positions"]]
            if not set(symbols) <= set(quotes):
                quotes.update(fetch_quotes(symbols))
                m = desk_report.build(quotes)
            if m["live_at"]:
                record(m)
            page = desk_report.render(m).replace("</body>", CLIENT).encode()
            if synced:
                with open(os.path.join(desk_report.DATA, "digest.md"), "w") as f:
                    f.write(desk_report.digest(m))
        except Exception:
            log("rebuild failed:\n" + desk_sync.redact(traceback.format_exc()))
        time.sleep(10)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    if "--legacy" not in sys.argv:
        import shutil
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        node = shutil.which("node") or os.path.join(root, "tools", ".runtime", "node-v22.16.0-darwin-arm64", "bin", "node")
        if not os.path.isfile(node):
            sys.exit("Node.js 22+ is needed for the dashboard. Install Node, or use --legacy for the old report.")
        args = [node, os.path.join(root, "tools", "dashboard.mjs"), "--port", str(port)]
        if "--open" in sys.argv:
            args.append("--open")
        os.execv(node, args)
    desk_sync.load_env()
    threading.Thread(target=loop, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    log(f"live dashboard on http://127.0.0.1:{port} (Ctrl-C to stop)")
    if "--open" in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
