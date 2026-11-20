# System Architecture and Design Patterns

<cite>
**Referenced Files in This Document**
- [README.md](file://README.md)
- [STRATEGY.md](file://STRATEGY.md)
- [setup.py](file://setup.py)
- [relay/README.md](file://relay/README.md)
- [relay/main.py](file://relay/main.py)
- [relay/Dockerfile](file://relay/Dockerfile)
- [relay/test_relay.py](file://relay/test_relay.py)
- [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/telegram-notify/SKILL.md](file://skills/telegram-notify/SKILL.md)
- [skills/trade-journal/SKILL.md](file://skills/trade-journal/SKILL.md)
- [config/risk_limits.json](file://config/risk_limits.json)
- [skills/risk-gate/risk_limits.json](file://skills/risk-gate/risk_limits.json)
- [prompts/_shared.md](file://prompts/_shared.md)
- [prompts/desk-lead.md](file://prompts/desk-lead.md)
- [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md)
- [prompts/momentum-scout.md](file://prompts/momentum-scout.md)
- [prompts/reviewer.md](file://prompts/reviewer.md)
- [prompts/trader.md](file://prompts/trader.md)
- [prompts/concierge.md](file://prompts/concierge.md)
- [tests/test_scripts.py](file://tests/test_scripts.py)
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
This document explains the multi-agent paper-trading desk built for the Moomoo x Qoder AI Trading Agent Challenge. The system combines six agents, four reusable skills, scheduled cloud deployments, and a deterministic risk gate. Its main purpose is to propose trade ideas, challenge them through an advisor, size and approve orders deterministically, execute only approved trades, audit fills, and expose human controls through Telegram.

The design follows several well-known patterns:
- **Coordinator pattern**: `desk-lead` orchestrates scouts, the advisor, and the trader.
- **Pipeline pattern**: market data flows from scout agents into the advisor challenge and then into risk-gate validation before reaching the trader.
- **Guard pattern**: the `risk-gate` skill enforces position sizing, exposure limits, daily-loss halt, drawdown response, and kill switch in code rather than through model reasoning.
- **Observer pattern**: the reviewer observes portfolio state and journal data to reconcile, measure performance, and publish lessons and dashboards.
- **Command pattern**: Telegram commands such as `/pause`, `/resume`, `/kill`, `/flatten`, and `/close` are mapped to discrete operations on the risk gate and position state.

The system separates duties so that scouts propose trades, the risk gate sizes and approves them, the trader executes only approved orders, the reviewer audits fills, and the concierge provides owner-controlled human interventions.

**Section sources**
- [README.md:1-163](file://README.md#L1-L163)
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)

## Project Structure
The repository is organized by role and capability rather than by programming language alone:

| Area | Responsibility |
|---|---|
| `prompts/` | Per-agent system prompts defining roles, procedures, constraints, and separation of duties |
| `skills/` | Reusable Python scripts packaged as skills: market calendar, risk gate, Telegram notifications, trade journal |
| `config/risk_limits.json` | Human-editable copy of the strategy’s hard numerical limits |
| `setup.py` | Infrastructure script that creates environments, memory stores, skills, agents, deployments, permission policies, vaults, and sessions |
| `relay/` | Google Cloud Run service relaying Telegram messages to the Qoder concierge session and forwarding agent replies back |
| `tests/test_scripts.py` | Offline tests validating the deterministic risk gate, journal, market calendar, and notification behavior |

```mermaid
graph TB
    A["Agent Prompts<br/>desk-lead, scouts, trader, reviewer, concierge"] --> B["Qoder Cloud Agents"]
    C["Skills<br/>market-calendar, risk-gate, telegram-notify, trade-journal"] --> B
    D["Moomoo MCP Server"] --> E["Broker Tools"]
    F["Telegram Relay<br/>Cloud Run"] --> G["Concierge Session"]
    H["Google Cloud Firestore"] --> F
    I["Qoder Memory Store"] --> J["Desk State<br/>risk state, positions, journal, reviews"]
    K["Risk Limits<br/>JSON configuration"] --> L["Risk Gate Script"]

    B --> E
    B --> I
    F --> G
    F --> H
    L --> K
```

**Diagram sources**
- [setup.py:68-115](file://setup.py#L68-L115)
- [setup.py:117-200](file://setup.py#L117-L200)
- [relay/main.py:1-60](file://relay/main.py#L1-L60)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [README.md:1-60](file://README.md#L1-L60)
- [setup.py:1-67](file://setup.py#L1-L67)
- [relay/README.md:1-116](file://relay/README.md#L1-L116)

## Core Components
The system has five major functional layers:

| Layer | Primary Artifact | Role |
|---|---|---|
| Orchestration layer | `desk-lead` agent prompt and coordinator deployment | Sets regime, delegates idea generation, challenges ideas with the advisor, selects up to three orders |
| Idea generation layer | `catalyst-scout` and `momentum-scout` agents | Propose gap-and-hold and trend-breakout ideas using market data and web information |
| Deterministic guard layer | `risk-gate` skill and `risk_limits.json` | Sizes positions, applies exposure and sector caps, halts new entries under drawdown or daily loss, and supports kill/pause/resume |
| Execution layer | `trader` agent and broker tools | Places, modifies, and cancels orders only from approved lists; manages stops, scaling, time exits, and pre-close flattening |
| Audit and control layer | `reviewer` agent, `concierge` agent, Telegram relay, and trade journal | Reconciles fills, publishes metrics and dashboards, records decisions, and exposes human commands |

The shared rules in `_shared.md` enforce paper-only trading, long-only US stocks and ETFs, read-only access for non-execution agents, durable state under `$DESK_HOME`, and mandatory journaling.

**Section sources**
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

## Architecture Overview
At runtime, the system composes multiple execution paths:

1. Market data enters through the Moomoo MCP server and broker tools.
2. `desk-lead` determines the market regime and delegates idea generation to the two scouts.
3. Scouts write structured idea files under the shared scratch directory.
4. `desk-lead` scores ideas, consults the Advisor, and writes an approved order list.
5. `trader` runs the deterministic risk gate against the portfolio, regime, and proposed orders.
6. Only orders accepted by the risk gate become executable.
7. Fills are logged by the trade journal and reconciled by the reviewer.
8. The Telegram relay carries human commands to the concierge and returns plain-text agent replies.

```mermaid
sequenceDiagram
    participant Market as "Market Data"
    participant DeskLead as "desk-lead Agent"
    participant ScoutA as "catalyst-scout"
    participant ScoutB as "momentum-scout"
    participant Advisor as "Advisor"
    participant Trader as "trader Agent"
    participant RiskGate as "risk-gate Skill"
    participant Journal as "trade-journal Skill"
    participant Telegram as "Telegram Relay"
    participant Broker as "Moomoo MCP / Broker"

    Market->>DeskLead: "Regime indicators"
    DeskLead->>ScoutA: "Generate gap_hold ideas"
    DeskLead->>ScoutB: "Generate trend_breakout ideas"
    ScoutA-->>DeskLead: "Idea file"
    ScoutB-->>DeskLead: "Idea file"
    DeskLead->>Advisor: "Challenge shortlist"
    Advisor-->>DeskLead: "Bear case"
    DeskLead->>Trader: "Approved orders"
    Trader->>RiskGate: "check portfolio + orders"
    RiskGate-->>Trader: "approved or vetoed"
    Trader->>Broker: "Place limit orders"
    Broker-->>Trader: "Fills and status"
    Trader->>Journal: "Log fills and decisions"
    Telegram->>Trader: "Human commands"
    Trader-->>Telegram: "Status updates"
```

**Diagram sources**
- [prompts/desk-lead.md:24-62](file://prompts/desk-lead.md#L24-L62)
- [prompts/catalyst-scout.md:5-29](file://prompts/catalyst-scout.md#L5-L29)
- [prompts/momentum-scout.md:5-35](file://prompts/momentum-scout.md#L5-L35)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [README.md:12-60](file://README.md#L12-L60)
- [STRATEGY.md:1-40](file://STRATEGY.md#L1-L40)

## Detailed Component Analysis

### Coordinator Pattern: Desk Lead
The desk lead is the top-level coordinator. It does not place orders. Its responsibilities include:
- Checking whether today is a valid trading day and whether it is the last competition session.
- Reading past lessons and review notes.
- Computing the regime from SPY, QQQ, VIX, and economic events.
- Delegating parallel idea generation to catalyst and momentum scouts.
- Scoring ideas and consulting the advisor for bear cases.
- Selecting at most three orders depending on regime.
- Delegating execution to the trader and summarizing results through Telegram.

```mermaid
flowchart TD
    Start(["Morning run"]) --> Calendar["Run market calendar"]
    Calendar --> ValidDay{"Trading day and open?"}
    ValidDay -->|No| StopEarly["Log skip and stop"]
    ValidDay -->|Yes| Regime["Compute regime from indices and volatility"]
    Regime --> Delegation["Delegate scouts in parallel"]
    Delegation --> Score["Score ideas and drop weak ones"]
    Score --> Challenge["Consult advisor for bear case"]
    Challenge --> Select["Select up to three orders"]
    Select --> Execute["Delegate trader EXECUTE"]
    Execute --> Summarize["Send Telegram summary"]
```

**Diagram sources**
- [prompts/desk-lead.md:24-62](file://prompts/desk-lead.md#L24-L62)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)

**Section sources**
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)

### Pipeline Pattern: Scouts to Advisor to Trader
The idea pipeline separates discovery from approval:
- `catalyst-scout` searches for fresh named catalysts and validates gap-and-hold setups.
- `momentum-scout` identifies trend breakouts in the strongest sectors.
- Both scouts write structured JSON idea files with entry, stop, target, sector, thesis, invalidation, and liquidity checks.
- The desk lead consolidates ideas, scores them, and sends the shortlist to the advisor.
- After the advisor challenge, the desk lead writes the final order list for the trader.

```mermaid
flowchart TD
    Catalyst["catalyst-scout"] --> IdeasA["ideas_catalyst.json"]
    Momentum["momentum-scout"] --> IdeasB["ideas_momentum.json"]
    IdeasA --> DeskLead["desk-lead scoring and selection"]
    IdeasB --> DeskLead
    DeskLead --> Advisor["Advisor bear-case challenge"]
    Advisor --> Orders["orders.json"]
    Orders --> Trader["trader EXECUTE"]
```

**Diagram sources**
- [prompts/catalyst-scout.md:5-29](file://prompts/catalyst-scout.md#L5-L29)
- [prompts/momentum-scout.md:5-35](file://prompts/momentum-scout.md#L5-L35)
- [prompts/desk-lead.md:40-62](file://prompts/desk-lead.md#L40-L62)
- [prompts/trader.md:47-77](file://prompts/trader.md#L47-L77)

**Section sources**
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [prompts/desk-lead.md:35-62](file://prompts/desk-lead.md#L35-L62)

### Guard Pattern: Deterministic Risk Gate
The risk gate is the central safety boundary. All position sizing and risk decisions are implemented in its script and configuration, not inferred by the model.

Key behaviors validated by tests:
- Fresh state starts in NORMAL mode.
- Position size is based on fixed risk per trade but capped by maximum position percentage.
- Sector exposure limits reject additional positions when the sector limit is reached.
- Gross exposure depends on regime: risk_on allows higher exposure, neutral reduces it, and risk_off blocks new entries.
- Daily new-entry limits prevent more than the configured number of new positions per day.
- Stop distance, minimum price, minimum reward-to-risk, and liquidity filters veto invalid orders.
- Daily loss halt stops new entries after the configured drawdown threshold.
- Drawdown from peak can reduce size automatically.
- Kill switch flattens and requires explicit human resume.
- Audit rejects any fill not covered by an approved plan.

```mermaid
flowchart TD
    Input["Portfolio + Proposed Orders + Regime"] --> Size["Compute fixed risk per trade"]
    Size --> CapCheck{"Position cap exceeded?"}
    CapCheck -->|Yes| Cap["Cap shares by max position percentage"]
    CapCheck -->|No| KeepShares["Keep risk-sized shares"]
    Cap --> Sector["Apply sector limit"]
    KeepShares --> Sector
    Sector --> Exposure["Apply regime gross exposure limit"]
    Exposure --> DailyLimit["Check daily new-entry limit"]
    DailyLimit --> Validity["Validate price, stop distance, reward-to-risk, liquidity"]
    Validity --> Decision{"All checks pass?"}
    Decision -->|Yes| Approved["Return approved order with binding limit"]
    Decision -->|No| Vetoed["Return vetoed order with reason"]
```

**Diagram sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [skills/risk-gate/risk_limits.json:1-22](file://skills/risk-gate/risk_limits.json#L1-L22)
- [tests/test_scripts.py:24-167](file://tests/test_scripts.py#L24-L167)

**Section sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [tests/test_scripts.py:24-167](file://tests/test_scripts.py#L24-L167)

### Observer Pattern: Reviewer
The reviewer operates after market close. It observes broker state, journal state, and risk gate approvals to produce reconciliation and performance reports.

Reviewer responsibilities:
- Skip if today was not a trading day or the review already exists.
- Fetch closing equity, positions, and executed trades.
- Reconcile broker fills with journal entries.
- Run the risk gate audit to detect unapproved fills.
- Compute metrics and write a daily review.
- Update lessons and flag strategy invalidation when appropriate.
- Generate and deliver an HTML dashboard.
- Send one end-of-day Telegram summary.

```mermaid
flowchart TD
    Start(["After-close run"]) --> CheckDay["Check market calendar and existing review"]
    CheckDay -->|Skip| End(["Stop"])
    CheckDay -->|Continue| Fetch["Fetch account, positions, fills"]
    Fetch --> Reconcile["Reconcile broker fills with journal"]
    Reconcile --> Audit["Run risk gate audit"]
    Audit --> Metrics["Compute metrics"]
    Metrics --> Report["Write review.md and lessons.md"]
    Report --> Dashboard["Generate dashboard.html"]
    Dashboard --> Notify["Send Telegram summary"]
```

**Diagram sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/risk-gate/SKILL.md:15-43](file://skills/risk-gate/SKILL.md#L15-L43)

**Section sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

### Command Pattern: Telegram Interface
The Telegram interface maps user text to discrete commands handled by the concierge agent. The relay itself is a thin pipe: it authenticates Telegram webhooks, forwards allowed messages to the concierge session, queues busy messages in Firestore, and fetches agent replies on idle.

Supported commands include:
- `/status`: desk mode, equity, returns, open positions.
- `/positions`: detailed position view.
- `/pnl`: performance metrics.
- `/why SYMBOL`: decision history for a symbol.
- `/plan`: today’s regime and orders.
- `/lessons`: current lessons.
- `/pause`, `/resume`, `/kill`: human controls over the risk gate.
- `/close SYMBOL confirm`, `/flatten confirm`: controlled exits.

```mermaid
sequenceDiagram
    participant Owner as "Owner"
    participant Telegram as "Telegram Bot"
    participant Relay as "Cloud Run Relay"
    participant Qoder as "Qoder API"
    participant Concierge as "Concierge Session"
    participant RiskGate as "Risk Gate"

    Owner->>Telegram: "Message"
    Telegram->>Relay: "Webhook"
    Relay->>Qoder: "POST user.message"
    Qoder->>Concierge: "Invoke command"
    Concierge->>RiskGate: "Pause/resume/kill/close/flatten"
    RiskGate-->>Concierge: "State change"
    Concierge-->>Qoder: "Plain-text reply"
    Qoder-->>Relay: "session.status_idled"
    Relay->>Telegram: "Forward message"
```

**Diagram sources**
- [relay/main.py:1-200](file://relay/main.py#L1-L200)
- [relay/test_relay.py:1-215](file://relay/test_relay.py#L1-L215)
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

**Section sources**
- [relay/README.md:1-116](file://relay/README.md#L1-L116)
- [relay/main.py:1-200](file://relay/main.py#L1-L200)
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

## Dependency Analysis
The following diagram shows how agents, skills, infrastructure, and configuration interact:

```mermaid
graph LR
    subgraph "Agents"
        DL["desk-lead"]
        CS["catalyst-scout"]
        MS["momentum-scout"]
        TR["trader"]
        RV["reviewer"]
        CC["concierge"]
    end

    subgraph "Skills"
        RC["risk-gate"]
        TJ["trade-journal"]
        MC["market-calendar"]
        TN["telegram-notify"]
    end

    subgraph "Infrastructure"
        QODER["Qoder Cloud Agents"]
        MEMORY["Memory Store"]
        MCM["Moomoo MCP"]
        FIRESTORE["Firestore"]
        TELEGRAM["Telegram"]
        RUN["Cloud Run"]
    end

    subgraph "Configuration"
        RL["risk_limits.json"]
        SHARED["_shared.md"]
    end

    DL --> CS
    DL --> MS
    DL --> TR
    DL -->|"coordinator"| QODER
    TR --> RC
    TR --> TJ
    TR --> MC
    TR --> TN
    RV --> RC
    RV --> TJ
    RV --> MC
    RV --> TN
    CC --> RC
    CC --> TJ
    CC --> MC
    CC --> TN
    QODER --> MEMORY
    QODER --> MCM
    CC --> TELEGRAM
    TELEGRAM --> RUN
    RUN --> FIRESTORE
    RC --> RL
    DL --> SHARED
    CS --> SHARED
    MS --> SHARED
    TR --> SHARED
    RV --> SHARED
    CC --> SHARED
```

**Diagram sources**
- [setup.py:68-115](file://setup.py#L68-L115)
- [setup.py:117-200](file://setup.py#L117-L200)
- [relay/main.py:1-60](file://relay/main.py#L1-L60)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [setup.py:68-200](file://setup.py#L68-L200)
- [relay/README.md:1-116](file://relay/README.md#L1-L116)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Performance Considerations
- **Credit budget**: The morning run involves multiple agent threads and the advisor, while midday, pre-close, and review runs have smaller costs. The README estimates a daily cost range and recommends lowering model choices if costs exceed expectations.
- **Scheduled runs**: Four regular New York-time schedules plus optional half-day runs keep execution predictable without continuous polling.
- **Script reuse**: Skills use standard-library Python where possible and avoid heavy dependencies inside agent-run scripts.
- **Pagination limits**: The relay fetches up to 20 pages of 100 events to bound outbound Telegram traffic.
- **Scratch vs durable state**: Shared scratch space is session-local, while durable desk state lives under `$DESK_HOME` in the memory store.
- **Observability**: Every decision, veto, fill, exit, and human intervention should be logged so judges and operators can reconstruct what happened.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common operational issues and their documented causes or remedies include:

| Symptom | Likely Cause | Recommended Action |
|---|---|---|
| Session waits with `requires_action` | MCP tools default to ask mode | Set explicit tool permission policies through the setup script after preflight |
| Agent creation fails on `mcp_toolset` | Toolset schema differs from documentation | Remove the problematic entry and rerun setup |
| Second preflight does not see marker file | Memory store path is not writable across sessions | Move state to the memory API or object storage as required by the environment |
| Scripts not found | Skill mount path differs from assumption | Locate scripts dynamically and check the agent-reported path |
| Moomoo MCP is not a remote URL | Local OpenD cannot attach as a remote MCP server | Use the workshop’s connection method |
| No stop orders on paper account | Broker limitation | Enforce stops only at each scheduled run |
| Telegram webhook rejected | Wrong secret token | Verify `TELEGRAM_WEBHOOK_SECRET` and Telegram bot settings |
| Qoder webhook rejected | Bad signature or stale timestamp | Check signing secret, timestamp tolerance, and delivery logs |
| Busy session drops user message | HTTP 409 from Qoder | Queue the message in Firestore and send later on idle |
| Strategy invalidation triggers unexpectedly | Negative average result after enough closed trades | Review reviewer output and update lessons; do not edit risk limits manually |

Security-related troubleshooting:
- Ensure `QODER_PAT`, Telegram tokens, and Qoder secrets are stored in cloud secret managers, not hardcoded.
- Restrict Telegram relay to the owner’s chat ID.
- Lock down order-changing tools to `always_deny` for non-execution agents and `always_allow` only for trader and concierge exits.
- Never log credentials, tokens, or live-account details.

**Section sources**
- [README.md:80-163](file://README.md#L80-L163)
- [relay/README.md:24-116](file://relay/README.md#L24-L116)
- [relay/main.py:140-200](file://relay/main.py#L140-L200)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Conclusion
This architecture uses established patterns to separate idea generation, challenge, sizing, execution, auditing, and human control. The coordinator agent directs work, the pipeline moves ideas through increasingly strict checks, the deterministic risk gate acts as the single source of truth for risk enforcement, the reviewer observes outcomes, and the Telegram relay implements commands safely. Separation of duties, durable state, explicit permission policies, and comprehensive logging make the system auditable even though the agents themselves follow prompts rather than implementing every business rule directly.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Infrastructure Requirements
| Requirement | Purpose |
|---|---|
| Qoder Cloud Agents platform | Hosts agents, skills, memory store, deployments, and coordinator relationships |
| Moomoo MCP integration | Provides broker tools for quotes, bars, account info, positions, and order management |
| Google Cloud Run | Deploys the Telegram relay as a stateless HTTP service |
| Firestore | Stores queued Telegram messages and relay cursor state |
| Memory Store | Persists desk state across agent sessions |
| Environment variables and vaults | Carry tokens, session IDs, webhook secrets, and MCP bearer credentials |

**Section sources**
- [setup.py:1-67](file://setup.py#L1-L67)
- [setup.py:117-200](file://setup.py#L117-L200)
- [relay/README.md:24-116](file://relay/README.md#L24-L116)

### Environment Variables
| Variable | Required | Meaning |
|---|---:|---|
| `QODER_PAT` | Yes for setup | Personal access token for Qoder API |
| `MOOMOO_MCP_URL` | Optional during setup, critical for trading | URL of the Moomoo MCP server |
| `MOOMOO_MCP_TOKEN` | Optional | Bearer credential for the MCP server, stored in a Qoder vault |
| `MOOMOO_TOOLS` | Optional after preflight | Comma-separated list of all Moomoo tool names |
| `MOOMOO_ORDER_TOOLS` | Optional after preflight | Comma-separated list of order-changing tools |
| `TELEGRAM_BOT_TOKEN` | Optional | Telegram bot token used by skills and relay |
| `TELEGRAM_CHAT_ID` | Optional | Owner’s Telegram chat ID |
| `TELEGRAM_WEBHOOK_SECRET` | For relay | Secret token for Telegram webhook verification |
| `QODER_ACCESS_TOKEN` | For relay | Qoder personal access token for the relay |
| `QODER_SESSION_ID` | For relay | Concierge session identifier |
| `QODER_WEBHOOK_SECRET` | For relay | Qoder webhook signing secret |
| `MODEL_LEAD` | Optional | Model name for lead agents |
| `MODEL_WORKER` | Optional | Model name for worker agents |

**Section sources**
- [setup.py:1-67](file://setup.py#L1-L67)
- [relay/README.md:24-70](file://relay/README.md#L24-L70)

### Separation of Duties Summary
- Scouts and desk lead propose trades; they cannot place orders.
- The risk gate computes position size and enforces limits in code.
- Only the trader places orders from approved plans.
- The reviewer audits fills against approvals.
- The advisor argues the bear case before orders are finalized.
- The concierge handles human controls but never opens new positions.

**Section sources**
- [STRATEGY.md:41-75](file://STRATEGY.md#L41-L75)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)