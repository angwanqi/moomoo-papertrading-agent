---
name: trade-journal
description: Append-only decision log, fill log, equity snapshots, performance metrics and an HTML dashboard for a trading agent. Use whenever an agent makes a decision, gets a fill, snapshots account equity, needs today's history, or needs to produce a performance report.
---

# Trade journal

Script: `scripts/journal.py` (Python 3 standard library only). Data is written under
`$DESK_HOME/journal/` and survives across sessions: one folder per trading date (New York time)
with `decisions.jsonl` and `fills.jsonl`, plus `equity.csv` at the top level.

## Commands

| Command | Purpose |
|---|---|
| `decision --agent A --type T [--symbol S] --text "..." [--data '{...}']` | Log a decision. Types used by the desk: `regime`, `idea`, `plan`, `veto`, `order`, `exit`, `skip`, `review`, `human_intervention`, `error` |
| `fill --symbol S --side buy\|sell --qty N --price P [--order-id X] [--note "..."]` | Log a confirmed fill. Only log fills the broker has confirmed |
| `equity --value E --phase open\|midday\|preclose\|close` | Snapshot account equity |
| `metrics` | Return, max drawdown, daily volatility, Sharpe, fill count as JSON |
| `day [--date YYYY-MM-DD]` | Print one day's decisions and fills |
| `dashboard --out FILE.html` | Self-contained HTML dashboard: tiles, equity curve, fills, decision log |

Write a decision entry for everything a judge would want to see explained: why a trade was taken,
why one was skipped, and every veto from the risk gate.
