# Project Overview and Quick Start

<cite>
**Referenced Files in This Document**   
- [README.md](file://README.md)
- [STRATEGY.md](file://STRATEGY.md)
- [setup.py](file://setup.py)
- [tests/test_scripts.py](file://tests/test_scripts.py)
- [functions/index.ts](file://functions/index.ts)
- [functions/handler.mjs](file://functions/handler.mjs)
- [functions/auth.mjs](file://functions/auth.mjs)
- [web/index.html](file://web/index.html)
- [web/dashboard.js](file://web/dashboard.js)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/trade-journal/SKILL.md](file://skills/trade-journal/SKILL.md)
- [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md)
- [skills/telegram-notify/SKILL.md](file://skills/telegram-notify/SKILL.md)
- [prompts/desk-lead.md](file://prompts/desk-lead.md)
- [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md)
- [prompts/momentum-scout.md](file://prompts/momentum-scout.md)
- [prompts/options-scout.md](file://prompts/options-scout.md)
- [prompts/trader.md](file://prompts/trader.md)
- [prompts/reviewer.md](file://prompts/reviewer.md)
- [prompts/_shared.md](file://prompts/_shared.md)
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
10. [Appendices](#appendices)

## Introduction

This project is a multi-agent paper-trading desk built for the Moomoo x Qoder AI Trading Agent Challenge. It runs over six scheduled sessions during the competition window, using US-listed liquid stocks and ETFs with a long-only strategy that combines catalyst research, momentum scanning, and options ideas. The key design principle is that AI agents propose ideas and manage positions, while deterministic code enforces risk limits.

At a high level:

- **Desk**: The whole trading operation, including agents, skills, scheduled deployments, memory store, journal, risk state, and read-only dashboard.
- **Scout**: A read-only idea generator. The `catalyst-scout` looks for gap-and-hold setups on fresh catalysts; the `momentum-scout` looks for trend breakouts in strong sectors; the `options-scout` researches bought call and put ideas on liquid technology names.
- **Risk gate**: Deterministic Python logic that sizes positions from a fixed risk budget and vetoes orders that violate position, sector, exposure, daily-loss, drawdown, or kill-switch limits.
- **Session**: One execution context. Scheduled deployments run morning, midday, pre-close, review, watch, scan, and half-day sessions; the reviewer produces the final report and dashboard.

The system does not claim to be a proven market edge. It is a testable hypothesis over eight sessions, backed by strict rules for entries, exits, regime filtering, and human controls.

### Competition Context

The desk competes in the Moomoo x Qoder AI Trading Agent Challenge. It uses:

- Qoder Cloud Agents for agent orchestration, prompts, tools, and scheduled deployments.
- A Moomoo MCP server for paper-market data and order simulation.
- Qoder Sites and Functions for a private, read-only dashboard that mirrors cloud sessions and memory stores.
- Qoder’s memory store for durable state across scheduled sessions.

The README states that the Python scripts are tested offline, while `setup.py` and the agent prompts follow Qoder’s public documentation but have not been run against a live Qoder account or the Moomoo MCP before this repository was created.

**Section sources**
- [README.md:1-22](file://README.md#L1-L22)
- [STRATEGY.md:1-14](file://STRATEGY.md#L1-L14)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Project Structure

The repository separates concerns into clear layers:

| Layer | Responsibility | Main Paths |
|---|---|---|
| Strategy definition | Thesis, setups, exits, invalidation conditions, and every risk limit | [STRATEGY.md](file://STRATEGY.md) |
| Agent behavior | System prompts defining role, procedure, and desk rules | [prompts/](file://prompts/) |
| Reusable skills | Deterministic scripts packaged as Qoder skills | [skills/](file://skills/) |
| Deployment automation | Creates environment, skills, agents, and deployments | [setup.py](file://setup.py) |
| Offline tests | Validates risk gate, journal, calendar, notifications, and schedule assumptions | [tests/test_scripts.py](file://tests/test_scripts.py) |
| Private dashboard API | Read-only Qoder Function serving verified-user requests | [functions/](file://functions/) |
| Dashboard UI | Static client that calls `/functions/v1/app?action=dashboard` | [web/](file://web/) |
| Desk configuration | Risk limits copied into the skill and referenced by the codebase | [config/risk_limits.json](file://config/risk_limits.json), [skills/risk-gate/risk_limits.json](file://skills/risk-gate/risk_limits.json) |

```mermaid
graph TB
    User["Owner"] --> Browser["Qoder Site<br/>Private Dashboard"]
    Browser --> Functions["Qoder Functions<br/>/functions/v1/app?action=dashboard"]
    Functions --> Auth["User-context validation"]
    Functions --> Service["Desk service"]
    Service --> Sessions["QCA Sessions"]
    Service --> Memory["Memory Store"]
    Scheduler["Qoder Scheduler"] --> DeskLead["Desk Lead"]
    DeskLead --> CatalystScout["Catalyst Scout"]
    DeskLead --> MomentumScout["Momentum Scout"]
    DeskLead --> OptionsScout["Options Scout"]
    DeskLead --> Trader["Trader"]
    Trader --> RiskGate["Risk Gate"]
    Journal["Trade Journal"] --- RiskGate
    Calendar["Market Calendar"] --- Trader
    Notify["Telegram Notify"] --- Trader
    Reviewer["Reviewer"] --> Journal
    Broker["Moomoo Paper Account"] --- Trader
    Broker --- Reviewer
```

**Diagram sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [web/dashboard.js:1-50](file://web/dashboard.js#L1-L50)
- [setup.py:117-140](file://setup.py#L117-L140)
- [skills/risk-gate/SKILL.md:1-20](file://skills/risk-gate/SKILL.md#L1-L20)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

The top-level README provides a quick inventory of what each path contains. The strategy document explains the thesis, regime filter, setups, exits, risk controls, separation of duties, and known limitations.

**Section sources**
- [README.md:10-22](file://README.md#L10-L22)
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)

## Core Components

### Five Agents

| Agent | Role | Broker Access | Primary Job |
|---|---|---:|---|
| `desk-lead` | Coordinator and portfolio manager | Read | Sets regime, delegates scouts, consults Advisor, picks up to three orders, hands them to trader |
| `catalyst-scout` | Idea scout | Read-only | Finds gap-and-hold setups on fresh catalysts |
| `momentum-scout` | Idea scout | Read-only | Finds trend breakouts and pullback reclaims in strong sectors |
| `options-scout` | Idea scout | Read-only | Researches bought call and put ideas on liquid technology names |
| `trader` | Execution agent | Trade | Runs the risk gate, places approved orders, manages stops and exits |
| `reviewer` | Auditor and reporter | Read-only | Reconciles fills, computes metrics, writes lessons and dashboard |

The `Advisor` is not a custom agent here; it is a built-in Qoder advisor consulted by the desk lead as part of the challenge workflow.

#### Desk Lead

The desk lead opens the day about 20 minutes after the US open. It:

1. Checks whether the market is open and whether today is the last session.
2. Reads yesterday’s lessons and review.
3. Determines the regime: risk on, neutral, or risk off.
4. Delegates to both scouts in parallel.
5. Scores ideas, removes weak ones, and asks the Advisor for bear cases.
6. Writes an order list and delegates execution to the trader.
7. Sends one Telegram summary.

It never places orders itself.

#### Scouts

All three scouts are read-only. They do not place orders.

- **Catalyst scout**: Looks for gap-ups on verifiable catalysts with unusual volume and a logical stop below the opening range low.
- **Momentum scout**: Looks for new 20-day highs in the strongest sectors, with relative volume confirmation and a stop near today’s low or 1.5 times the 14-day average true range.
- **Options scout**: Researches bought call and put contracts on liquid technology names, respecting options-specific constraints.

They write structured idea files rather than directly trading.

#### Trader

The trader is the only agent that can place, modify, or cancel orders in scheduled runs. Its responsibilities include:

- Checking market phase and writing portfolio state.
- Running the risk gate status at the start of every run.
- Managing open positions according to stop, profit-taking, trailing, time-stop, invalidation, earnings, and last-session rules.
- Executing only orders approved by the deterministic risk gate.
- Running PREFLIGHT once before the first trading run.

#### Reviewer

The reviewer runs after the US close. It reconciles broker fills with the journal, audits approvals against executions, measures performance, updates lessons, flags strategy invalidation when appropriate, produces the dashboard, and sends a daily summary.

#### Concierge Removal

There is no longer a concierge agent or bidirectional Telegram relay. Pause, resume, kill, flatten, and other human controls are manual `risk_gate.py` commands run from a Qoder session. Notifications remain one-way: the trader reports events such as orders, fills, exits, stop moves, vetoes, halts, and errors; the desk lead sends the morning summary; the reviewer sends the end-of-day summary. Without `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, nothing is sent and the runs are unaffected.

**Section sources**
- [README.md:24-51](file://README.md#L24-L51)
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [prompts/options-scout.md:1-35](file://prompts/options-scout.md#L1-L35)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

### Four Reusable Skills

| Skill | Purpose | Key Behaviors |
|---|---|---|
| `risk-gate` | Deterministic pre-trade risk enforcement | Sizing, limits, daily-loss halt, drawdown response, kill switch, audit |
| `trade-journal` | Audit trail and reporting | Decisions, fills, equity snapshots, metrics, HTML dashboard |
| `market-calendar` | US market session clock | Holiday detection, half-day handling, minutes to close, last session |
| `telegram-notify` | Short alerts | Sends plain-text messages; never fails a run if credentials are missing |

The risk gate is the most critical skill because it is the only place where position sizing and hard risk limits are computed. The other skills support observability, scheduling awareness, and communication.

**Section sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

### Scheduled Deployment Model

The desk uses multiple scheduled deployments aligned to New York time:

| Deployment | New York Time | Singapore Time | Agent |
|---|---|---:|---|
| `desk-morning` | 09:50 | 22:50 | Desk lead with scouts, Advisor, and trader |
| `desk-midday` | 13:00 | 02:00 | Trader |
| `desk-preclose` | 15:40 | 04:40 | Trader |
| `desk-review` | 16:10 | 05:10 | Reviewer |
| `desk-watch` | :15 and :45, 10:15–14:45 | 23:15–03:45 | Trader |
| `desk-watch-late` | 15:15 | 04:15 | Trader |
| `desk-scan` | 11:30, 13:30, 14:30 | 00:30, 02:30, 03:30 | Desk lead with scouts, Advisor, and trader |
| `desk-halfday-preclose` | 12:40 on 27 Nov | 01:40 on 28 Nov | Trader |
| `desk-halfday-review` | 13:10 on 27 Nov | 02:10 on 28 Nov | Reviewer |

On 26 November, Thanksgiving, the market is closed. On 27 November, the market closes early at 13:00 New York time, no new entries are allowed, and the book is flattened at 12:40 New York time.

The deployment script creates a cloud environment, a memory store, four skills, six agents, and all scheduled deployments. It no longer creates a concierge session.

**Section sources**
- [README.md:53-88](file://README.md#L53-L88)
- [setup.py:117-140](file://setup.py#L117-L140)
- [setup.py:201-250](file://setup.py#L201-L250)

## Architecture Overview

The architecture separates decision-making from risk enforcement:

- **AI decision-making**: Scouts propose ideas; the desk lead selects orders; the trader executes them; the reviewer audits results.
- **Deterministic risk enforcement**: The risk gate computes size and vetoes any order that violates documented limits.
- **State persistence**: The memory store holds risk state, positions, journal, lessons, and capability metadata across sessions.
- **Read-only dashboard**: A private Qoder Function serves verified user context and mirrors sessions and memory stores through the dashboard UI.
- **One-way notifications**: The desk communicates with the owner through Telegram messages; there is no bidirectional chat relay.

```mermaid
sequenceDiagram
    participant Owner as "Owner"
    participant Browser as "Qoder Site Dashboard"
    participant Functions as "Qoder Functions"
    participant Auth as "User Context Validator"
    participant Service as "Desk Service"
    participant Journal as "Trade Journal"
    participant Risk as "Risk Gate"
    participant Broker as "Moomoo Paper Account"
    
    Owner->>Browser: Open dashboard
    Browser->>Functions: GET /functions/v1/app?action=dashboard
    Functions->>Auth: Validate x-qoder-user-context
    Auth-->>Functions: Verified user or access_denied
    Functions->>Service: Fetch dashboard data
    Service->>Journal: Read decisions, fills, metrics
    Service->>Risk: Get desk mode and state
    Service->>Broker: Read positions if needed
    Service-->>Browser: JSON dashboard snapshot
```

**Diagram sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [web/dashboard.js:1-50](file://web/dashboard.js#L1-L50)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

The separation of duties is explicit: scouts and desk lead propose; the risk gate approves in code; only the trader places orders; the reviewer audits; the Advisor challenges shortlists; and human controls are manual commands executed through Qoder sessions.

**Section sources**
- [STRATEGY.md:49-75](file://STRATEGY.md#L49-L75)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Detailed Component Analysis

### Risk Gate Logic

The risk gate is the deterministic core of the desk. It is implemented as a Python script exposed through a skill and invoked by the trader and reviewer.

Key behaviors:

- Returns desk mode: NORMAL, REDUCED, HALT_DAY, PAUSED, or KILLED.
- Sizes positions from a fixed risk budget.
- Caps position size at 15% of equity.
- Limits open positions, positions per sector, and new entries per day.
- Enforces stop distance, minimum reward-to-risk, liquidity, price, and side checks.
- Halts new entries after daily loss or too many stop-outs.
- Reduces size when drawdown reaches the reduce threshold.
- Flattens everything when the kill switch triggers.
- Audits end-of-day fills against approvals.

```mermaid
flowchart TD
    Start(["Order arrives"]) --> Validate["Validate fields, side, price, and liquidity"]
    Validate --> Valid{"Valid?"}
    Valid -->|No| VetoInvalid["Veto with reason"]
    Valid -->|Yes| Size["Compute shares from fixed risk budget"]
    Size --> Cap["Apply position cap and sector/exposure limits"]
    Cap --> RegimeCheck{"Regime allows entry?"}
    RegimeCheck -->|No| VetoRegime["Veto due to regime or daily-entry limit"]
    RegimeCheck -->|Yes| DailyLimits["Check daily entries, stop-outs, daily loss, drawdown, pause, kill"]
    DailyLimits --> Allowed{"Allowed?"}
    Allowed -->|No| VetoLimit["Veto with binding limit"]
    Allowed -->|Yes| Approve["Approve with shares, entry_limit, stop, target"]
    VetoInvalid --> End(["Return vetoed"])
    VetoRegime --> End
    VetoLimit --> End
    Approve --> End
```

**Diagram sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [tests/test_scripts.py:20-167](file://tests/test_scripts.py#L20-L167)

The offline tests cover:

- Normal mode and basic approval.
- Position caps and sector limits.
- Reward-to-risk veto.
- Stop-distance veto.
- Minimum price veto.
- Liquidity veto.
- Daily new-entry limit.
- Sell-only exits.
- Daily-loss halt and stop-out count.
- Drawdown reduction.
- Kill switch and resume.
- Pause and resume.
- Fill audit breaches.
- Market calendar phases.
- Journal metrics and dashboard output.
- Telegram notification without credentials.

**Section sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [tests/test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)

### Morning Desk Workflow

The morning workflow begins with the `desk-morning` deployment.

```mermaid
sequenceDiagram
    participant Scheduler as "Qoder Scheduler"
    participant DeskLead as "Desk Lead"
    participant Calendar as "Market Calendar"
    participant Catalyst as "Catalyst Scout"
    participant Momentum as "Momentum Scout"
    participant Options as "Options Scout"
    participant Advisor as "Advisor"
    participant Trader as "Trader"
    participant Risk as "Risk Gate"
    
    Scheduler->>DeskLead: "Run the morning desk."
    DeskLead->>Calendar: Check trading day and phase
    Calendar-->>DeskLead: Open, half day, holiday, or closed
    DeskLead->>DeskLead: Set regime: risk_on, neutral, or risk_off
    DeskLead->>Catalyst: Generate gap-and-hold ideas
    DeskLead->>Momentum: Generate breakout ideas
    DeskLead->>Options: Generate options ideas
    DeskLead->>Advisor: Challenge shortlist with bear case
    DeskLead->>DeskLead: Pick up to three orders
    DeskLead->>Trader: EXECUTE orders.json regime=X
    Trader->>Risk: check portfolio and orders
    Risk-->>Trader: Approved and vetoed orders
    Trader->>Trader: Place approved orders
```

**Diagram sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [prompts/options-scout.md:1-35](file://prompts/options-scout.md#L1-L35)
- [setup.py:117-140](file://setup.py#L117-L140)

### Preflight Workflow

Preflight is a manual safety step before the first automated trading run. It places no orders and verifies that the agent can see the Moomoo tools, read the paper account, persist state across sessions, and send notifications.

```mermaid
sequenceDiagram
    participant Dev as "Developer"
    participant Qoder as "Qoder API"
    participant Trader as "Trader Session"
    participant Broker as "Moomoo MCP"
    participant Journal as "Trade Journal"
    participant Risk as "Risk Gate"
    participant Notify as "Telegram Notify"
    
    Dev->>Qoder: Create trader session with memory store
    Qoder-->>Dev: Session ID
    Dev->>Trader: Send PREFLIGHT
    Trader->>Broker: List tools, fetch account, fetch quote
    Trader->>Trader: Write capabilities.json
    Trader->>Trader: Write preflight marker
    Trader->>Risk: Get risk gate status
    Trader->>Journal: Log preflight equity snapshot
    Trader->>Notify: "Desk preflight complete"
    Notify-->>Dev: Telegram message
```

**Diagram sources**
- [README.md:89-128](file://README.md#L89-L128)
- [prompts/trader.md:49-77](file://prompts/trader.md#L49-L77)

### Private Dashboard Flow

The dashboard is a read-only web application hosted through Qoder Sites. It calls `/functions/v1/app?action=dashboard`, which is handled by a Qoder Function. The function rejects non-GET requests, returns 404 for unknown actions, validates the Qoder user context behind the platform’s Function ingress, checks site ownership, and then returns a serialized dashboard snapshot assembled from recent sessions, memory-store journals, schedules, and equity data.

```mermaid
sequenceDiagram
    participant Owner as "Owner"
    participant Browser as "Qoder Site"
    participant Gateway as "Qoder Functions Ingress"
    participant Handler as "handler.mjs"
    participant Auth as "auth.mjs"
    participant Service as "desk.mjs service"
    participant QCA as "QCA API"
    
    Owner->>Browser: Navigate to dashboard
    Browser->>Gateway: GET /functions/v1/app?action=dashboard
    Gateway->>Handler: Forward request
    Handler->>Auth: requireUser()
    Auth-->>Handler: Verified user context
    Handler->>Service: get()
    Service->>QCA: Fetch sessions, memories, schedules
    QCA-->>Service: Aggregated dashboard data
    Service-->>Handler: JSON snapshot
    Handler-->>Browser: 200 OK
```

**Diagram sources**
- [functions/index.ts:1-8](file://functions/index.ts#L1-L8)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [web/dashboard.js:1-50](file://web/dashboard.js#L1-L50)

**Section sources**
- [functions/index.ts:1-8](file://functions/index.ts#L1-L8)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [web/index.html:1-50](file://web/index.html#L1-L50)
- [web/dashboard.js:1-50](file://web/dashboard.js#L1-L50)

## Dependency Analysis

### Agent and Skill Dependencies

The setup script defines which agents receive which skills and built-in tools.

| Agent | Built-in Tools | Skills | May Trade |
|---|---|---|---:|
| `catalyst-scout` | Bash, Read, Write, WebSearch, WebFetch | trade-journal | No |
| `momentum-scout` | Bash, Read, Write | trade-journal | No |
| `options-scout` | Bash, Read, Write | trade-journal | No |
| `trader` | Bash, Read, Write | risk-gate, trade-journal, market-calendar, telegram-notify | Yes |
| `desk-lead` | Bash, Read, Write, WebSearch | trade-journal, market-calendar, telegram-notify | No |
| `reviewer` | Bash, Read, Write, DeliverArtifacts | risk-gate, trade-journal, market-calendar, telegram-notify | No |

The desk lead is configured as a coordinator with child agents (`catalyst-scout`, `momentum-scout`, `options-scout`, `trader`) and the built-in Advisor.

```mermaid
graph LR
    DeskLead["desk-lead"] --> Catalyst["catalyst-scout"]
    DeskLead --> Momentum["momentum-scout"]
    DeskLead --> Options["options-scout"]
    DeskLead --> Trader["trader"]
    DeskLead --> Advisor["Advisor"]
    Trader --> RiskGate["risk-gate"]
    Trader --> Journal["trade-journal"]
    Trader --> Calendar["market-calendar"]
    Trader --> Notify["telegram-notify"]
    Reviewer["reviewer"] --> RiskGate
    Reviewer --> Journal
    Reviewer --> Calendar
    Reviewer --> Notify
```

**Diagram sources**
- [setup.py:117-140](file://setup.py#L117-L140)

### External Integration Points

| Integration | Direction | Purpose |
|---|---:|---|
| Qoder Cloud Agents API | Outbound | Create environment, skills, agents, and deployments |
| Moomoo MCP | Outbound | Paper-market data, account info, positions, orders |
| Telegram Bot API | Outbound | One-way notifications |
| Qoder Functions | Outbound | Serve private dashboard data |
| Qoder Sites | Inbound | Host static dashboard client |
| Secret Manager | Outbound | Stores Telegram and Qoder secrets |

**Section sources**
- [setup.py:1-91](file://setup.py#L1-L91)
- [setup.py:117-140](file://setup.py#L117-L140)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)

## Performance Considerations

### Credit Budget

The project has a credit budget of 1,500 credits. The README estimates:

| Run | Rough Cost | Per Day |
|---|---:|---:|
| Morning desk | 60 to 120 | 1 |
| Midday | 10 to 25 | 1 |
| Pre-close | 10 to 25 | 1 |
| Review | 20 to 40 | 1 |

That totals roughly 100 to 210 credits per day. Over multiple days, especially at the top of the range, this can exceed the budget. If the morning run costs more than about 100 credits, the guidance is to pause `desk-midday` or set `MODEL_LEAD` to a cheaper model and update the deployment configuration.

These are estimates, not measurements. Real usage should be checked after night one.

### Script Complexity

The risk gate is designed as a deterministic script rather than an ML model. Its complexity is driven by input validation, portfolio scanning, and rule evaluation. The tests validate a representative set of scenarios, including normal approvals, capped sizes, sector limits, regime restrictions, daily limits, halts, drawdown behavior, kill/resume, and audit breaches.

### Communication Costs

The Telegram notify skill is designed to avoid failing a run when credentials are missing. Messages should be kept short and sent only when something meaningful happens. The shared desk rules also encourage economical tool use because credits are limited.

**Section sources**
- [README.md:130-152](file://README.md#L130-L152)
- [tests/test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)
- [prompts/_shared.md:20-26](file://prompts/_shared.md#L20-L26)

## Troubleshooting Guide

| Symptom | Likely Cause | What to Change |
|---|---|---|
| Session waits with `requires_action` | MCP tools default to ask | Configure explicit permission policies for Moomoo tools |
| Agent creation fails on `mcp_toolset` | Schema differs from current permission-policy documentation | Remove that entry in the toolset function and rerun |
| Second preflight does not see the marker file | Memory store is not a plain writable folder | Move state to the memory API or object storage |
| Scripts not found | Skills mount somewhere unexpected | Use the agent-reported path from `find` |
| Moomoo MCP is not a URL (local OpenD) | It cannot be attached as a remote MCP server | Follow the workshop connection method |
| No stop orders on the paper account | Broker limitation | Add extra runs at 11:30 and 14:30 New York time |
| Credits consumed faster than expected | Complex multi-turn agent runs or expensive model | Pause midday runs or lower `MODEL_LEAD` |
| Order tools still ask for approval | Tool lockdown was not applied after preflight | Export `MOOMOO_ORDER_TOOLS` and run `setup.py --update` |
| Dashboard shows “access denied” | Request came from outside the Qoder Sites domain or user context is invalid | Open the dashboard through the deployed Qoder Site, not a direct functions URL |
| Dashboard endpoint returns 404 | Wrong action query parameter | Use `?action=dashboard`; the handler accepts only that GET request |
| Dashboard returns `qca_unavailable` | QCA API is temporarily unavailable | Retry; the dashboard keeps the last saved snapshot when available |
| Cannot reply to Telegram bot | There is no bidirectional relay anymore | Use manual `risk_gate.py` commands from a Qoder session |

### Build Order Summary

1. **Set variables**: Qoder personal access token, Moomoo MCP URL and optional bearer token, Telegram bot token and chat ID.
2. **Create everything**: Dry-run first, then create environment, memory store, skills, agents, and deployments.
3. **Preflight**: Start a trader session with the memory store, send `PREFLIGHT`, verify Moomoo tools and paper account state, confirm persistence, and check Telegram notification.
4. **Lock down order tools**: Extract tool names from preflight output and restrict non-trader agents.
5. **First trading run**: Watch `desk-morning`, then inspect real credit usage.
6. **Open the dashboard**: Access the private Qoder Site to view the read-only portfolio overview, orders, agents, decisions, runs, and schedules.

**Section sources**
- [README.md:89-163](file://README.md#L89-L163)
- [prompts/trader.md:49-77](file://prompts/trader.md#L49-L77)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)

## Conclusion

This trading desk is a controlled experiment in multi-agent algorithmic trading. Its strength is not secrecy or complex machine learning; it is clear roles, deterministic risk enforcement, persistent state, and an audit trail. The AI agents explore markets and propose trades; the risk gate decides whether those trades survive the desk’s rules; the reviewer ensures that what happened matches what was approved.

For beginners, the most important concepts are:

- This is paper trading only.
- The desk proposes trades; deterministic code enforces risk.
- The market calendar determines whether a session should run.
- The risk gate can pause, reduce, halt, or kill trading based on losses.
- Notifications are one-way through Telegram; human controls are manual commands.
- The dashboard is a private, read-only view of recorded desk state.

For experienced developers, the implementation is small, testable, and centered around:

- Prompt-defined agent roles.
- A deterministic risk gate with comprehensive offline tests.
- Scheduled Qoder deployments aligned to US market hours.
- A private dashboard served by Qoder Functions with verified user context.
- Clear boundaries between proposal, execution, audit, and control.

The next step is to treat this as a running experiment: monitor credits, watch the first morning run, preserve the journal and dashboard, and let the reviewer surface whether the strategy needs adjustment or human review.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Prerequisite Knowledge

Users should be comfortable with:

- Basic algorithmic trading concepts: regime filtering, entries, exits, stops, risk-per-trade, reward-to-risk, drawdown, and position sizing.
- Financial markets terminology: US equities, ETFs, SPY, QQQ, VIX, liquidity, dollar volume, gaps, trends, sectors, earnings, and market sessions.
- Python scripting: reading environment variables, running subprocesses, JSON files, and HTTP requests.
- API integrations: authentication tokens, REST APIs, webhooks, and error handling.
- Cloud deployment concepts: container images, environment variables, secrets, services, schedulers, and logs.
- Qoder Cloud Agents concepts: agents, skills, environments, memory stores, deployments, sessions, and MCP servers.
- Qoder Sites and Functions concepts: static site hosting, private Function endpoints, and verified user context.

### Practical Examples

#### Environment Setup

Export the required variables for Qoder, Moomoo, and Telegram. Verify which model names your account supports and override `MODEL_LEAD` or `MODEL_WORKER` if necessary.

#### First Creation

Run `python3 setup.py --dry-run` to inspect payloads without creating resources. Then run `python3 setup.py` to create the environment, memory store, skills, agents, and deployments. Existing IDs are preserved through `ids.json`.

#### Preflight

Start a trader session with the memory store attached, send `PREFLIGHT`, and verify:

- Moomoo tools are listed.
- The paper account shows approximately US$100,000.
- State persists across sessions.
- A “Desk preflight complete” message arrives on Telegram.
- The session does not stop to ask for tool approval.

#### First Trading Run

Watch the `desk-morning` deployment. Confirm that the market calendar, regime, scouts, risk gate, and journal behave as expected. Inspect credits afterward and adjust models or schedules if consumption is too high.

#### Dashboard Access

Open the deployed Qoder Site to view the private dashboard. The page calls `/functions/v1/app?action=dashboard`, receives a verified user context from the platform, and displays portfolio overview, order records, agent desk, decision feed, run logs, and schedules. It does not allow placing orders or changing desk configuration.

**Section sources**
- [README.md:89-152](file://README.md#L89-L152)
- [setup.py:1-91](file://setup.py#L1-L91)
- [prompts/trader.md:49-77](file://prompts/trader.md#L49-L77)
- [web/dashboard.js:1-50](file://web/dashboard.js#L1-L50)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)