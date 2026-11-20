# Architecture Diagrams

<cite>
**Referenced Files in This Document**
- [desk-agents.dot](file://docs/architecture/desk-agents.dot)
- [index.ts](file://functions/index.ts)
- [handler.mjs](file://functions/handler.mjs)
- [auth.mjs](file://functions/auth.mjs)
- [cloud-agents.mjs](file://functions/cloud-agents.mjs)
- [desk.mjs](file://functions/desk.mjs)
- [README.md](file://README.md)
- [risk-gate SKILL.md](file://skills/risk-gate/SKILL.md)
- [trade-journal SKILL.md](file://skills/trade-journal/SKILL.md)
- [market-calendar SKILL.md](file://skills/market-calendar/SKILL.md)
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
This document explains the canonical architecture diagram defined in `docs/architecture/desk-agents.dot` and validates its claims against the current repository implementation. The paper-trading desk runs multiple Qoder Cloud Agents against a single Moomoo PAPER account, persists shared state through a cloud memory store, and exposes a read-only dashboard endpoint behind platform authentication.

The diagram captures six elements:
- Scheduled deployments that fire at specific New York trading times.
- Agent roles and their delegation relationships.
- Read-only broker access for most agents and write access only for the trader.
- Shared state stored under `/mnt/memory/trading-desk-state/desk`.
- Skill dependencies for risk gating, trade journaling, and market calendar awareness.
- Moomoo MCP as the external system used by agents to read quotes, positions, orders, and fills.

## Project Structure
The repository is organized around deployment artifacts, agent prompts, reusable skills, cloud functions, local tools, and web assets.

```mermaid
graph TB
  subgraph "Deployment Artifacts"
    DOT["docs/architecture/desk-agents.dot"]
    SETUP["setup.py"]
    README["README.md"]
  end

  subgraph "Cloud Functions"
    INDEX["functions/index.ts"]
    HANDLER["functions/handler.mjs"]
    AUTH["functions/auth.mjs"]
    DESK["functions/desk.mjs"]
    CLOUD["functions/cloud-agents.mjs"]
  end

  subgraph "Agent Prompts"
    PROMPTS["prompts/*.md"]
  end

  subgraph "Skills"
    RISK["skills/risk-gate"]
    JOURNAL["skills/trade-journal"]
    CALENDAR["skills/market-calendar"]
    TELEGRAM["skills/telegram-notify"]
  end

  subgraph "Local Tools and Web"
    TOOLS["tools/*"]
    WEB["web/*"]
  end

  DOT --> README
  INDEX --> HANDLER
  HANDLER --> AUTH
  HANDLER --> DESK
  DESK --> CLOUD
  CLOUD -->|"Qoder Cloud API"| EXTERNAL["Qoder Cloud Agents / Memory Stores"]
  DESK -->|"reads dashboard snapshot"| WEB
  TOOLS -->|"read-only mirror"| EXTERNAL
```

**Diagram sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [index.ts:1-8](file://functions/index.ts#L1-L8)
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)

**Section sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [README.md:1-188](file://README.md#L1-L188)

## Core Components
The runtime is a Deno Function that creates a Qoder Cloud Agents client, builds a read-only desk service, and serves a JSON dashboard endpoint.

| Component | Responsibility | Verified behavior |
|---|---|---|
| `functions/index.ts` | Entry point; wires client, service, handler, config, seed, and secrets | Serves the handler with a 4 MB response limit and the `QODER_PAT` secret |
| `functions/handler.mjs` | HTTP entry point for the dashboard | Accepts only GET requests with `action=dashboard`; enforces site identity when not running locally |
| `functions/auth.mjs` | Parses Gateway-supplied user context | Validates format, length, fields, expiration, and rejects newlines or null bytes |
| `functions/desk.mjs` | Aggregates sessions, agents, schedules, memory-store journal, equity, and risk data | Produces a sanitized, cached dashboard without calling any broker directly |
| `functions/cloud-agents.mjs` | HTTP transport over Qoder Cloud Agents APIs | Restricts paths to read-only resources, validates tokens, limits response size, and maps upstream errors |
| Skills | Deterministic scripts run by agents | Risk gate, trade journal, market calendar, and optional Telegram notifications |

**Section sources**
- [index.ts:1-8](file://functions/index.ts#L1-L8)
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)

## Architecture Overview
The canonical `.dot` diagram models the desk as three layered groups: schedule, agents, and shared systems. The following Mermaid diagram renders the same structure while preserving every verified relationship from the source file.

```mermaid
flowchart TD
  Schedule["Schedule — Qoder deployments (New York time)"]
  Agents["Qoder Cloud Agents"]
  Systems["Shared state and external systems"]

  dep_morning["09:50 desk-morning"]
  dep_midday["13:00 desk-midday"]
  dep_preclose["15:40 desk-preclose"]
  dep_review["16:10 desk-review"]
  dep_half_pre["27 Nov 12:40 half-day preclose"]
  dep_half_rev["27 Nov 13:10 half-day review"]

  desk_lead["desk-lead<br/>Coordinator · regime · ≤3 orders<br/>Read-only broker"]
  catalyst["catalyst-scout<br/>Gap-and-hold ideas<br/>Read-only broker"]
  momentum["momentum-scout<br/>Trend breakouts<br/>Read-only broker"]
  advisor["Advisor<br/>Bear case on the shortlist<br/>No broker tools"]
  trader["trader<br/>Risk gate → limit orders → stops<br/>Only scheduled trader"]
  reviewer["reviewer<br/>Reconcile · audit · metrics<br/>Read-only broker"]

  moomoo["Moomoo MCP<br/>PAPER 5829751<br/>Quotes · Positions · Orders · Fills"]
  memory["Memory store<br/>/mnt/memory/trading-desk-state/desk<br/>risk_state · positions · journal · lessons"]
  skills["Skills: risk-gate · trade-journal · market-calendar"]

  Schedule --> Agents
  Agents --> Systems

  dep_morning --> desk_lead
  dep_midday --> trader
  dep_preclose --> trader
  dep_review --> reviewer
  dep_half_pre --> trader
  dep_half_rev --> reviewer

  desk_lead --> catalyst
  desk_lead --> momentum
  desk_lead --> advisor
  desk_lead --> trader

  trader --> moomoo
  desk_lead -.-> moomoo
  catalyst -.-> moomoo
  momentum -.-> moomoo
  reviewer -.-> moomoo

  desk_lead --> memory
  trader --> memory
  reviewer --> memory
  catalyst -.-> memory
  momentum -.-> memory

  desk_lead -.-> skills
  trader -.-> skills
  reviewer -.-> skills
```

**Diagram sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)

### Validated Design Claims
| Claim in the diagram | Verification |
|---|---|
| Account is Moomoo PAPER 5829751 | Hard-coded as `ACCOUNT = '5829751'` and confirmed by session log verification against account title |
| US equities only | Stated in the diagram header and consistent with the strategy, scout roles, and risk-gate documentation |
| Morning deployment runs desk-lead | Matches the documented morning deployment mapping |
| Midday and pre-close deployments run trader | Matches both the diagram edges and README schedule table |
| Review deployment runs reviewer | Matches both sources |
| Half-day preclose and review are 27 November | Matches the special-case labels and README half-day rules |
| Only trader places orders | The diagram marks trader’s broker edge as solid; all other agents use dashed “read” edges |
| Desk lead delegates to scouts and challenges Advisor | Matches explicit delegate/challenge edges |
| Trader executes an approved order plan | The diagram label says “EXECUTE orders.json”; the risk-gate skill produces approved entries for the trader |
| Agents persist regime, plans, positions, journal, lessons, and ideas | Matches the memory store path shown in the diagram and the memory-store refresh logic in `desk.mjs` |
| Skills include risk-gate, trade-journal, and market-calendar | Exactly matches the diagram’s skill note and the three primary skill definitions |

**Section sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [README.md:1-188](file://README.md#L1-L188)

## Detailed Component Analysis

### Schedule-to-Agent Flow
Scheduled deployments are external to the function runtime. They invoke Qoder Cloud Agents according to cron expressions in New York time. The dashboard reads deployment metadata rather than executing schedules itself.

```mermaid
sequenceDiagram
  participant Scheduler as "Qoder Deployments"
  participant Cloud as "Qoder Cloud Agents"
  participant Service as "Desk Service"
  participant Client as "CloudAgentsClient"
  participant Dashboard as "Dashboard Endpoint"

  Scheduler->>Cloud: Start deployment (morning, midday, preclose, review)
  Note right of Cloud: Agents run as sessions<br/>with memory store and skills attached
  Dashboard->>Service: GET ?action=dashboard
  Service->>Client: GET /api/v1/cloud/sessions
  Client-->>Service: Paginated sessions
  Service->>Client: GET events and child threads
  Service->>Client: GET agents and deployments
  Service->>Client: GET memory stores
  Client-->>Service: Sessions, agents, schedules, journal, equity
  Service-->>Dashboard: Sanitized dashboard JSON
```

**Diagram sources**
- [desk.mjs:201-252](file://functions/desk.mjs#L201-L252)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)

**Section sources**
- [README.md:67-106](file://README.md#L67-L106)
- [desk.mjs:201-252](file://functions/desk.mjs#L201-L252)

### Broker Access Patterns
The diagram distinguishes broker write access from read access. The implementation confirms this separation:

- The `desk.mjs` module explicitly states it is a read-only projection with no broker calls or QCA writes.
- Session summaries verify responses against the expected paper account before treating them as broker data.
- The cloud client restricts outgoing requests to read-only resource paths such as agents, sessions, deployments, and memory stores.
- The README documents that live order tools are blocked for all agents and paper-order tools are enabled only for the trader.

```mermaid
flowchart TD
  Start["Agent Run"] --> Role{"Which agent?"}
  Role -->|desk-lead| Lead["Read quotes, positions, orders, fills"]
  Role -->|catalyst-scout| Catalyst["Read quotes and positions"]
  Role -->|momentum-scout| Momentum["Read quotes and positions"]
  Role -->|reviewer| Reviewer["Read trades and equity"]
  Role -->|trader| Trade["Approve through risk gate<br/>Place limit orders"]
  Role -->|advisor| Advisor["Challenge shortlist without broker tools"]

  Lead --> MCP["Moomoo MCP PAPER 5829751"]
  Catalyst --> MCP
  Momentum --> MCP
  Reviewer --> MCP
  Trade --> MCP
  Advisor --> NoBroker["No broker access"]
```

**Diagram sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [desk.mjs:1-20](file://functions/desk.mjs#L1-L20)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)
- [README.md:116-150](file://README.md#L116-L150)

**Section sources**
- [desk.mjs:1-20](file://functions/desk.mjs#L1-L20)
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [README.md:116-150](file://README.md#L116-L150)

### State Persistence Through the Memory Store
The diagram shows a cylinder labeled `/mnt/memory/trading-desk-state/desk`. The dashboard does not mount this directory directly; instead, it retrieves persisted decisions and equity snapshots through the cloud memory store API and caches them by content hash.

```mermaid
flowchart TD
  Refresh["Dashboard refresh"] --> List["List memory store memories"]
  List --> Filter["Filter journal and equity files"]
  Filter --> CacheCheck{"Content hash cached?"}
  CacheCheck -->|Yes| UseCached["Use cached content"]
  CacheCheck -->|No| Fetch["Fetch memory content"]
  Fetch --> HashCache["Cache by content_sha256"]
  UseCached --> Parse["Parse decisions.jsonl and equity.csv"]
  HashCache --> Parse
  Parse --> Assemble["Assemble dashboard with risk-adjusted drawdown"]
```

**Diagram sources**
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)
- [desk.mjs:201-252](file://functions/desk.mjs#L201-L252)

**Section sources**
- [desk.mjs:201-252](file://functions/desk.mjs#L201-L252)
- [desk-agents.dot:1-82](file://docs/architecture/desk-agents.dot#L1-L82)

### Skill Dependencies
The diagram lists three skills. Their responsibilities are implemented as separate Python scripts invoked by agents during runs.

| Skill | Purpose | Evidence |
|---|---|---|
| `risk-gate` | Deterministic sizing, position/sector/exposure/daily-loss/drawdown limits, pause/resume/kill modes | Script path, input/output contracts, and mode definitions |
| `trade-journal` | Append-only decision and fill logs, equity snapshots, metrics, HTML dashboard | Commands and storage layout under `$DESK_HOME/journal/` |
| `market-calendar` | Detect holidays, half days, session phase, and last competition day | Session clock output contract |
| `telegram-notify` | One-way alerts | Listed in the package overview but not part of the canonical diagram’s skill list |

```mermaid
classDiagram
  class RiskGate {
    +status(equity)
    +check(portfolio, orders, regime)
    +record(event, symbol)
    +audit(approved, fills)
    +pause()
    +resume(equity)
    +kill()
  }

  class TradeJournal {
    +decision(agent, type, symbol, text, data)
    +fill(symbol, side, qty, price, orderId, note)
    +equity(value, phase)
    +metrics()
    +day(date)
    +dashboard(out)
  }

  class MarketCalendar {
    +is_trading_day
    +closed_reason
    +is_half_day
    +phase
    +minutes_since_open
    +minutes_to_close
    +is_last_session
    +now_et
    +now_sgt
    +trading_date
  }

  RiskGate <.. TradeJournal : "vetoed fills logged"
  RiskGate <.. MarketCalendar : "calendar overlays affect limits"
```

**Diagram sources**
- [risk-gate SKILL.md:1-64](file://skills/risk-gate/SKILL.md#L1-L64)
- [trade-journal SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [market-calendar SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)

**Section sources**
- [risk-gate SKILL.md:1-64](file://skills/risk-gate/SKILL.md#L1-L64)
- [trade-journal SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [market-calendar SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)

### Dashboard Request Flow and Security
The dashboard endpoint is not a general proxy. It validates the request method, action parameter, and site identity before returning a sanitized dashboard snapshot.

```mermaid
sequenceDiagram
  participant Browser as "Dashboard Client"
  participant Handler as "HTTP Handler"
  participant Auth as "User Context Parser"
  participant Service as "Desk Service"
  participant Cloud as "CloudAgentsClient"

  Browser->>Handler: GET ?action=dashboard
  Handler->>Handler: Validate method and query parameters
  alt Not local
    Handler->>Auth: requireUser(request)
    Auth-->>Handler: User or UserContextError
    Handler->>Handler: Verify site_id matches config
  end
  Handler->>Service: get()
  Service->>Cloud: Read sessions, agents, deployments, memory
  Cloud-->>Service: Dashboard data
  Service-->>Handler: JSON dashboard
  Handler-->>Browser: 200 OK or error response
```

**Diagram sources**
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [desk.mjs:201-252](file://functions/desk.mjs#L201-L252)

**Section sources**
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [auth.mjs:1-42](file://functions/auth.mjs#L1-L42)

## Dependency Analysis
The cloud functions form a small directed dependency graph. There are no circular imports among the analyzed modules.

```mermaid
graph LR
  INDEX["functions/index.ts"] --> HANDLER["functions/handler.mjs"]
  INDEX --> DESK["functions/desk.mjs"]
  HANDLER --> AUTH["functions/auth.mjs"]
  HANDLER --> DESK
  DESK --> CLOUD["functions/cloud-agents.mjs"]
```

**Diagram sources**
- [index.ts:1-8](file://functions/index.ts#L1-L8)
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)

### Coupling and Cohesion
- **High cohesion**: Each function module has a narrow responsibility—entry wiring, HTTP handling, authentication, dashboard aggregation, or cloud transport.
- **Low coupling**: The dashboard service depends on the cloud client only through its `request` interface. The handler depends on the service, not on sessions, agents, or memory details.
- **External coupling points**:
  - Qoder Cloud Agents API for sessions, agents, deployments, and memory stores.
  - Moomoo MCP server inside agent environments for simulated trading.
  - Platform gateway headers for authenticated user context.

**Section sources**
- [index.ts:1-8](file://functions/index.ts#L1-L8)
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)

## Performance Considerations
The dashboard includes several built-in performance safeguards aligned with the architecture:

| Feature | Purpose |
|---|---|
| In-flight deduplication | Prevents concurrent full refreshes |
| 55-second cache window | Reduces repeated network scans within one minute |
| Session update filter | Skips unchanged non-active sessions |
| Concurrency limiter | Processes up to four items concurrently across sessions, agents, schedules, and memory fetches |
| Event pagination caps | Limits scanning depth for sessions, events, threads, and memory stores |
| Log truncation | Keeps the last 500 log entries per run |
| Response sanitization | Redacts secrets and limits string length |
| Cloud client timeouts and byte limits | Protects against slow or oversized upstream responses |

These behaviors support the diagram’s view of a read-only, aggregated dashboard backed by multiple asynchronous external systems.

**Section sources**
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [cloud-agents.mjs:1-200](file://functions/cloud-agents.mjs#L1-L200)

## Troubleshooting Guide
Common failures map cleanly onto the architecture layers.

| Symptom | Layer | Likely Cause | Corrective Action |
|---|---|---|---|
| `login_required` or `access_denied` | Authentication | Missing or invalid Gateway user context, or wrong site ID | Verify platform ingress and `config.siteId` |
| `not_found` or `read_only` | HTTP handler | Wrong method or missing `action=dashboard` | Use GET with the exact query parameter |
| `qca_unavailable` | Dashboard service | All refresh attempts failed and no previous snapshot exists | Check `QODER_PAT`, cloud availability, and agent IDs |
| Stale warnings | Dashboard service | Partial scan failures for sessions, agents, schedules, or memory | Retry; stale values are preserved with warnings |
| Malformed journal row skipped | Memory store parsing | Invalid JSONL line | Inspect the agent’s journal writer |
| No verified broker balance | Session summary validation | No matching account response or account mismatch | Confirm Moomoo MCP returns PAPER 5829751 with the expected account title |
| Order tool asks for approval | Agent policy | MCP tool policy not configured for the trader | Apply the documented order-tool lockdown |
| Half-day behavior differs from diagram | Schedule configuration | Deployment still uses regular preclose/review times | Update the 27 November half-day deployments |

**Section sources**
- [handler.mjs:1-22](file://functions/handler.mjs#L1-L22)
- [auth.mjs:1-42](file://functions/auth.mjs#L1-L42)
- [desk.mjs:1-252](file://functions/desk.mjs#L1-L252)
- [README.md:150-188](file://README.md#L150-L188)

## Conclusion
The `docs/architecture/desk-agents.dot` diagram accurately represents the current paper-trading desk design:

- Six scheduled deployments drive a coordinator, execution agent, and reviewer.
- The coordinator delegates idea generation to scouts and consults an Advisor without placing orders.
- Only the trader writes to the broker; all other agents perform read operations.
- Shared state is persisted through a memory store at `/mnt/memory/trading-desk-state/desk`.
- Three core skills implement deterministic risk gating, append-only journaling, and market session awareness.
- The dashboard is a read-only projection that aggregates cloud sessions, agents, schedules, memory-store journal data, and risk settings.

Where the repository diverges from a literal reading of the diagram, the implementation takes precedence: the dashboard is strictly read-only, broker writes belong exclusively to the trader, and the scheduler is external to the function runtime.