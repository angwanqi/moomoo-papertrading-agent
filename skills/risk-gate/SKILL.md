---
name: risk-gate
description: Deterministic pre-trade risk gate for a trading agent. Use before placing any order, at the start of every trading run to get the desk mode, after every fill or exit, and when a human asks to pause, resume or kill trading. Sizes positions from a fixed risk budget and enforces position, sector, exposure, daily-loss and drawdown limits in code.
---

# Risk gate

All limits live in `risk_limits.json` next to this file. The script is the only place sizes are
computed. Never size a position yourself and never place a buy that is not in its `approved` list.

Script: `scripts/risk_gate.py` (Python 3 standard library only). State is kept in
`$DESK_HOME/state/risk_state.json`.

## Commands

| Command | When |
|---|---|
| `status --equity E` | First thing in every run. Returns `mode`: NORMAL, REDUCED, HALT_DAY, PAUSED or KILLED |
| `check --portfolio P.json --orders O.json --regime risk_on\|neutral\|risk_off --out A.json` | Before placing orders |
| `record --event entry --symbol S` | After each new position is filled |
| `record --event stopout\|exit --symbol S --r X` | After each position is closed (`X` = result in R multiples) |
| `audit --approved A.json --fills F.json` | End of day: exit code 2 means a fill was not covered by an approval |
| `pause`, `resume [--equity E]`, `kill` | Human controls only |

## Modes

- **NORMAL**: full size.
- **REDUCED**: drawdown from peak has reached the reduce limit. Size is halved automatically.
- **HALT_DAY**: daily loss limit or stop-out count reached. No new entries today. Exits still allowed.
- **PAUSED**: a human paused the desk. No new entries. Exits still allowed.
- **KILLED**: kill switch. `flatten_all` is true: cancel all orders, sell everything, stop. Only a human `resume` clears it.

## Input files

`portfolio.json`: `{"equity": 100000, "cash": 60000, "positions": [{"symbol": "NVDA", "qty": 50, "last": 140.2, "sector": "Technology"}]}`

`orders.json`: a list. A buy needs `symbol, side, entry, stop, target, sector, setup, thesis, invalidation, avg_dollar_volume`.
A sell needs `symbol, side` and optionally `qty` and `reason`.

## Output

`approved[]` gives `shares`, `entry_limit`, `stop`, `target` and the `binding_limit` that set the size.
`vetoed[]` gives the reason for every rejected order. Log both to the journal.
