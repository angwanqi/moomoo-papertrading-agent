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
| `status --equity E` | First thing in every run. Returns `mode`: NORMAL, REDUCED, HALT_DAY, PAUSED or KILLED, and `close_options` (true from the options exit date: sell every option) |
| `check --portfolio P.json --orders O.json --regime risk_on\|neutral\|risk_off --out A.json` | Before placing orders |
| `record --event entry --symbol S` | After each new position is filled. Pass the contract code for an option: it is counted against the option entry limit |
| `record --event stopout\|exit --symbol S --r X` | After each position is closed (`X` = result in R multiples) |
| `audit --approved A.json --fills F.json` | End of day: exit code 2 means a fill was not covered by an approval |
| `pause`, `resume [--equity E]`, `kill` | Human controls only |

## Modes

- **NORMAL**: full size.
- **REDUCED**: drawdown from peak has reached the reduce limit. Size is halved automatically.
- **HALT_DAY**: daily loss limit or stop-out count reached. No new entries today. Exits still allowed.
- **PAUSED**: a human paused the desk. No new entries. Exits still allowed.
- **KILLED**: kill switch. `flatten_all` is true: cancel all orders, sell everything, stop. Only a human `resume` clears it.

`calendar_overlays` in `risk_limits.json` blocks new entries on 25 and 27 November and scales
the gross exposure cap by 0.5 on those dates.

## Input files

`portfolio.json`: `{"equity": 100000, "cash": 60000, "positions": [{"symbol": "NVDA", "qty": 50, "last": 140.2, "sector": "Technology"}]}`
An option position uses the contract code as `symbol`, contracts as `qty` and the premium per
share as `last`: `{"symbol": "NVDA261218P150000", "qty": 1, "last": 8.3}`. The gate applies the
100 multiplier.

`orders.json`: a list. A stock buy needs `symbol, side, entry, stop, target, sector, setup, thesis, invalidation, avg_dollar_volume`.
A sell needs `symbol, side` and optionally `qty` and `reason`.

## Options

Bought calls and puts only, while `allow_options` is true. Any symbol shaped like
`NVDA261218P150000` (root, YYMMDD, C or P, strike x 1000; a `US.` prefix is ignored) is treated
as an option whether or not the order says so. An option buy needs
`symbol, side, entry, bid, ask, delta, open_interest, underlying_price, setup, thesis, invalidation`,
where `entry` is the premium per share. Limits are under `options` in `risk_limits.json`:
allowed underlyings, premium cap per trade and in total, number of option positions, new options
per day, minimum days to expiry, delta range, open interest, spread, the 40% per-name cap on
notional (contracts x 100 x underlying price, plus any stock held in that name), and
`exit_by_date`. One option position per underlying. Option premium counts towards gross exposure
and cash; options do not count towards the stock position or sector limits.

## Output

`approved[]` gives `shares`, `entry_limit`, `stop`, `target` and the `binding_limit` that set the size.
An approved option gives `contracts` instead of `shares`, with `stop` at half the premium and
`target` at double, both set by the gate. `vetoed[]` gives the reason for every rejected order.
Log both to the journal.
