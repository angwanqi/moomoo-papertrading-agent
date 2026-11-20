# Trading desk for the Moomoo x Qoder AI Trading Agent Challenge

A multi-agent paper-trading desk for Qoder Cloud Agents: five agents plus an Advisor, three
reusable skills, six scheduled deployments, and a deterministic risk gate.

Status: deployed to Qoder Cloud Agents on 18 Nov 2026 with `setup.py`. The preflight and one
morning run passed against Moomoo paper account 5829751; that run was risk-off, so the scouts and
the Advisor have not yet run live. The Python scripts are tested offline
(`python3 tests/test_scripts.py`).

## What is in the package

| Path | What it is |
|---|---|
| `STRATEGY.md` | Thesis, setups, exits, invalidation conditions and every risk limit |
| `prompts/` | System prompt per agent, plus `_shared.md` appended to all of them |
| `skills/risk-gate` | Sizing, limits, daily-loss halt, drawdown response, kill switch, fill audit |
| `skills/trade-journal` | Decision log, fill log, equity snapshots, metrics, HTML dashboard |
| `skills/market-calendar` | Session clock: holiday, half day, pre-holiday, minutes to close, last session |
| `skills/telegram-notify` | Plain-text Telegram messages to the desk owner |
| `config/risk_limits.json` | The limits (a copy ships inside the risk-gate skill) |
| `setup.py` | Creates environment, memory store, skills, agents and deployments |
| `tests/test_scripts.py` | Offline tests for the scripts |
| `docs/architecture/` | Agent flow diagram (`.dot` source and a self-contained `.html`) |

## Agents

| Agent | Runs | Broker access | Job |
|---|---|---|---|
| `desk-lead` | Morning deployment (coordinator) | Read | Regime, delegates to scouts, Advisor challenge, picks up to 3 orders |
| `catalyst-scout` | Child of desk-lead | Read | Gap-and-hold ideas on fresh catalysts |
| `momentum-scout` | Child of desk-lead | Read | Trend breakouts and pullback reclaims in liquid technology names |
| `options-scout` | Child of desk-lead | Read | Bought call and put ideas on liquid technology names |
| Advisor | Consulted by desk-lead | None | Bear case on the shortlist (Qoder's built-in advisor pattern) |
| `trader` | Child of desk-lead, plus midday and pre-close deployments | Trade | Runs the risk gate, places approved orders, manages stops and exits |
| `reviewer` | After-close deployment | Read | Reconciles fills, metrics, review, lessons, dashboard |

Notifications are one-way, by Telegram: the trader reports every run in which something happened
(orders, fills, exits, stop moves, vetoes, a halt or an error), the desk lead sends the morning
summary and the reviewer sends the end-of-day summary. Without `TELEGRAM_BOT_TOKEN` and
`TELEGRAM_CHAT_ID` nothing is sent and the runs are unaffected. You cannot reply to the bot:
pause, resume and kill are manual `risk_gate.py` commands run from a Qoder session.

## Schedule

Cron expressions use New York time, so they stay correct whatever your clock does.

| Deployment | New York | Singapore | Agent |
|---|---|---|---|
| `desk-morning` | 09:50 | 22:50 | desk-lead (with scouts, Advisor, trader) |
| `desk-midday` | 13:00 | 02:00 | trader |
| `desk-preclose` | 15:40 | 04:40 | trader |
| `desk-review` | 16:10 | 05:10 | reviewer |
| `desk-watch` | :15 and :45, 10:15 to 14:45 | 23:15 to 03:45 | trader |
| `desk-watch-late` | 15:15 | 04:15 | trader |
| `desk-scan` | 11:30, 13:30 and 14:30 | 00:30, 02:30 and 03:30 | desk-lead (with scouts, Advisor, trader) |
| `desk-halfday-preclose` | 12:40 on 27 Nov | 01:40 on 28 Nov | trader |
| `desk-halfday-review` | 13:10 on 27 Nov | 02:10 on 28 Nov | reviewer |

26 Nov (Thanksgiving): the market is closed. Runs start, see a closed market and stop.
27 Nov (half day, last session): no new entries, and the book is flattened at 12:40 New York time.

## Wan's Assets dashboard

A read-only web dashboard for the paper account. It shows what the desk reported and has no
trading controls. The hosted copy runs as a private Qoder Site; the same page runs locally.

![Portfolio overview](docs/dashboard/overview-light.png)

### Walkthrough

| View | What it shows |
|---|---|
| 1. Portfolio overview | Equity against the $100,000 paper start, total return, positions P&L, cash, the equity history and open positions |
| 2. Order records | Orders found in the agent logs, with side, status, fill and the agent's note. This is a sample, not the full broker history |
| 3. Agent desk | How the agents hand work to each other, counted from the run logs, plus a card for each agent |
| 4. Decision feed | Every recorded idea, skip, veto, order and review, newest first, filtered by type, agent or source |
| 5. Run logs | Each cloud run with its summary, errors, credits and tool calls |
| 6. Schedules | The deployments that start the runs and when they next fire |

**Order records**

![Order records](docs/dashboard/orders.png)

**Agent desk.** Thicker lines mean more shared runs. Selecting an agent jumps to its card.

![Agent desk](docs/dashboard/agents.png)

**Decision feed**

![Decision feed](docs/dashboard/decisions.png)

**Run logs**

![Run logs](docs/dashboard/runs.png)

**Schedules**

![Schedules](docs/dashboard/schedules.png)

**Dark theme and phone layout.** The toggle at the top right switches theme; the sidebar becomes
a tab strip on narrow screens.

| Dark | Phone |
|---|---|
| ![Dark theme](docs/dashboard/overview-dark.png) | <img src="docs/dashboard/mobile.png" alt="Phone layout" width="260"> |

### Keyboard shortcuts

| Key | Action |
|---|---|
| `1` to `6` | Switch view |
| `U` | Refresh data |
| `/` | Jump to the search field of the current view |
| `R` | Start or stop the Duck rain |
| `Q` | Start or stop the Duck parade |
| `Esc` | Stop the Ducks and close dialogs |

The Duck in the sidebar gives a one-line comment on the desk when you select it.

![Duck rain](docs/dashboard/duck-rain.png)

### Run it locally

```bash
node tools/dashboard.mjs              # http://127.0.0.1:8766
node tools/dashboard.mjs --port 9000  # another port
node --test tests/test_dashboard.mjs  # backend tests
```

It needs `QODER_PAT` in `.env` and the desk's `ids.json`. It makes read-only calls to Qoder
Cloud Agents, starts no cloud runs and serves only the dashboard's own files. Broker values
are as of the desk's last cloud run, not live quotes.

`node tools/dashboard.mjs --build` writes the snapshot and copies the page into `dist/` for
publishing to the Qoder Site; add `--offline` to build from the saved local mirror instead of
a fresh read. The page is in `web/` and the hosted backend in `functions/`.

## Local report and improvement loop

Three local tools read the cloud desk. They need `QODER_PAT` in `.env`, make read-only calls and
start no cloud runs. Everything they download goes to `data/`, which git ignores.

| Command | What it does |
|---|---|
| `python3 tools/desk_report.py --sync --open` | Mirrors the desk's journal and run logs, then builds and opens `data/dashboard.html` |
| `python3 tools/desk_serve.py --open` | Live page on `http://127.0.0.1:8765` while it runs: re-mirrors every 3 minutes in market hours and marks positions with Yahoo Finance prices every 30 seconds when those are newer than the desk's last broker reading |
| `python3 tools/desk_sync.py` | The mirror step alone (`--full` downloads every run again) |
| `python3 tools/push_prompt.py <agent>` | Shows the difference between a deployed prompt and `prompts/`; `--apply` pushes it |

The dashboard shows equity, return, drawdown against the limits, open positions against their
stops and targets, closed trades, every idea the desk scored and why it was rejected, the next
scheduled runs and credits used. Broker values are as of the desk's last cloud run, not live
quotes. The contest leaderboard rank is not available by API.

`desk_report.py` also writes `data/digest.md`, a summary of the run logs: errors, credits per
agent, which tools each agent called, and the idea funnel. `improvements/PLAYBOOK.md` describes
the daily pass that turns that digest into proposed changes, and `improvements/log.md` records
each proposal, its evidence and its result. No change reaches the live agents without approval.

## Build order

### 1. Set the variables

```bash
export QODER_PAT=...                 # Qoder console > Settings > Personal Access Tokens
export MOOMOO_MCP_URL=...            # from the competition handbook or workshop
export MOOMOO_MCP_TOKEN=...          # only if the MCP needs a bearer token
export TELEGRAM_BOT_TOKEN=...        # optional: from @BotFather
export TELEGRAM_CHAT_ID=...          # optional: your chat id, after you message the bot once
```

If a Moomoo MCP vault already exists in your Qoder account, reuse it instead of setting
`MOOMOO_MCP_TOKEN`: write `{"vault": "vault_..."}` to `ids.json` before the first run.

Check which model names your account has (`GET /api/v1/cloud/models`) and override
`MODEL_LEAD` / `MODEL_WORKER` if `ultimate` and `auto` are not both listed.

### 2. Create everything

```bash
pip install requests
python3 setup.py --dry-run     # read the payloads first
python3 setup.py               # writes ids.json
```

If a call fails, the script stops and prints Qoder's error. Fix the payload in `setup.py` and run
it again: it skips anything already recorded in `ids.json`.

### 3. Preflight (places no orders)

Start one session on the `trader` agent with the memory store attached and send `PREFLIGHT`:

```bash
python3 - <<'PY'
import json, os, requests
ids = json.load(open("ids.json")); H = {"Authorization": "Bearer " + os.environ["QODER_PAT"]}
B = "https://api.qoder.com/api/v1/cloud"
env = {"DESK_HOME": "/mnt/memory/trading-desk-state/desk"}
s = requests.post(B + "/sessions", headers=H, json={
    "agent": {"id": ids["agent:trader"], "type": "agent"}, "environment_id": ids["environment"],
    "title": "Preflight", "vault_ids": [ids["vault"]] if "vault" in ids else [],
    "environment_variables": env,
    "resources": [{"type": "memory_store", "memory_store_id": ids["memory_store"], "access": "read_write"}],
}).json()
print(s["id"])
requests.post(f"{B}/sessions/{s['id']}/events", headers=H, json={"events": [
    {"type": "user.message", "content": [{"type": "text", "text": "PREFLIGHT"}]}]})
PY
```

Watch it in the Qoder console. Then run it a second time in a new session. It passes when:

- the agent lists the Moomoo tools and reads the paper account at about US$100,000;
- the second run reports the marker file written by the first (state persists across sessions);
- the session never stops to ask for tool approval.

### 4. Order-tool lockdown (already in `setup.py`)

The Moomoo MCP server exposes paper tools (`sim_trade_*`), live-account tools (`trading_order_*`)
and crypto tools side by side. `setup.py` hard-codes the split:

- `SIM_ORDER_TOOLS` (paper place, modify, cancel): enabled for the trader, disabled for everyone else.
- `BLOCKED_TOOLS` (live orders, crypto orders, watchlist edits): disabled for every agent.

If the server adds or renames an order tool, edit those two lists and run `python3 setup.py --update`.

### 5. First trading run

`desk-morning` fires at 22:50 Singapore time. Watch the first one, then check credits used.

## Credit budget

You have 1,500 credits. Qoder's guide puts a complex multi-turn task at roughly 20 to 50 credits,
and the morning run is four agent threads plus the Advisor.

| Run | Rough cost | Per day |
|---|---|---|
| Morning desk | 60 to 120 | 1 |
| Midday | 10 to 25 | 1 |
| Pre-close | 10 to 25 | 1 |
| Review | 20 to 40 | 1 |

That is 100 to 210 a day over eight sessions, which can exceed the budget at the top of the range.
These are estimates, not measurements: check the real figure after night one. If the morning run
costs more than about 100 credits, pause `desk-midday`, or set `MODEL_LEAD` to a cheaper model
and run `setup.py --update`.

## If something does not match the docs

| Symptom | Likely cause | What to change |
|---|---|---|
| Session waits with `requires_action` | MCP tools default to ask | Do step 4 so every Moomoo tool has an explicit policy |
| Agent creation fails on `mcp_toolset` | Schema differs from the permission-policy doc | Remove that entry in `toolset()` and rerun |
| Second preflight does not see the marker file | Memory store is not a plain writable folder | Tell me: state has to move to the memory API or OSS storage |
| Scripts not found | Skills mount somewhere unexpected | The prompts use `find`; check the path the agent reports |
| Moomoo MCP is not a URL (local OpenD) | It cannot be attached as a remote MCP server | Tell me how the workshop connected it |
| No stop orders on the paper account | Broker limitation | Stops are then enforced only at each run: add runs at 11:30 and 14:30 New York time |

## Changing risk limits

Edit `skills/risk-gate/risk_limits.json`, upload a new skill version, and note the change and the
reason in your deck. The agents never change limits themselves. `calendar_overlays` blocks new
entries on 25 and 27 November and halves the gross cap on those dates; do not remove it.
