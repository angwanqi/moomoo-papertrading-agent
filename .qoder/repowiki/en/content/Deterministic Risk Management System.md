# Deterministic Risk Management System

<cite>
**Referenced Files in This Document**
- [risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [SKILL.md](file://skills/risk-gate/SKILL.md)
- [risk_limits.json](file://config/risk_limits.json)
- [README.md](file://README.md)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document explains the deterministic risk gate sub-component that sits between a trading agent’s proposed orders and actual execution. Its purpose is narrow: it does not generate ideas, it does not use machine learning, and it does not guess market direction. It receives structured portfolio data and order proposals, computes position sizes from fixed risk parameters, enforces hard limits, and returns either an approved execution plan or a list of vetoes with explicit reasons.

The system is designed for beginners to understand core risk management concepts—such as R-multiples, drawdown protection, exposure caps, and daily loss halts—while giving experienced developers precise implementation details for modification and integration.

## Project Structure
The risk gate lives under the `skills/risk-gate` skill directory. The repository also ships a copy of the configuration at `config/risk_limits.json`, which is the canonical reference used by the README’s change instructions.

```mermaid
graph TB
    Agent["Trading Agent"] --> CLI["Risk Gate CLI"]
    Portfolio["Portfolio JSON"] --> CLI
    Orders["Orders JSON"] --> CLI
    Limits["risk_limits.json"] --> CLI
    CLI --> State["$DESK_HOME/state/risk_state.json"]
    CLI --> Output["Approved / Vetoed JSON"]
    Output --> Agent
```

**Diagram sources**
- [risk_gate.py:1-40](file://skills/risk-gate/scripts/risk_gate.py#L1-L40)
- [risk_gate.py:170-304](file://skills/risk-gate/scripts/risk_gate.py#L170-L304)
- [SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [README.md:1-40](file://README.md#L1-L40)
- [SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

## Core Components
The deterministic risk engine has five functional areas:

| Area | Responsibility | Primary Implementation Location |
|---|---|---|
| State persistence | Stores peak equity, daily counters, pause/kill flags, and closed-trade metrics | State loader and saver functions |
| Desk mode evaluation | Computes NORMAL, REDUCED, HALT_DAY, PAUSED, or KILLED based on drawdown and daily losses | Desk mode evaluator |
| Order approval engine | Validates fields, prices, liquidity, stop/target ratios, position/sector/exposure caps, and regime rules | Order loop and veto helpers |
| Position sizing | Converts a fixed dollar risk budget into integer share counts subject to multiple binding caps | Sizing calculation inside the buy path |
| Lifecycle controls | Status checks, fill recording, audit reconciliation, and human pause/resume/kill | CLI command handlers |

### Fundamental Risk Concepts Explained
- **R-multiple**: A trade result expressed as multiples of its initial risk. Positive R means profit relative to the stop distance; negative R means a loss. The state tracks the sum of realized R values across closed trades.
- **Drawdown protection**: Drawdown measures how far current equity has fallen from the highest recorded peak. When drawdown reaches a reduction threshold, size is reduced; when it reaches the kill threshold, all new entries are blocked and existing positions should be flattened.
- **Position sizing with fixed risk-per-trade**: Instead of guessing how many shares to buy, the engine calculates how much capital would be lost if the stop is hit, then divides the allowed risk budget by that per-share loss to determine shares.
- **Exposure and sector diversification**: Gross exposure compares total long position value to equity under a regime-specific cap. Sector limits prevent overconcentration in one industry.

**Section sources**
- [risk_gate.py:41-120](file://skills/risk-gate/scripts/risk_gate.py#L41-L120)
- [risk_gate.py:121-230](file://skills/risk-gate/scripts/risk_gate.py#L121-L230)
- [risk_gate.py:231-304](file://skills/risk-gate/scripts/risk_gate.py#L231-L304)
- [risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

## Architecture Overview
The risk gate is a command-line tool invoked by agents. It reads three inputs:

1. Configuration from `risk_limits.json`.
2. Live or snapshot portfolio data from a portfolio JSON file.
3. Proposed orders from an orders JSON file.

It writes two outputs:

1. Approval output listing approved buys with computed shares and risk metadata, plus vetoes with reasons.
2. Persistent desk state that survives across runs.

```mermaid
sequenceDiagram
    participant Agent as "Trader Agent"
    participant CLI as "risk_gate.py"
    participant State as "risk_state.json"
    participant Limits as "risk_limits.json"
    participant Portfolio as "portfolio.json"
    participant Orders as "orders.json"
    
    Agent->>CLI: status --equity E [--date]
    CLI->>Limits: load risk limits
    CLI->>State: load state
    CLI->>CLI: evaluate mode
    CLI->>State: save updated state
    CLI-->>Agent: desk mode and reason
    
    Agent->>CLI: check --portfolio P --orders O --regime R
    CLI->>Portfolio: read positions and cash
    CLI->>Orders: read proposed orders
    CLI->>CLI: validate, size, approve or veto
    CLI->>State: persist daily counters
    CLI-->>Agent: approved + vetoed
```

**Diagram sources**
- [risk_gate.py:41-120](file://skills/risk-gate/scripts/risk_gate.py#L41-L120)
- [risk_gate.py:121-230](file://skills/risk-gate/scripts/risk_gate.py#L121-L230)
- [risk_gate.py:231-304](file://skills/risk-gate/scripts/risk_gate.py#L231-L304)
- [SKILL.md:14-43](file://skills/risk-gate/SKILL.md#L14-L43)

## Detailed Component Analysis

### Desk Mode Evaluation and Drawdown Protection
The desk mode is the central control signal. It rolls daily counters when the date changes, updates peak equity, computes drawdown and daily loss percentages, and selects one of five modes:

| Mode | Meaning | New Entries | Exits |
|---|---|---:|---:|
| NORMAL | No limit breached | Yes | Yes |
| REDUCED | Drawdown reached the reduce threshold | Yes, but size factor is reduced | Yes |
| HALT_DAY | Daily loss limit or maximum stop-outs reached | No | Yes |
| PAUSED | Human paused trading | No | Yes |
| KILLED | Kill switch triggered | No | Should flatten |

Key behaviors:

- Peak equity only moves upward when current equity exceeds it.
- Drawdown percentage is calculated against the stored peak equity.
- Daily loss percentage is calculated against the day-start equity after rolling the day.
- Kill state persists until a human explicitly resumes.
- Reduced mode multiplies position size by the configured reduce factor rather than stopping all activity.

```mermaid
flowchart TD
    Start["Evaluate state and equity"] --> RollDay{"Date changed?"}
    RollDay -->|Yes| Reset["Reset daily counters<br/>and set day-start equity"]
    RollDay -->|No| UpdatePeak["Update peak equity"]
    Reset --> UpdatePeak
    UpdatePeak --> ComputeDD["Compute drawdown %"]
    ComputeDD --> ComputeDaily["Compute daily loss %"]
    ComputeDaily --> CheckKill{"killed flag set<br/>or drawdown >= kill threshold?"}
    CheckKill -->|Yes| SetKilled["Set mode = KILLED"]
    CheckKill -->|No| CheckPaused{"paused flag set?"}
    CheckPaused -->|Yes| SetPaused["Set mode = PAUSED"]
    CheckPaused -->|No| CheckDailyLoss{"daily loss >= halt limit?"}
    CheckDailyLoss -->|Yes| SetHalt["Set mode = HALT_DAY"]
    CheckDailyLoss -->|No| CheckStopouts{"stopouts today >= max?"}
    CheckStopouts -->|Yes| SetHalt
    CheckStopouts -->|No| CheckReduce{"drawdown >= reduce threshold?"}
    CheckReduce -->|Yes| SetReduced["Set mode = REDUCED"]
    CheckReduce -->|No| SetNormal["Set mode = NORMAL"]
```

**Diagram sources**
- [risk_gate.py:41-120](file://skills/risk-gate/scripts/risk_gate.py#L41-L120)

**Section sources**
- [risk_gate.py:41-120](file://skills/risk-gate/scripts/risk_gate.py#L41-L120)

### Order Validation and Veto Reasons
The approval engine processes sell orders first, then validates buy orders through a strict checklist.

Sell behavior:
- If there is no long position to sell and shorting is disabled, the order is vetoed.
- If shorting is enabled, the gate still reports that short selling is not implemented here.
- Approved sells carry the requested quantity capped by the held position.

Buy behavior includes these validations before any sizing occurs:

1. Desk mode must allow new entries.
2. Required fields must be present: symbol, side, entry, stop, target, thesis, invalidation, setup, and sector.
3. Options and leveraged ETFs can be rejected by configuration.
4. Entry price must meet the minimum price filter.
5. Average dollar volume must meet the minimum liquidity filter.
6. Stop, entry, and target must satisfy `stop < entry < target` for longs.
7. Stop distance must fall within the configured minimum and maximum percentage bounds.
8. Reward-to-risk ratio must meet the minimum threshold.
9. The symbol must not already be held.
10. The daily new-entry limit must not be exhausted.
11. The total number of positions must not exceed the maximum.
12. The sector count must not exceed the per-sector limit.

Common veto reasons include:

- Missing required fields.
- Desk mode blocking new entries.
- Options or leveraged ETFs disabled.
- Price below minimum.
- Insufficient average dollar volume.
- Invalid stop/target ordering.
- Stop distance outside allowed range.
- Reward-to-risk ratio too low.
- Already holding the symbol.
- Daily entry limit reached.
- Maximum number of positions reached.
- Sector limit reached.

**Section sources**
- [risk_gate.py:121-230](file://skills/risk-gate/scripts/risk_gate.py#L121-L230)

### Position Sizing Algorithm
Position sizing is deterministic and risk-first. The algorithm proceeds as follows:

1. Start with the account equity.
2. Apply the desk size factor: NORMAL uses 1.0, REDUCED uses the configured reduce factor.
3. Compute the dollar risk budget: `equity × risk_per_trade_pct ÷ 100 × size_factor`.
4. Compute raw shares: `floor(risk_budget ÷ (entry − stop))`.
5. Apply four independent caps and take the smallest:
   - Risk cap: the raw shares from step 4.
   - Position cap: shares allowed by the maximum position percentage.
   - Exposure cap: remaining gross exposure capacity divided by entry price.
   - Cash cap: available cash divided by entry price.
6. If shares round to zero, record a veto explaining the binding limit and regime.
7. On approval, update running gross exposure, cash, position count, entries left, sector counts, and simulated positions.

```mermaid
flowchart TD
    Start["Start buy validation"] --> Budget["Compute risk budget<br/>from equity, risk_per_trade_pct, size_factor"]
    Budget --> RawShares["Compute raw shares<br/>from entry minus stop"]
    RawShares --> Caps["Apply four caps:<br/>risk, position_cap, exposure_cap, cash_cap"]
    Caps --> MinShares["Take minimum of all caps"]
    MinShares --> ZeroCheck{"Shares >= 1?"}
    ZeroCheck -->|No| VetoZero["Veto with binding limit and regime"]
    ZeroCheck -->|Yes| UpdateSim["Update gross, cash, positions,<br/>entries_left, sectors"]
    UpdateSim --> Approve["Append approved order with risk_usd,<br/>notional_usd, pct_of_equity, reward_risk"]
```

**Diagram sources**
- [risk_gate.py:160-230](file://skills/risk-gate/scripts/risk_gate.py#L160-L230)

Complexity notes:
- Each order is processed once.
- Position lookup uses a dictionary keyed by symbol, so repeated symbol checks are constant time.
- Gross exposure and sector counting are linear in the number of positions.
- Overall order processing is approximately `O(n)` in the number of orders plus `O(p)` for scanning positions, where `n` is orders and `p` is positions.

**Section sources**
- [risk_gate.py:160-230](file://skills/risk-gate/scripts/risk_gate.py#L160-L230)

### Fill Recording and Audit Reconciliation
After fills occur, the agent records lifecycle events and audits them against approvals.

Record command:
- Requires the daily state to have been initialized by a prior status call.
- `entry` increments the daily entry counter.
- `stopout` increments the daily stop-out counter.
- `exit` and `stopout` both increment the closed-trade counter and add the provided R-multiple to the cumulative sum.

Audit command:
- Loads approved buys and sums their approved share quantities per symbol.
- Loads fills and sums filled buy quantities per symbol.
- Reports breaches where filled quantity exceeds approved quantity.
- Exits with code 0 if clean, or code 2 if breaches exist.

```mermaid
sequenceDiagram
    participant Agent as "Trader Agent"
    participant CLI as "risk_gate.py"
    participant State as "risk_state.json"
    
    Agent->>CLI: record --event entry|stopout|exit --symbol S [--r X]
    CLI->>State: load state
    CLI->>CLI: validate date initialized
    CLI->>CLI: update counters
    CLI->>State: save state
    CLI-->>Agent: event summary
    
    Agent->>CLI: audit --approved A --fills F
    CLI->>CLI: aggregate approved buys
    CLI->>CLI: aggregate filled buys
    CLI-->>Agent: clean or breaches
```

**Diagram sources**
- [risk_gate.py:231-304](file://skills/risk-gate/scripts/risk_gate.py#L231-L304)

**Section sources**
- [risk_gate.py:231-304](file://skills/risk-gate/scripts/risk_gate.py#L231-L304)

### Human Controls: Pause, Resume, and Kill Switch
The control interface provides explicit human overrides:

- `pause`: Marks the desk as paused. New entries are blocked, but exits remain allowed.
- `kill`: Marks the desk as killed. The evaluator sets `flatten_all` to true and rejects new entries.
- `resume`: Clears the paused flag. If the desk was killed, it clears the kill flag and resets peak equity to the supplied equity or last known equity. This prevents an immediate re-trigger of the kill condition.

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Paused : "pause"
    Paused --> Active : "resume"
    Active --> Killed : "kill"
    Paused --> Killed : "kill"
    Killed --> Active : "resume"
```

**Diagram sources**
- [risk_gate.py:260-304](file://skills/risk-gate/scripts/risk_gate.py#L260-L304)

**Section sources**
- [risk_gate.py:260-304](file://skills/risk-gate/scripts/risk_gate.py#L260-L304)

### CLI Interface Reference
The script exposes a single Python entry point with subcommands.

| Command | Purpose | Important Arguments | Expected Behavior |
|---|---|---|---|
| `status` | Evaluate desk mode and persist state | `--equity`, optional `--date` | Prints JSON with mode, drawdown, daily loss, reasons, and counters |
| `check` | Size and approve/veto proposed orders | `--portfolio`, `--orders`, `--regime`, optional `--out`, optional `--date` | Prints and optionally writes JSON with approved and vetoed lists |
| `record` | Record lifecycle events | `--event`, `--symbol`, optional `--r`, optional `--date` | Updates daily counters and cumulative R |
| `audit` | Reconcile fills against approvals | `--approved`, `--fills` | Prints breach report and exits with code 2 on breach |
| `pause` | Pause trading | None | Persists paused flag |
| `kill` | Trigger kill switch | None | Persists killed flag |
| `resume` | Clear pause and optionally clear kill | Optional `--equity` | Resets peak equity when resuming from kill |

#### Input File Contracts

Portfolio JSON example structure:
- `equity`: account equity.
- `cash`: available cash.
- `positions`: array of holdings, each including `symbol`, `qty`, `last`, and `sector`.

Orders JSON example structure:
- Buy order requires: `symbol`, `side`, `entry`, `stop`, `target`, `thesis`, `invalidation`, `setup`, `sector`.
- Optional buy fields include `is_option`, `is_leveraged_etf`, and `avg_dollar_volume`.
- Sell order requires: `symbol`, `side`; optional `qty` and `reason`.

#### Output Contract
The `check` command prints a JSON object containing:
- `status`: desk mode evaluation.
- `regime`: the input regime.
- `approved`: approved buy orders with shares, limits, risk, notional, and metadata.
- `vetoed`: rejected orders with reasons.
- `gross_exposure_after_pct`: simulated gross exposure after all approvals.

**Section sources**
- [SKILL.md:14-43](file://skills/risk-gate/SKILL.md#L14-L43)
- [risk_gate.py:121-304](file://skills/risk-gate/scripts/risk_gate.py#L121-L304)

## Dependency Analysis
The risk gate depends on three main data sources and produces two main outputs.

```mermaid
graph LR
    Limits["risk_limits.json"] --> Engine["Deterministic Risk Engine"]
    Portfolio["portfolio.json"] --> Engine
    Orders["orders.json"] --> Engine
    Engine --> State["risk_state.json"]
    Engine --> Output["approved / vetoed JSON"]
```

Coupling characteristics:
- Configuration coupling is minimal: only field names from `risk_limits.json` are accessed.
- Portfolio coupling assumes a flat schema with numeric `equity`, `cash`, and `positions`.
- Orders coupling assumes arrays or a dict with an `orders` key.
- State coupling is file-based and survives process restarts.
- The trader agent orchestrates calls to this CLI; the risk gate itself has no broker network dependency.

Potential circular dependencies:
- None inside the risk gate.
- External orchestration may form a cycle if the agent calls the risk gate, then updates portfolio data, then calls it again. That is expected workflow, not internal code coupling.

**Section sources**
- [risk_gate.py:1-40](file://skills/risk-gate/scripts/risk_gate.py#L1-L40)
- [risk_gate.py:121-304](file://skills/risk-gate/scripts/risk_gate.py#L121-L304)
- [risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

## Performance Considerations
Because the risk gate is deterministic and operates on small in-memory structures, performance is dominated by I/O rather than computation:

- Loading JSON files and writing state files is the primary cost.
- Order processing is linear in the number of orders and positions.
- The portfolio scan builds a symbol dictionary once, avoiding repeated scans.
- State persistence uses a temporary file followed by atomic replacement, reducing corruption risk on partial writes.

Optimization opportunities:
- Batch multiple order checks into a single `check` call instead of calling the CLI repeatedly.
- Keep portfolio snapshots reasonably sized; very large position books increase gross exposure and sector-counting work.
- Avoid unnecessary writes by consolidating `record` calls when possible, though each call is lightweight.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Issues and Resolutions

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `run status first today so the day state is initialised` | `record` was called before a successful `status` call for the same date | Run `status --equity E` first to initialize daily state |
| All buys vetoed with “size rounds to zero” | Risk budget, position cap, exposure cap, or cash cap produced fewer than one share | Increase equity, lower risk-per-trade impact, widen stop distance, or adjust position/exposure/cash constraints |
| Buy vetoed with missing fields | Order proposal omitted required fields such as thesis, invalidation, setup, or sector | Add all required fields to the buy order |
| Buy vetoed with reward:risk below minimum | Target-to-stop ratio does not meet the configured minimum | Adjust target or stop to improve reward-to-risk |
| Buy vetoed because stop distance out of range | Stop percentage relative to entry is too tight or too wide | Move stop within the configured minimum and maximum percentage bounds |
| Buy vetoed due to sector limit | Another position in the same sector already reached the per-sector cap | Reduce sector concentration or choose a different sector |
| Buy vetoed due to daily new-entry limit | `max_new_entries_per_day` was already reached | Wait until the next trading day or adjust the limit carefully |
| Desk mode unexpectedly KILLED | Drawdown reached the kill threshold, or manual kill was issued | Use `resume --equity E` after reviewing equity and peak reset |
| Desk mode unexpectedly PAUSED | Human paused trading | Use `resume` to resume |
| Audit fails with exit code 2 | Total filled buy quantity exceeded approved quantity for one or more symbols | Investigate execution discrepancies or incorrect approval output |
| State does not survive across sessions | `DESK_HOME` environment variable points to a non-writable or unexpected location | Ensure `$DESK_HOME/state/risk_state.json` exists and is writable |

### Edge Cases in Position Sizing
- **Fractional shares rounded down**: The engine uses integer shares, so small risk budgets or wide stops can round to zero.
- **Already held symbols**: Adding to an existing position is rejected, even if other limits pass.
- **Shorting disabled**: Sells without a long position are vetoed when shorting is disabled.
- **Options and leveraged ETFs**: These are gated by configuration flags.
- **Regime-dependent exposure**: The gross exposure cap changes with `risk_on`, `neutral`, and `risk_off`.
- **Equity snapshot freshness**: The engine trusts the portfolio’s reported equity; stale data can misstate drawdown and exposure.

### Limit Parameter Tuning Guidance
When tuning `risk_limits.json`, consider these interactions:

- Lowering `risk_per_trade_pct` reduces position size but may make every trade too small after rounding.
- Increasing `min_stop_pct` widens stops, which can reduce share counts and trigger zero-size vetoes.
- Tightening `max_position_pct` constrains individual positions independently of risk budget.
- Reducing `max_positions` or `max_per_sector` increases competition among ideas and may produce more vetoes.
- Setting `min_reward_risk` too high can reject otherwise sound setups.
- Lowering `daily_loss_halt_pct` makes the desk more sensitive to intraday losses.
- Reducing `drawdown_reduce_pct` brings reduced sizing earlier; increasing `drawdown_kill_pct` delays the kill switch.

**Section sources**
- [risk_gate.py:41-120](file://skills/risk-gate/scripts/risk_gate.py#L41-L120)
- [risk_gate.py:121-304](file://skills/risk-gate/scripts/risk_gate.py#L121-L304)
- [risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

## Conclusion
The deterministic risk gate is a conservative, rule-based enforcement layer. It separates idea generation from execution safety: agents propose trades, but the gate decides whether those proposals fit the desk’s risk policy. Its strengths are transparency, reproducibility, and explicit veto reasons. Its main operational requirements are fresh portfolio data, complete order payloads, correct CLI invocation order, and careful tuning of `risk_limits.json`.

For beginners, the most important mental model is: risk comes first, size second, and approval third. For developers, the critical implementation boundaries are the desk mode evaluator, the buy-validation checklist, the four-cap position sizing formula, and the persistent state contract.