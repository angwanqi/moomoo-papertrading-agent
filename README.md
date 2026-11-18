# Trading desk for the Moomoo x Qoder AI Trading Agent Challenge

A multi-agent paper-trading desk for Qoder Cloud Agents: six agents, four reusable skills,
six scheduled deployments, and a deterministic risk gate.

Status: the Python scripts are tested offline (`python3 tests/test_scripts.py`). `setup.py` and
the agent prompts follow Qoder's public docs but have not been run against a live Qoder account
or the Moomoo MCP. Run the preflight in step 3 before the first trading run.

## What is in the package

| Path | What it is |
|---|---|
| `STRATEGY.md` | Thesis, setups, exits, invalidation conditions and every risk limit |
| `prompts/` | System prompt per agent, plus `_shared.md` appended to all of them |
| `skills/risk-gate` | Sizing, limits, daily-loss halt, drawdown response, kill switch, fill audit |
| `skills/trade-journal` | Decision log, fill log, equity snapshots, metrics, HTML dashboard |
| `skills/market-calendar` | Session clock: holiday, half day, minutes to close, last session |
| `skills/telegram-notify` | One-line Telegram notifications |
| `config/risk_limits.json` | The limits (a copy ships inside the risk-gate skill) |
| `setup.py` | Creates environment, memory store, skills, agents, deployments and the concierge session |
| `tests/test_scripts.py` | Offline tests for the scripts |
| `relay/` | Telegram relay for Google Cloud Run (runs outside Qoder; see `relay/README.md`) |

## Agents

| Agent | Runs | Broker access | Job |
|---|---|---|---|
| `desk-lead` | Morning deployment (coordinator) | Read | Regime, delegates to scouts, Advisor challenge, picks up to 3 orders |
| `catalyst-scout` | Child of desk-lead | Read | Gap-and-hold ideas on fresh catalysts |
| `momentum-scout` | Child of desk-lead | Read | Trend breakouts in the strongest sectors |
| Advisor | Consulted by desk-lead | None | Bear case on the shortlist (Qoder's built-in advisor pattern) |
| `trader` | Child of desk-lead, plus midday and pre-close deployments | Trade | Runs the risk gate, places approved orders, manages stops and exits |
| `reviewer` | After-close deployment | Read | Reconciles fills, metrics, review, lessons, dashboard |
| `concierge` | Long-lived session behind the Telegram relay | Trade (exits only) | Answers you; pause, resume, kill, flatten |

## Schedule

Cron expressions use New York time, so they stay correct whatever your clock does.

| Deployment | New York | Singapore | Agent |
|---|---|---|---|
| `desk-morning` | 09:50 | 22:50 | desk-lead (with scouts, Advisor, trader) |
| `desk-midday` | 13:00 | 02:00 | trader |
| `desk-preclose` | 15:40 | 04:40 | trader |
| `desk-review` | 16:10 | 05:10 | reviewer |
| `desk-halfday-preclose` | 12:40 on 27 Nov | 01:40 on 28 Nov | trader |
| `desk-halfday-review` | 13:10 on 27 Nov | 02:10 on 28 Nov | reviewer |

26 Nov (Thanksgiving): the market is closed. Runs start, see a closed market and stop.
27 Nov (half day, last session): no new entries, and the book is flattened at 12:40 New York time.

## Build order

### 1. Set the variables

```bash
export QODER_PAT=...                 # Qoder console > Settings > Personal Access Tokens
export MOOMOO_MCP_URL=...            # from the competition handbook or workshop
export MOOMOO_MCP_TOKEN=...          # only if the MCP needs a bearer token
export TELEGRAM_BOT_TOKEN=...        # same bot as the relay
export TELEGRAM_CHAT_ID=...
```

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
env = {"DESK_HOME": "/data/.qoder/awareness/desk",
       "TELEGRAM_BOT_TOKEN": os.environ.get("TELEGRAM_BOT_TOKEN", ""),
       "TELEGRAM_CHAT_ID": os.environ.get("TELEGRAM_CHAT_ID", "")}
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
- you receive "Desk preflight complete" on Telegram;
- the session never stops to ask for tool approval.

### 4. Lock down the order tools

Take the tool names from `capabilities.json` in the preflight output and push them:

```bash
export MOOMOO_TOOLS="all,tool,names,comma,separated"
export MOOMOO_ORDER_TOOLS="the,place,modify,cancel,ones"
python3 setup.py --update
```

This sets the order tools to `always_deny` for desk-lead, both scouts and the reviewer, and
`always_allow` for the trader and concierge.

### 5. Point the Telegram relay at the concierge

Deploy the relay in `relay/` if you have not already, then set `QODER_SESSION_ID` on it to `session:concierge` from `ids.json`.
Send `/status` to check.

### 6. First trading run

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
reason in your deck. The agents never change limits themselves.
