# System Architecture and Design Patterns

<cite>
**Referenced Files in This Document**
- [README.md](file://README.md)
- [STRATEGY.md](file://STRATEGY.md)
- [setup.py](file://setup.py)
- [functions/desk.mjs](file://functions/desk.mjs)
- [functions/cloud-agents.mjs](file://functions/cloud-agents.mjs)
- [functions/handler.mjs](file://functions/handler.mjs)
- [functions/auth.mjs](file://functions/auth.mjs)
- [web/index.html](file://web/index.html)
- [web/dashboard.js](file://web/dashboard.js)
- [tools/desk_report.py](file://tools/desk_report.py)
- [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/trade-journal/SKILL.md](file://skills/trade-journal/SKILL.md)
- [config/risk_limits.json](file://config/risk_limits.json)
- [skills/risk-gate/risk_limits.json](file://skills/risk-gate/risk_limits.json)
- [prompts/_shared.md](file://prompts/_shared.md)
- [prompts/desk-lead.md](file://prompts/desk-lead.md)
- [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md)
- [prompts/momentum-scout.md](file://prompts/momentum-scout.md)
- [prompts/reviewer.md](file://prompts/reviewer.md)
- [prompts/trader.md](file://prompts/trader.md)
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
This document explains the multi-agent paper-trading desk built for the Moomoo x Qoder AI Trading Agent Challenge. The system combines six agents, four reusable skills, scheduled cloud deployments, deterministic risk controls, and a read-only dashboard backed by Qoder Cloud Agents. Its main purpose is to propose trade ideas, challenge them through an advisor, size and approve orders deterministically, execute only approved trades, audit fills, and expose owner controls through human commands.

The design follows several well-known patterns:
- **Coordinator pattern**: `desk-lead` orchestrates scouts, the advisor, and the trader.
- **Pipeline pattern**: market data flows from scout agents into the advisor challenge and then into risk-gate validation before reaching the trader.
- **Guard pattern**: the `risk-gate` skill enforces position sizing, exposure limits, daily-loss halt, drawdown response, and kill switch in code rather than through model reasoning.
- **Observer pattern**: the reviewer observes portfolio state and journal data to reconcile, measure performance, and publish lessons and dashboards.
- **Command pattern**: owner commands such as `/pause`, `/resume`, `/kill`, `/flatten`, and `/close` are mapped to discrete operations on the risk gate and position state.

The system separates duties so that scouts propose trades, the risk gate sizes and approves them, the trader executes only approved orders, the reviewer audits fills, and the concierge provides owner-controlled human interventions. The operational interface has moved from a standalone Telegram relay to a Qoder Sites-backed static dashboard that reads a read-only projection of the desk from Qoder Cloud Agents.

**Section sources**
- [README.md:1-163](file://README.md#L1-L163)
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)

## Project Structure
The repository is organized by role and capability rather than by programming language alone:

| Area | Responsibility |
|---|---|
| `prompts/` | Per-agent system prompts defining roles, procedures, constraints, and separation of duties |
| `skills/` | Reusable Python scripts packaged as skills: market calendar, risk gate, trade journal; Telegram notification remains available as a skill but is no longer the primary deployment target |
| `config/risk_limits.json` | Human-editable copy of the strategy’s hard numerical limits |
| `setup.py` | Infrastructure script that creates environments, memory stores, skills, agents, deployments, permission policies, vaults, and sessions |
| `functions/` | Qoder Sites backend serving a read-only desk snapshot through a gateway-validated HTTP API |
| `web/` | Static dashboard pages consuming the desk service and rendering recorded broker state, agent runs, decisions, and schedules |
| `tools/` | Local reporting and mirroring utilities for offline analysis |
| `tests/` | Offline tests validating the deterministic risk gate, journal, market calendar, and related scripts |

```mermaid
graph TB
    A["Agent Prompts<br/>desk-lead, scouts, trader, reviewer, concierge"] --> B["Qoder Cloud Agents"]
    C["Skills<br/>market-calendar, risk-gate, trade-journal"] --> B
    D["Moomoo MCP Server"] --> E["Broker Tools"]
    F["Qoder Sites<br/>Static Web Frontend"] --> G["Desk Service<br/>functions/handler.mjs"]
    H["Qoder Gateway Context<br/>functions/auth.mjs"] --> G
    I["Desk Projection<br/>functions/desk.mjs"] --> J["Qoder Cloud Agents API"]
    K["Memory Store<br/>Journal Decisions + Equity"] --> I
    L["Cloud Agents Client<br/>functions/cloud-agents.mjs"] --> J
    M["Risk Limits<br/>JSON configuration"] --> N["Risk Gate Script"]

    B --> E
    B --> K
    G --> I
    I --> L
    N --> M
```

**Diagram sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [functions/cloud-agents.mjs:1-270](file://functions/cloud-agents.mjs#L1-L270)
- [setup.py:68-200](file://setup.py#L68-L200)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)

**Section sources**
- [README.md:1-60](file://README.md#L1-L60)
- [setup.py:1-67](file://setup.py#L1-L67)
- [tools/desk_report.py:1-60](file://tools/desk_report.py#L1-L60)

## Core Components
The system has five major functional layers plus the new read-only dashboard layer:

| Layer | Primary Artifact | Role |
|---|---|---|
| Orchestration layer | `desk-lead` agent prompt and coordinator deployment | Sets regime, delegates idea generation, challenges ideas with the advisor, selects up to three orders |
| Idea generation layer | `catalyst-scout` and `momentum-scout` agents | Propose gap-and-hold and trend-breakout ideas using market data and web information |
| Deterministic guard layer | `risk-gate` skill and `risk_limits.json` | Sizes positions, applies exposure and sector caps, halts new entries under drawdown or daily loss, and supports kill/pause/resume |
| Execution layer | `trader` agent and broker tools | Places, modifies, and cancels orders only from approved lists; manages stops, scaling, time exits, and pre-close flattening |
| Audit and control layer | `reviewer` agent, `concierge` agent, and trade journal | Reconciles fills, publishes metrics and dashboards, records decisions, and exposes human commands |
| Dashboard layer | `functions/` backend and `web/` frontend | Serves a sanitized, read-only desk snapshot without exposing broker write paths |

The shared rules in `_shared.md` enforce paper-only trading, long-only US stocks and ETFs, read-only access for non-execution agents, durable state under `$DESK_HOME`, and mandatory journaling.

**Section sources**
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)
- [prompts/desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [prompts/catalyst-scout.md:1-29](file://prompts/catalyst-scout.md#L1-L29)
- [prompts/momentum-scout.md:1-35](file://prompts/momentum-scout.md#L1-L35)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [prompts/trader.md:1-77](file://prompts/trader.md#L1-L77)
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)

## Architecture Overview
At runtime, the system composes two distinct execution paths: the live agent workflow and the read-only dashboard workflow.

### Live Agent Workflow
1. Market data enters through the Moomoo MCP server and broker tools.
2. `desk-lead` determines the market regime and delegates idea generation to the two scouts.
3. Scouts write structured idea files under the shared scratch directory.
4. `desk-lead` scores ideas, consults the Advisor, and writes an approved order list.
5. `trader` runs the deterministic risk gate against the portfolio, regime, and proposed orders.
6. Only orders accepted by the risk gate become executable.
7. Fills are logged by the trade journal and reconciled by the reviewer.
8. Owner commands are handled by the concierge and translated into deterministic state changes.

### Dashboard Data Flow
1. The static frontend at `web/index.html` loads the dashboard client in `web/dashboard.js`.
2. The client calls the same-origin function endpoint `/functions/v1/app?action=dashboard`.
3. `handler.mjs` rejects all non-GET requests and validates that the action parameter is `dashboard`.
4. `auth.mjs` extracts and verifies the Qoder Gateway user context header.
5. `desk.mjs` builds a read-only projection by scanning Qoder Cloud Agents sessions, events, child threads, agent metadata, deployments, and memory-store journal files.
6. The resulting JSON contract is returned to the browser without exposing secrets, raw tool arguments, or broker write endpoints.

```mermaid
sequenceDiagram
    participant Browser as "Dashboard Frontend"
    participant Handler as "functions/handler.mjs"
    participant Auth as "functions/auth.mjs"
    participant Desk as "functions/desk.mjs"
    participant CloudAgents as "Qoder Cloud Agents API"
    participant Memory as "Memory Store"
    participant Broker as "Moomoo MCP / Broker"

    Browser->>Handler: "GET ?action=dashboard"
    Handler->>Auth: "Validate Qoder Gateway context"
    Auth-->>Handler: "User context or error"
    Handler->>Desk: "get()"
    Desk->>CloudAgents: "List sessions, agents, deployments"
    Desk->>CloudAgents: "Read session and thread events"
    Desk->>Memory: "Scan journal decisions and equity"
    Desk->>Desk: "Summarize and sanitize"
    Desk-->>Handler: "Dashboard JSON"
    Handler-->>Browser: "application/json"
```

**Diagram sources**
- [web/dashboard.js:1-40](file://web/dashboard.js#L1-L40)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)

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
- Delegating execution to the trader and summarizing results.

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
    Execute --> Summarize["Send status update"]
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

**Section sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

### Observer Pattern: Reviewer
The reviewer operates after market close. It observes broker state, journal state, and risk gate approvals to produce reconciliation and performance reports.

Reviewer responsibilities:
- Skip if today was not a trading day or the review already exists.
- Fetch closing equity, positions, and executed trades.
- Reconcile broker fills with journal entries.
- Run the risk gate audit to detect unapproved fills.
- Compute metrics and write a daily review.
- Update lessons and flag strategy invalidation when appropriate.
- Generate and deliver an end-of-day summary.

```mermaid
flowchart TD
    Start(["After-close run"]) --> CheckDay["Check market calendar and existing review"]
    CheckDay -->|Skip| End(["Stop"])
    CheckDay -->|Continue| Fetch["Fetch account, positions, fills"]
    Fetch --> Reconcile["Reconcile broker fills with journal"]
    Reconcile --> Audit["Run risk gate audit"]
    Audit --> Metrics["Compute metrics"]
    Metrics --> Report["Write review.md and lessons.md"]
    Report --> Notify["Send end-of-day summary"]
```

**Diagram sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [skills/risk-gate/SKILL.md:15-43](file://skills/risk-gate/SKILL.md#L15-L43)

**Section sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [skills/trade-journal/SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

### Command Pattern: Owner Controls
Owner commands are mapped to discrete operations on the risk gate and position state. The original Telegram relay architecture is replaced by a read-only dashboard interface; owner actions continue to be issued through the concierge agent, while the dashboard displays outcomes and current state.

Supported command categories include:
- Status queries: desk mode, equity, returns, open positions.
- Position and performance views.
- Decision history and today’s plan.
- Lessons and strategy notes.
- Risk-gate controls: pause, resume, kill.
- Controlled exits: close a symbol or flatten positions.

```mermaid
sequenceDiagram
    participant Owner as "Owner"
    participant Concierge as "Concierge Session"
    participant RiskGate as "Risk Gate"
    participant Journal as "Trade Journal"
    participant Dashboard as "Dashboard Frontend"

    Owner->>Concierge: "Human command"
    Concierge->>RiskGate: "Pause/resume/kill/close/flatten"
    RiskGate-->>Concierge: "State change"
    Concierge-->>Journal: "Record decision"
    Dashboard->>DeskService: "Refresh snapshot"
    DeskService-->>Dashboard: "Updated state"
```

**Diagram sources**
- [prompts/reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

**Section sources**
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)

### Read-Only Dashboard Service
The dashboard is now served by Qoder Sites instead of a self-hosted Telegram relay. The backend is split into focused modules:

| Module | Responsibility |
|---|---|
| `functions/handler.mjs` | Request routing; accepts only GET requests with `action=dashboard`; returns standardized JSON responses |
| `functions/auth.mjs` | Reads and validates the Qoder Gateway `x-qoder-user-context` header without acting as a general-purpose JWT verifier |
| `functions/desk.mjs` | Builds the read-only desk projection from Qoder Cloud Agents sessions, events, agent metadata, deployments, and memory-store journal files |
| `functions/cloud-agents.mjs` | Provides a constrained HTTP client that permits only observed read-only resources and validates paths, methods, timeouts, and response size |

The handler enforces a strict interface: non-GET requests receive `read_only`, unknown routes receive `not_found`, authentication failures return `login_required` or `access_denied`, and unavailable services return `qca_unavailable`. The dashboard frontend expects this contract and renders connection states, stale-data warnings, and localized error messages accordingly.

```mermaid
flowchart TD
    Request["HTTP Request"] --> Route{"Method and action"}
    Route -->|Not GET| Reject["405 read_only"]
    Route -->|Unknown action| NotFound["404 not_found"]
    Route -->|dashboard| Auth["Require Qoder user context"]
    Auth -->|Missing or expired| LoginRequired["401 login_required"]
    Auth -->|Wrong site_id| AccessDenied["403 access_denied"]
    Auth -->|Valid| Service["desk.get()"]
    Service --> Success["200 dashboard JSON"]
    Service --> Down["503 qca_unavailable"]
```

**Diagram sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)

**Section sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)

### Desk Snapshot Assembly
The desk service constructs a single dashboard object from multiple asynchronous sources:

1. It scans Qoder Cloud Agents sessions for the configured agents and retrieves their latest events.
2. It follows delegated child threads and deduplicates events by ID.
3. It parses verified broker tool results for the contest account (`5829751`) and collects cash, position, and order snapshots.
4. It aggregates agent metadata and deployment schedules.
5. It reads relevant memory-store journal entries filtered by path patterns.
6. It computes observed drawdown relative to recorded equity and a $100,000 benchmark.
7. It sanitizes secrets, redacts credentials, truncates oversized content, and keeps logs bounded.
8. It caches the result and serves the previous snapshot when refresh fails.

```mermaid
flowchart TD
    Seed["Seed data"] --> Sessions["Scan sessions and events"]
    Sessions --> Threads["Follow delegated child threads"]
    Threads --> Broker["Parse verified broker responses"]
    Broker --> Agents["Load agent metadata"]
    Agents --> Deployments["Load deployment schedules"]
    Deployments --> Memory["Read journal decisions and equity"]
    Memory --> Assemble["assemble() dashboard object"]
    Assemble --> Sanitize["Sanitize secrets and truncate"]
    Sanitize --> Cache["Cache and serve snapshot"]
```

**Diagram sources**
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)

**Section sources**
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)

### Security Model for the Dashboard
The dashboard avoids exposing broker write capabilities or raw agent internals:

- The Cloud Agents client restricts allowed paths to agents, sessions, deployments, and memory stores, and rejects POST bodies, query parameters, and unexpected methods.
- The dashboard endpoint itself accepts only GET requests.
- Secrets are stripped from summaries, tool names, log text, and broker-related fields.
- Raw tool arguments and model reasoning are excluded from browser-visible logs.
- The memory-store scan is limited to known journal file patterns.
- The handler validates the Qoder Gateway user context header and compares `site_id` to the expected site.
- The dashboard frontend performs strict schema validation before rendering financial values.

**Section sources**
- [functions/cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)
- [functions/desk.mjs:1-120](file://functions/desk.mjs#L1-L120)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [web/dashboard.js:201-320](file://web/dashboard.js#L201-L320)

## Dependency Analysis
The following diagram shows how agents, skills, infrastructure, and the new dashboard service interact:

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

    subgraph "Qoder Sites Backend"
        H["handler.mjs"]
        A["auth.mjs"]
        D["desk.mjs"]
        CA["cloud-agents.mjs"]
    end

    subgraph "Frontend"
        HTML["index.html"]
        JS["dashboard.js"]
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
    HTML --> JS
    JS --> H
    H --> A
    H --> D
    D --> CA
    CA --> QODER
```

**Diagram sources**
- [setup.py:68-200](file://setup.py#L68-L200)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [functions/cloud-agents.mjs:1-270](file://functions/cloud-agents.mjs#L1-L270)
- [web/index.html:1-92](file://web/index.html#L1-L92)
- [web/dashboard.js:1-40](file://web/dashboard.js#L1-L40)

**Section sources**
- [setup.py:68-200](file://setup.py#L68-L200)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Performance Considerations
- **Credit budget**: The morning run involves multiple agent threads and the advisor, while midday, pre-close, and review runs have smaller costs. The README estimates a daily cost range and recommends lowering model choices if costs exceed expectations.
- **Scheduled runs**: Four regular New York-time schedules plus optional half-day runs keep execution predictable without continuous polling.
- **Script reuse**: Skills use standard-library Python where possible and avoid heavy dependencies inside agent-run scripts.
- **Pagination limits**: The dashboard service scans sessions, events, child threads, agent configurations, deployments, and memory-store memories with bounded page counts.
- **Scratch vs durable state**: Shared scratch space is session-local, while durable desk state lives under `$DESK_HOME` in the memory store.
- **Observability**: Every decision, veto, fill, exit, and human intervention should be logged so judges and operators can reconstruct what happened.
- **Dashboard caching**: The desk service caches the last successful snapshot and retries refreshes with rate limiting, returning a stale snapshot when the QCA refresh fails.
- **Local mirror**: `tools/desk_report.py` rebuilds offline reports from a local mirror of sessions and journal data for analysis without calling live APIs.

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
| Strategy invalidation triggers unexpectedly | Negative average result after enough closed trades | Review reviewer output and update lessons; do not edit risk limits manually |
| Dashboard returns `read_only` | Non-GET request reached the function | Call only GET `/functions/v1/app?action=dashboard` |
| Dashboard returns `not_found` | Unknown action parameter | Use exactly `action=dashboard` |
| Dashboard returns `login_required` | Missing or malformed Qoder user context | Load the dashboard through Qoder Sites; do not bypass the platform ingress |
| Dashboard returns `access_denied` | Wrong `site_id` | Confirm the deployed site configuration matches the expected site |
| Dashboard returns `qca_unavailable` | Qoder Cloud Agents refresh failed | Retry later; the last successful snapshot may still be displayed |
| Dashboard shows stale data | QCA fetch timestamp is older than expected | Refresh the page or wait for the next scheduled refresh |
| Order coverage note appears | Orders combine recorded history queries with possible date or market filters | Treat the table as evidence, not a complete live order book |

Security-related troubleshooting:
- Ensure `QODER_PAT`, Telegram tokens, and Qoder secrets are stored in cloud secret managers, not hardcoded.
- Restrict Telegram relay to the owner’s chat ID.
- Lock down order-changing tools to `always_deny` for non-execution agents and `always_allow` only for trader and concierge exits.
- Never log credentials, tokens, or live-account details.
- Do not expose the Cloud Agents client directly as a public proxy; the dashboard function is the only trusted caller.

**Section sources**
- [README.md:80-163](file://README.md#L80-L163)
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)

## Conclusion
This architecture uses established patterns to separate idea generation, challenge, sizing, execution, auditing, and human control, while moving the operator interface from a standalone Telegram relay to a secure read-only dashboard. The coordinator agent directs work, the pipeline moves ideas through increasingly strict checks, the deterministic risk gate acts as the single source of truth for risk enforcement, the reviewer observes outcomes, and the dashboard service presents verified observations without exposing broker write paths. Separation of duties, durable state, explicit permission policies, comprehensive logging, and a constrained dashboard API make the system auditable even though the agents themselves follow prompts rather than implementing every business rule directly.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Infrastructure Requirements
| Requirement | Purpose |
|---|---|
| Qoder Cloud Agents platform | Hosts agents, skills, memory store, deployments, and coordinator relationships |
| Moomoo MCP integration | Provides broker tools for quotes, bars, account info, positions, and order management |
| Qoder Sites | Deploys the static dashboard and the functions backend behind gateway-verified ingress |
| Firestore | Stores queued Telegram messages and relay cursor state for legacy workflows |
| Memory Store | Persists desk state across agent sessions and holds journal decisions and equity |
| Environment variables and vaults | Carry tokens, session IDs, webhook secrets, and MCP bearer credentials |

**Section sources**
- [setup.py:1-67](file://setup.py#L1-L67)
- [setup.py:117-200](file://setup.py#L117-L200)

### Functions Directory Layout
| File | Role |
|---|---|
| `functions/handler.mjs` | Entry point; validates HTTP method, action parameter, and Qoder user context |
| `functions/auth.mjs` | Extracts and validates the base64-encoded Gateway user context header |
| `functions/desk.mjs` | Builds the read-only desk snapshot from sessions, events, memory store, agents, and schedules |
| `functions/cloud-agents.mjs` | Constrained client for Qoder Cloud Agents REST and stream endpoints |

**Section sources**
- [functions/handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [functions/auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [functions/desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [functions/cloud-agents.mjs:1-270](file://functions/cloud-agents.mjs#L1-L270)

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

### Separation of Duties Summary
- Scouts and desk lead propose trades; they cannot place orders.
- The risk gate computes position size and enforces limits in code.
- Only the trader places orders from approved plans.
- The reviewer audits fills against approvals.
- The advisor argues the bear case before orders are finalized.
- The concierge handles human controls but never opens new positions.
- The dashboard reads recorded broker state and agent logs; it does not place orders or modify risk state.

**Section sources**
- [STRATEGY.md:41-75](file://STRATEGY.md#L41-L75)
- [prompts/_shared.md:1-26](file://prompts/_shared.md#L1-L26)