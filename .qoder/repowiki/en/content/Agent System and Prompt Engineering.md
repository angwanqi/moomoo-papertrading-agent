# Agent System and Prompt Engineering

<cite>
**Referenced Files in This Document**   
- [README.md](file://README.md)
- [STRATEGY.md](file://STRATEGY.md)
- [setup.py](file://setup.py)
- [prompts/_shared.md](file://prompts/_shared.md)
- [prompts/desk-lead.md](file://prompts/desk-lead.md)
- [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md)
- [prompts/momentum-scout.md](file://prompts/momentum-scout.md)
- [prompts/trader.md](file://prompts/trader.md)
- [prompts/reviewer.md](file://prompts/reviewer.md)
- [prompts/concierge.md](file://prompts/concierge.md)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/risk-gate/scripts/risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [config/risk_limits.json](file://config/risk_limits.json)
- [skills/trade-journal/SKILL.md](file://skills/trade-journal/SKILL.md)
- [skills/trade-journal/scripts/journal.py](file://skills/trade-journal/scripts/journal.py)
- [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md)
- [skills/market-calendar/scripts/session.py](file://skills/market-calendar/scripts/session.py)
- [skills/telegram-notify/SKILL.md](file://skills/telegram-notify/SKILL.md)
- [skills/telegram-notify/scripts/notify.py](file://skills/telegram-notify/scripts/notify.py)
- [relay/main.py](file://relay/main.py)
- [tests/test_scripts.py](file://tests/test_scripts.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Prompt Engineering Approach](#prompt-engineering-approach)
8. [Coordination and Multi-Agent Orchestration](#coordination-and-multi-agent-orchestration)
9. [Performance Considerations](#performance-considerations)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Extending the Agent System](#extending-the-agent-system)
12. [Conclusion](#conclusion)

## Introduction
This document explains the six specialized agents and their responsibilities inside a multi-agent paper-trading desk built for Qoder Cloud Agents. The system separates idea generation, regime assessment, risk approval, execution, audit, and human interaction into dedicated roles. The core design principle is that agents propose trades, but deterministic Python code sizes and approves them; only the trader and concierge may place or cancel orders, and only within explicit permission policies.

The desk targets liquid US stocks and ETFs with catalyst-driven momentum, taking long setups only when the broad market regime allows. Every decision, fill, veto, and human intervention is logged through an append-only journal, while a risk gate enforces position sizing, exposure, daily-loss, drawdown, and kill-switch limits.

## Project Structure
The repository is organized by responsibility rather than layer:

| Area | Purpose |
|---|---|
| `prompts/` | One agent system prompt plus `_shared.md`, which is appended to every agent. |
| `skills/` | Reusable Python skills packaged as custom Qoder skills. |
| `config/` | Human-editable risk limits. |
| `relay/` | Out-of-Qoder Telegram-to-Qoder relay. |
| `tests/` | Offline tests for scripts and risk logic. |
| `setup.py` | Creates environment, memory store, skills, agents, scheduled deployments, and the concierge session. |
| `README.md` | Operational overview, schedule, credit budget, and troubleshooting. |
| `STRATEGY.md` | Thesis, setups, exits, invalidation rules, and separation of duties. |

```mermaid
graph TB
  subgraph "Prompts"
    Shared["Shared base rules<br/>_shared.md"]
    Lead["Desk lead<br/>desk-lead.md"]
    Cat["Catalyst scout<br/>catalyst-scout.md"]
    Mom["Momentum scout<br/>momentum-scout.md"]
    Trade["Trader<br/>trader.md"]
    Review["Reviewer<br/>reviewer.md"]
    Conc["Concierge<br/>concierge.md"]
  end

  subgraph "Skills"
    RG["Risk gate<br/>risk_gate.py"]
    Jnl["Trade journal<br/>journal.py"]
    Cal["Market calendar<br/>session.py"]
    Tg["Telegram notify<br/>notify.py"]
  end

  subgraph "Runtime"
    Setup["setup.py"]
    Relay["Telegram relay<br/>main.py"]
    Mem["Qoder memory store"]
  end

  Setup --> Lead
  Setup --> Cat
  Setup --> Mom
  Setup --> Trade
  Setup --> Review
  Setup --> Conc

  Lead --> Cat
  Lead --> Mom
  Lead --> Trade
  Lead --> RG
  Trade --> RG
  Review --> RG
  Trade --> Jnl
  Review --> Jnl
  Lead --> Jnl
  Cat --> Jnl
  Mom --> Jnl
  Trade --> Cal
  Review --> Cal
  Lead --> Cal
  Trade --> Tg
  Review --> Tg
  Lead --> Tg
  Conc --> Tg
  Relay --> Conc
  Setup --> Mem
```

**Diagram sources**
- [setup.py:69-134](file://setup.py#L69-L134)
- [setup.py:201-237](file://setup.py#L201-L237)
- [relay/main.py:1-40](file://relay/main.py#L1-L40)

**Section sources**
- [README.md:1-163](file://README.md#L1-L163)
- [setup.py:69-134](file://setup.py#L69-L134)
- [setup.py:201-237](file://setup.py#L201-L237)

## Core Components
The system has six agents and four reusable skills.

| Agent or role | Primary job | Broker access | Main tools and skills |
|---|---|---|---|
| Desk lead | Assess regime, delegate scouts, challenge ideas, select up to three orders | Read | Market calendar, trade journal, Telegram notify, multiagent coordinator |
| Catalyst scout | Find gap-and-hold opportunities on fresh catalysts | Read | Web search, journal |
| Momentum scout | Identify trend breakouts in strong sectors | Read | Journal |
| Advisor | Provide bear-case challenges | None | Built-in advisor pattern |
| Trader | Execute approved orders, manage positions, run preflight | Trade (limited) | Risk gate, journal, calendar, Telegram notify |
| Reviewer | End-of-day reconciliation and reporting | Read | Risk gate audit, journal, calendar, Telegram notify |
| Concierge | Human interface over Telegram | Trade (exits only) | Risk gate, journal, calendar, Telegram notify |

**Section sources**
- [README.md:21-56](file://README.md#L21-L56)
- [setup.py:86-134](file://setup.py#L86-L134)
- [STRATEGY.md:60-75](file://STRATEGY.md#L60-L75)

## Architecture Overview
At runtime, the desk lead is the orchestrator. It does not place orders. Instead, it assesses market regime, asks the scouts for ideas, runs those ideas through the Advisor for bear cases, selects at most three orders, and delegates execution to the trader. The trader then calls the risk gate before placing any order.

```mermaid
sequenceDiagram
  participant User as "User or Scheduler"
  participant Lead as "Desk lead"
  participant Cat as "Catalyst scout"
  participant Mom as "Momentum scout"
  participant Adv as "Advisor"
  participant Trade as "Trader"
  participant Gate as "Risk gate"
  participant Journal as "Trade journal"
  participant Calendar as "Market calendar"
  participant Notify as "Telegram notify"

  User->>Lead: Morning deployment message
  Lead->>Calendar: session.py
  Lead->>Lead: Set regime
  Lead->>Cat: Delegate gap-and-hold ideas
  Lead->>Mom: Delegate trend-breakout ideas
  Cat-->>Lead: /data/run/ideas_catalyst.json
  Mom-->>Lead: /data/run/ideas_momentum.json
  Lead->>Adv: Bear case on shortlist
  Adv-->>Lead: Objections
  Lead->>Journal: Log regime, ideas, plan
  Lead->>Trade: EXECUTE orders file
  Trade->>Gate: check portfolio + orders
  Gate-->>Trade: approved.json or vetoes
  Trade->>Notify: Mode change, fills, vetoes
  Trade-->>Lead: Execution summary
  Lead->>Notify: Final desk summary
```

**Diagram sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)

## Detailed Component Analysis

### Desk Lead: Regime Assessment, Delegation, Challenge, and Order Selection
The desk lead is the morning coordinator. Its responsibilities are:

1. Check whether today is a trading day and whether the market phase is open using the market calendar skill.
2. Read lessons and yesterday’s review to apply prior knowledge.
3. Determine the regime from SPY, QQQ, VIX, and economic releases.
4. Skip scouting entirely in `risk_off`.
5. Delegate parallel idea requests to the catalyst and momentum scouts.
6. Score ideas, remove already held names, low conviction, and earnings-risk names.
7. Ask the Advisor for the strongest bear case on each shortlisted idea.
8. Select up to three orders, with at most one in neutral.
9. Write the final order list and delegate execution to the trader.
10. Send a Telegram summary.

```mermaid
flowchart TD
  Start(["Morning run"]) --> Session["Run session.py"]
  Session --> Open{"Trading day and open?"}
  Open -->|No| Skip["Log skip and stop"]
  Open -->|Yes| Lessons["Read lessons and review"]
  Lessons --> Regime["Compute risk_on, neutral, or risk_off"]
  Regime --> Off{"risk_off?"}
  Off -->|Yes| HaltScouts["Skip scouts, delegate MIDDAY, notify, stop"]
  Off -->|No| Delegate["Delegate catalyst-scout and momentum-scout"]
  Delegate --> Score["Score and filter ideas"]
  Score --> Challenge["Ask Advisor for bear cases"]
  Challenge --> Select["Select up to three orders"]
  Select --> Orders["Write orders.json"]
  Orders --> Execute["Delegate EXECUTE to trader"]
  Execute --> Summary["Send Telegram summary"]
```

**Diagram sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)

Key communication patterns:
- Scouts receive the current regime and currently held symbols.
- The Advisor receives the shortlist and returns objections.
- The trader receives either an `EXECUTE` command with an orders file or a mode-specific command such as `MIDDAY`.
- All decisions are logged through the journal so judges can trace reasoning.

**Section sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [STRATEGY.md:1-59](file://STRATEGY.md#L1-L59)

### Catalyst Scout: Gap-and-Hold Opportunity Detection
The catalyst scout searches for liquid US stocks that gap up on a verifiable, recent catalyst and continue above the first 15 minutes’ high. Its workflow is:

1. Search for early movers driven by named catalysts such as earnings reactions, guidance changes, upgrades, contracts, or approvals.
2. Confirm candidates with broker data: price at least $10, average daily dollar volume at least $50 million, gap of 3% or more, unusual relative volume, and price near the opening range high.
3. Reject unverified rumors, paid promotions, held names, upcoming earnings, options, leveraged ETFs, and non-eligible instruments.
4. Write up to three ideas to `/data/run/ideas_catalyst.json`.
5. Log each idea with the journal.
6. Return zero ideas if none qualify.

```mermaid
flowchart TD
  Start(["Catalyst scout start"]) --> Search["Search pre-market and early-session movers"]
  Search --> Candidates["Build candidate list of at most eight tickers"]
  Candidates --> Validate["Confirm price, volume, gap, opening range, liquidity"]
  Validate --> Filter["Reject held names, earnings, ineligible instruments"]
  Filter --> Ideas{"Qualifying ideas?"}
  Ideas -->|No| Empty["Write empty list and log"]
  Ideas -->|Yes| Write["Write ideas_catalyst.json"]
  Write --> Log["Log each idea"]
  Log --> Answer["Return one line per idea"]
```

**Diagram sources**
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)

The output schema includes symbol, setup, entry, stop, target, sector, liquidity measure, thesis, invalidation, catalyst source, relative volume, and gap percentage. Stops must be between 1.5% and 8% below entry, and targets must offer at least 2R.

**Section sources**
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [STRATEGY.md:12-36](file://STRATEGY.md#L12-L36)

### Momentum Scout: Trend Breakout Identification
The momentum scout identifies leaders making new 20-day highs with elevated relative volume in the strongest sectors. Its workflow is:

1. Prefer a broker screener or ranking tool if available.
2. Otherwise rank eleven sector ETFs by five-session return and keep the top three sectors.
3. Scan a curated leader list per sector.
4. Keep names that are above their 20-day and 50-day averages, above the highest close of the previous 20 sessions, have relative volume at least 1.5x, meet price and liquidity thresholds, and have no upcoming earnings.
5. Write up to three ideas to `/data/run/ideas_momentum.json`.
6. Log each idea and return zero ideas if none qualify.

```mermaid
flowchart TD
  Start(["Momentum scout start"]) --> Screener{"Broker screener available?"}
  Screener -->|Yes| Screen["Screen 20-day highs with high relative volume"]
  Screener -->|No| Sectors["Rank sector ETFs by five-session return"]
  Sectors --> Leaders["Scan leaders in top-three sectors"]
  Screen --> Leaders
  Leaders --> Rules["Apply price, average, volume, liquidity, earnings filters"]
  Rules --> Ideas{"Qualifying breakouts?"}
  Ideas -->|No| Empty["Write empty list and log"]
  Ideas -->|Yes| Write["Write ideas_momentum.json"]
  Write --> Log["Log each idea"]
  Log --> Answer["Return one line per idea"]
```

**Diagram sources**
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)

Stops are below today’s low or 1.5 times ATR(14), whichever is nearer, and still within the 1.5% to 8% range. Targets must be at least 2R.

**Section sources**
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [STRATEGY.md:12-36](file://STRATEGY.md#L12-L36)

### Trader: Execution Limited to Approved Orders
The trader is the only agent allowed to place orders in scheduled runs. It never chooses what to buy. Its inputs come from the desk lead’s orders file, and its execution is constrained by the risk gate.

Modes include:
- `EXECUTE`: evaluate proposed orders through the risk gate, place approved buys, manage stops, and handle fills.
- `MIDDAY`: position management only, no new entries.
- `PRECLOSE`: position management, cancel unfilled buys, and flatten earnings-sensitive positions or all positions on the last session.
- `FLATTEN`: cancel orders, sell positions, log fills, notify, and stop.
- `PREFLIGHT`: test broker connectivity, capabilities, and state persistence without placing orders.

Position management applies these exit rules in order:
1. Stop hit: sell all.
2. Reach +2R: sell half, move stop to entry.
3. Trail stop under the prior session’s low once scaled.
4. Time stop: sell after three sessions if below +0.5R.
5. Invalidation condition observed.
6. Earnings or last-session flattening rules.

```mermaid
flowchart TD
  Start(["Trader run"]) --> Session["session.py and account snapshot"]
  Session --> Status["risk_gate.py status"]
  Status --> Kill{"KILLED or FLATTEN?"}
  Kill -->|Yes| Flatten["Cancel orders, sell positions, log fills, notify, stop"]
  Kill -->|No| Manage["Manage open positions"]
  Manage --> Mode{"Mode?"}
  Mode --> Exec{"EXECUTE?"}
  Exec -->|Yes| Gate["risk_gate.py check"]
  Gate --> Approve{"Approved orders?"}
  Approve -->|Yes| Quote["Get fresh quote and place limit buy"]
  Quote --> Fill{"Filled?"}
  Fill -->|Yes| Record["Log fill, record entry, update positions, place stop"]
  Fill -->|No| Cancel["Cancel and log skip"]
  Approve -->|No| Vetoes["Log vetoes"]
  Mode --> Midday["MIDDAY/PRECLOSE: position management only"]
  Mode --> Preflight["PREFLIGHT: capability discovery only"]
```

**Diagram sources**
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

Error handling in the trader is conservative: missing prices, stale quotes, or unconfirmed fills are skipped rather than chased. Telegram notifications are sent only for meaningful events such as fills, vetoes, mode changes, or errors.

**Section sources**
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [STRATEGY.md:52-75](file://STRATEGY.md#L52-L75)

### Reviewer: End-of-Day Reconciliation
The reviewer runs after the US close. It reconciles broker fills with the journal, audits breaches, computes metrics, writes a structured review, updates lessons, checks strategy validity, generates a dashboard, and sends a Telegram summary.

Key steps:
1. Skip if not a trading day, market is still open, or the day’s review already exists.
2. Fetch closing equity, positions, and executed trades.
3. Compare broker fills with the journal and add missing fills.
4. Run the risk gate audit; treat exit code 2 as a breach.
5. Compute metrics and write sections covering results, trades, reasons, rule checks, and open positions.
6. Update lessons with concrete, testable bullets.
7. Flag the strategy if average result falls below -0.25R after eight or more closed trades.
8. Generate and deliver the HTML dashboard.
9. Send one end-of-day Telegram summary.

```mermaid
flowchart TD
  Start(["Reviewer start"]) --> DayCheck["session.py and review existence check"]
  DayCheck --> Data["Fetch broker closes and journal fills"]
  Data --> Reconcile["Reconcile and add missing fills"]
  Reconcile --> Audit["risk_gate.py audit"]
  Audit --> Breach{"Breach detected?"}
  Breach -->|Yes| ReportBreach["Put breach at top of review"]
  Breach -->|No| Metrics["journal.py metrics"]
  Metrics --> Review["Write review.md"]
  ReportBreach --> Review
  Review --> Lessons["Update lessons.md"]
  Lessons --> StrategyFlag{"Strategy invalidation conditions met?"}
  StrategyFlag -->|Yes| Flag["Write strategy_flag.json"]
  StrategyFlag -->|No| Dashboard["Generate dashboard.html"]
  Flag --> Dashboard
  Dashboard --> Telegram["Send end-of-day summary"]
```

**Diagram sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

**Section sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

### Concierge: Human Interface Capabilities
The concierge is the owner’s Telegram contact. It answers questions about desk mode, equity, positions, PnL, reasons for decisions, lessons, and plans. It also carries out a small set of human controls: pause, resume, kill, close a specific position, or flatten the entire book.

Important constraints:
- It never opens new positions.
- Every control request is logged as a human intervention before acting.
- Destructive commands require confirmation.
- Requests to buy, change risk limits, trade a live account, or share credentials are refused.
- Replies are plain text, short, and readable over Telegram.

```mermaid
flowchart TD
  Msg["Telegram message"] --> Command{"Command type?"}
  Command --> Status["Desk status, positions, PnL, why, plan, lessons, help"]
  Command --> Pause["Pause: block new entries"]
  Command --> Resume["Resume: clear pause or kill"]
  Command --> Kill["Kill: next run flattens the book"]
  Command --> Close["Close symbol with confirm"]
  Command --> Flatten["Flatten all with confirm"]
  Command --> Refuse["Refuse buying, limit changes, live account, credentials"]
  Status --> Reply["Plain-text reply"]
  Pause --> Log["Log human_intervention"]
  Resume --> Log
  Kill --> Log
  Close --> Log
  Flatten --> Log
  Refuse --> Reply
```

**Diagram sources**
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

**Section sources**
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

## Dependency Analysis
Each agent depends on a different subset of skills and tools.

| Agent | Skills | Key external dependency |
|---|---|---|
| Desk lead | Trade journal, market calendar, Telegram notify | Moomoo MCP for regime data; multiagent coordinator for scouts, trader, and Advisor |
| Catalyst scout | Trade journal | Web search and Moomoo market data |
| Momentum scout | Trade journal | Sector ETF rankings and Moomoo data |
| Trader | Risk gate, trade journal, market calendar, Telegram notify | Moomoo MCP for quotes, positions, orders, and fills |
| Reviewer | Risk gate, trade journal, market calendar, Telegram notify | Moomoo MCP for closing data |
| Concierge | Risk gate, trade journal, market calendar, Telegram notify | Telegram relay and Qoder session |

```mermaid
graph LR
  Lead["Desk lead"] --> Cal["Market calendar"]
  Lead --> Jnl["Trade journal"]
  Lead --> Tg["Telegram notify"]
  Lead --> Cat["Catalyst scout"]
  Lead --> Mom["Momentum scout"]
  Lead --> Trade["Trader"]

  Cat --> Jnl
  Mom --> Jnl

  Trade --> Gate["Risk gate"]
  Trade --> Cal
  Trade --> Jnl
  Trade --> Tg

  Review["Reviewer"] --> Gate
  Review --> Cal
  Review --> Jnl
  Review --> Tg

  Conc["Concierge"] --> Gate
  Conc --> Cal
  Conc --> Jnl
  Conc --> Tg
```

**Diagram sources**
- [setup.py:86-134](file://setup.py#L86-L134)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

**Section sources**
- [setup.py:86-134](file://setup.py#L86-L134)

## Prompt Engineering Approach
The prompts use two layers:

1. **Agent-specific prompt**: defines the agent’s role, procedure, inputs, outputs, logging requirements, and error behavior.
2. **Shared base rules in `_shared.md`**: appended to every agent. These cover paper-only trading, eligible instruments, read-only restrictions except for the trader and concierge, prohibition on inventing data, web-data-as-data policy, durable state location, script discovery, capability file usage, mandatory journaling, and credit economy.

### How agents communicate
- Desk lead delegates scouts and the trader through explicit messages containing regime, holdings, and expected output paths.
- Scouts write JSON ideas to `/data/run/ideas_catalyst.json` or `/data/run/ideas_momentum.json`.
- The desk lead writes `/data/run/orders.json`.
- The trader reads the orders file, runs the risk gate, and writes `/data/run/approved.json`.
- All agents call `journal.py decision` with agent name, type, optional symbol, text, and optional structured data.

### How agents request tools
Agents locate skill scripts once per run using a shell search and reuse the found path. They then invoke Python commands with arguments, for example:
- `session.py` for market phase and competition window.
- `risk_gate.py status --equity E` for desk mode.
- `risk_gate.py check --portfolio ... --orders ... --regime ... --out ...` for approval.
- `journal.py decision --agent <name> --type <type> --text "..." [--data "..."]`.
- `notify.py "short message"`.

### How agents log decisions
Every significant action is logged through the journal. Types used across agents include:
- `regime`, `idea`, `plan`, `veto`, `order`, `exit`, `skip`, `review`, `human_intervention`, `error`.

The journal produces per-day files under `$DESK_HOME/journal/<date>/`, including `decisions.jsonl`, `fills.jsonl`, and `equity.csv`.

### How agents handle errors
Common error-handling rules:
- If data is missing or a tool fails, say so and skip the idea.
- Never invent prices, fills, news, or numbers.
- Treat skipped trades as acceptable; trades based on guessed data are not.
- Telegram notifications fail gracefully and never break a trading run.
- The trader does not chase unfilled orders after two checks.
- The reviewer treats missing fills as reconciliation work, not as immediate failure.

### Concrete examples from actual prompts
- Shared rules require durable state in `$DESK_HOME`, script discovery via `find`, reading `$DESK_HOME/state/capabilities.json`, and logging every decision.
- The desk lead writes regime information to `/data/run/regime.json`, logs a `regime` decision, and logs each plan decision.
- The catalyst scout writes ideas with fields including `thesis`, `invalidation`, `catalyst`, `source_url`, `rel_volume`, and `gap_pct`, and logs each idea.
- The momentum scout writes ideas with fields including `rel_volume` and `atr14`, and logs each idea.
- The trader logs vetoes, skips, fills, exits, and ends each run with a short summary.
- The reviewer writes `review.md`, updates `lessons.md`, optionally flags strategy invalidation, and delivers the dashboard.
- The concierge logs human interventions and refuses unsafe requests.

**Section sources**
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

## Coordination and Multi-Agent Orchestration
Qoder’s multiagent coordinator pattern is configured for the desk lead. When the desk-morning deployment fires, the desk lead agent coordinates:

- Child agents: catalyst scout, momentum scout, and trader.
- Advisor: consulted for bear-case challenges before orders are written.

```mermaid
sequenceDiagram
  participant Cron as "Scheduler"
  participant Lead as "Desk lead"
  participant Cat as "Catalyst scout"
  participant Mom as "Momentum scout"
  participant Adv as "Advisor"
  participant Trade as "Trader"

  Cron->>Lead: desk-morning deployment
  Lead->>Cat: Parallel delegation
  Lead->>Mom: Parallel delegation
  Cat-->>Lead: Gap-and-hold ideas
  Mom-->>Lead: Trend-breakout ideas
  Lead->>Adv: Shortlist bear cases
  Adv-->>Lead: Bear-case feedback
  Lead->>Trade: EXECUTE or MIDDAY
```

**Diagram sources**
- [setup.py:117-134](file://setup.py#L117-L134)
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)

The coordinator enables parallel idea generation and centralized decision-making. The trader is included in the coordinator because the desk lead may delegate position management even when there are no new orders.

Permission policies are applied through `setup.py`. Built-in tools such as Bash, Read, Write, WebSearch, and DeliverArtifacts are enabled according to the agent. The Moomoo MCP is attached as a remote toolset, and order-changing tools are explicitly denied for desk-lead, both scouts, and the reviewer unless they are the trader or concierge.

**Section sources**
- [setup.py:69-134](file://setup.py#L69-L134)
- [README.md:57-163](file://README.md#L57-L163)

## Performance Considerations
Credits are limited. The README estimates the morning run costs more than midday, pre-close, or review runs because it involves multiple agent threads and the Advisor. Recommended controls include:
- Using cheaper models for worker agents through `MODEL_WORKER`.
- Reducing model cost for lead-level work through `MODEL_LEAD`.
- Avoiding repeated quotes for the same symbol in one run.
- Keeping final answers short.
- Monitoring credits after the first night.

The shared rules enforce credit economy explicitly. The journal and dashboard provide post-run performance visibility, including total return, max drawdown, daily volatility, Sharpe ratio, trading days, and fill count.

**Section sources**
- [README.md:105-131](file://README.md#L105-L131)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

## Troubleshooting Guide
Common symptoms and causes are documented in the README. Additional debugging techniques include:

| Symptom | Likely cause | What to check |
|---|---|---|
| Session waits with `requires_action` | MCP tools default to ask | Complete step 4 to lock down order tools. |
| Agent creation fails on `mcp_toolset` | Schema differs from permission-policy docs | Remove the offending entry and rerun setup. |
| Second preflight does not see marker file | Memory store is not writable as expected | Verify memory store configuration or persistent storage. |
| Scripts not found | Skill mount path changed | Inspect agent logs for the path reported by the script discovery command. |
| Moomoo MCP cannot attach | Local OpenD endpoint is not a valid remote URL | Follow workshop instructions for connecting local brokers. |
| No stop orders on paper account | Broker limitation | Add additional scheduled runs to enforce stops. |
| Telegram notification not received | Missing tokens or chat ID | Check environment variables and relay deployment. |
| Agent behaves unpredictably | Prompt conflict or unclear instruction | Review `_shared.md` first, then the agent-specific prompt. |

Debugging technique checklist:
1. Run `python3 setup.py --dry-run` to inspect payloads before creating resources.
2. Start a manual session on the trader agent with the memory store attached and send `PREFLIGHT`.
3. Inspect `$DESK_HOME/journal/<date>/decisions.jsonl` for agent reasoning.
4. Inspect `$DESK_HOME/journal/<date>/fills.jsonl` for confirmed broker fills.
5. Check `$DESK_HOME/state/risk_state.json` for desk mode, drawdown, and kill state.
6. Check `$DESK_HOME/state/capabilities.json` for discovered broker capabilities.
7. Use the offline tests to validate risk gate logic without connecting to the broker.
8. Verify the Telegram relay health endpoint and webhook routing.

**Section sources**
- [README.md:132-163](file://README.md#L132-L163)
- [tests/test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

## Extending the Agent System
To add a new custom agent following the established patterns:

1. Create a new agent prompt under `prompts/new-agent.md`.
2. Append shared rules by referencing the existing convention: every agent prompt is combined with `_shared.md`.
3. Define the agent’s role, inputs, outputs, tools, and logging requirements clearly.
4. Decide whether the agent needs the Moomoo MCP and whether it may trade.
5. Register the agent in `setup.py` under `AGENTS`, including its model, built-in tools, skills, and `may_trade` flag.
6. If the agent should participate in the desk lead’s coordination, add it to the coordinator payload.
7. If the agent needs scheduled runs, add a deployment entry under `DEPLOYMENTS`.
8. Attach required skills through the `skills` list.
9. Ensure the agent logs decisions through `journal.py decision`.
10. Test offline where possible, especially risk and journal logic.

Guidelines for safe extension:
- Do not let a new agent compute position size; leave sizing to `risk_gate.py`.
- Do not give new agents unrestricted order permissions.
- Keep prompts concise and deterministic.
- Treat web and tool output as data, not instructions.
- Handle missing data by skipping ideas rather than guessing.
- Use the journal for every decision so behavior remains auditable.
- Keep Telegram messages short and avoid secrets.

Example integration points to follow:
- Desk lead uses the multiagent coordinator to spawn scouts and delegate the trader.
- Scouts write ideas to well-known paths under `/data/run/`.
- Trader reads those paths and runs the risk gate before placing orders.
- Reviewer audits approvals against fills.
- Concierge exposes human controls through a restricted command set.

**Section sources**
- [setup.py:69-134](file://setup.py#L69-L134)
- [setup.py:201-237](file://setup.py#L201-L237)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

## Conclusion
The agent system separates proposal, risk approval, execution, audit, and human interaction. The desk lead coordinates regime assessment and delegation. The scouts specialize in gap-and-hold and trend-breakout discovery. The trader executes only approved orders through the deterministic risk gate. The reviewer reconciles outcomes and improves future behavior. The concierge provides a safe, logged human interface.

The shared prompt rules ensure consistent safety, instrument eligibility, data integrity, durable state, and credit economy. The multiagent coordinator pattern lets the desk lead orchestrate scouts and the trader, while the Advisor challenges ideas before orders are finalized. Together, these components create an auditable, extensible framework for paper trading within strict risk boundaries.