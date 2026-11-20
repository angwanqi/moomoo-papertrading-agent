# Dashboard and Operations Tools

<cite>
**Referenced Files in This Document**   
- [web/index.html](file://web/index.html)
- [web/dashboard.js](file://web/dashboard.js)
- [web/dashboard.css](file://web/dashboard.css)
- [web/appearance.js](file://web/appearance.js)
- [tools/dashboard.mjs](file://tools/dashboard.mjs)
- [tools/desk_serve.py](file://tools/desk_serve.py)
- [tools/desk_sync.py](file://tools/desk_sync.py)
- [tools/desk_report.py](file://tools/desk_report.py)
- [tools/push_prompt.py](file://tools/push_prompt.py)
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
This document describes the dashboard and operations infrastructure for a personal paper-trading desk. The system has two complementary sides:

- A static, read-only web dashboard that displays portfolio data, orders, agents, decisions, runs, schedules, and risk metrics.
- Local development and operations tools that sync Qoder Cloud Agents (QCA) state, render reports from local mirror files, serve the dashboard locally, and manage agent prompts.

The dashboard is intentionally read-only. It does not place trades or modify broker state. All market values are recorded observations from agent logs or snapshots; they are not live order-book prices.

## Project Structure
The relevant codebase is organized by concern:

| Area | Files | Responsibility |
|---|---|---|
| Static dashboard UI | `web/index.html`, `web/dashboard.js`, `web/dashboard.css`, `web/appearance.js` | Read-only views, theme switching, client-side validation, chart rendering, filtering, and Duck mascot interactions |
| Local Node preview server | `tools/dashboard.mjs` | Starts a loopback HTTP server, loads environment variables, builds a seed dashboard, and proxies `/functions/v1/app?action=dashboard` to the shared service |
| Python convenience launcher | `tools/desk_serve.py` | Launches the Node dashboard server on port 8765, with optional legacy report mode |
| Cloud mirror tool | `tools/desk_sync.py` | Mirrors memory-store files, run logs, and deployment schedules into `data/` |
| Report builder | `tools/desk_report.py` | Builds an HTML report and digest from mirrored session/journal data, optionally using Yahoo Finance quotes |
| Prompt manager | `tools/push_prompt.py` | Diffs and optionally pushes agent system prompts and repoints deployments |

```mermaid
graph TB
  Browser["Browser"]
  Static["Static assets<br/>index.html, dashboard.js,<br/>dashboard.css, appearance.js"]
  NodeServer["Node local server<br/>tools/dashboard.mjs"]
  DeskService["Shared desk service<br/>functions/desk.mjs"]
  CloudAgents["Qoder Cloud Agents API"]
  MirrorTool["Python sync tool<br/>tools/desk_sync.py"]
  ReportTool["Python report tool<br/>tools/desk_report.py"]
  DataDir["Local mirror<br/>data/"]

  Browser --> Static
  Browser --> NodeServer
  NodeServer --> DeskService
  DeskService --> CloudAgents
  MirrorTool --> CloudAgents
  MirrorTool --> DataDir
  ReportTool --> DataDir
```

**Diagram sources**
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [web/index.html:1-129](file://web/index.html#L1-L129)

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_serve.py:1-161](file://tools/desk_serve.py#L1-L161)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Core Components

### Static Web Dashboard
The static dashboard is a single-page interface with six read-only views:

| View | Purpose | Key elements |
|---|---|---|
| Portfolio overview | Equity, return, cash, unrealized P&L, equity history chart, account detail, risk meter, positions table | Metrics grid, SVG equity chart, risk meter, position table |
| Order records | Broker-execution evidence from logged responses | Search, status filter, scrollable order table |
| Agent desk | Specialist roster, workflow diagram, Advisor card | Agent cards, flow visualization, counts |
| Decision feed | Recorded reasoning, journal entries, agent summaries | Type chips, agent/source filters, paginated list |
| Run logs | QCA sessions, summaries, returned log entries | Left-hand run list, right-hand detail panel |
| Schedules | Deployment cadence and reported upcoming runs | Cron expression, timezone, next-run times |

All timestamps are displayed in New York time. The page announces connection state, data freshness, warnings, and keyboard shortcuts.

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)

### Client-Side Dashboard Logic
`dashboard.js` is the main controller for the read-only interface. Its responsibilities include:

- Fetching dashboard data from `/functions/v1/app?action=dashboard`.
- Validating the full response contract before rendering.
- Managing six tabbed views with keyboard navigation.
- Rendering financial figures, dates, status badges, and tables.
- Building an SVG equity chart with benchmark line, axis labels, record expansion, and closure compression.
- Rendering the risk meter based on configured drawdown limits.
- Filtering orders, decisions, runs, and schedules.
- Polling every 60 seconds while the page is visible.
- Handling snapshot previews for offline file browsing.
- Updating accessibility labels, notices, and source provenance.

Important implementation characteristics:

- Financial values use strict validation; missing or null values remain unavailable rather than being coerced to zero.
- The dashboard rejects redirects, non-JSON responses, malformed payloads, timeouts, and network failures.
- Stale data is flagged when the API marks it stale or when the fetched timestamp is older than three refresh intervals.
- The equity chart compresses long market closures while preserving intraday sessions.
- The risk meter shows observed drawdown against reduce and stop thresholds and labels the level as positive, warning, or negative.

```mermaid
flowchart TD
  Start["Page loads"] --> Source{"HTTP origin?"}
  Source -->|No| Snapshot["Allow local snapshot.json preview"]
  Source -->|Yes| ApiFetch["GET /functions/v1/app?action=dashboard"]
  ApiFetch --> Validate{"Valid dashboard JSON?"}
  Validate -->|No| NoticeError["Show error notice"]
  Validate -->|Yes| Render["Render all views"]
  Snapshot --> Render
  Render --> Timer["Start 60-second timer"]
  Timer --> Visible{"Page visible?"}
  Visible -->|Yes| Refresh["Request again"]
  Visible -->|No| Pause["Pause auto-refresh"]
  Refresh --> Validate
```

**Diagram sources**
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

**Section sources**
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

### Theme System
Theme behavior is split between CSS tokens and JavaScript persistence:

- `dashboard.css` defines light and dark design tokens, including background, foreground, surface, accent, positive/negative/warning colors, and asset visibility.
- `appearance.js` reads a saved preference from `localStorage`, falls back to the system color scheme, applies `data-theme="light"` or `data-theme="dark"`, updates the theme toggle button, and persists the choice.
- Theme changes do not call any network endpoint or access account state.
- The page also declares `color-scheme: light dark` so native controls can adapt automatically.

**Section sources**
- [web/dashboard.css:1-60](file://web/dashboard.css#L1-L60)
- [web/appearance.js:1-80](file://web/appearance.js#L1-L80)

### Risk Meter Visualization
The risk meter is part of the portfolio overview view. It is shown only when the dashboard payload contains usable drawdown fields.

Behavior:

- Uses observed drawdown percentage against configured reduce and kill thresholds.
- Scales a bar from 0% to the stop level.
- Marks the reduce threshold position.
- Colors the bar positive, warning, or negative depending on whether observed drawdown is below the reduce level, between reduce and stop, or at/above stop.
- Provides screen-reader text describing the current drawdown relative to the stop level.
- Does not imply that trading is approved; it is a policy reference view.

```mermaid
flowchart TD
  LoadRisk["Load risk data"] --> Check["Observed drawdown, reduce, and stop values present?"]
  Check -->|No| Hide["Hide risk meter"]
  Check -->|Yes| Scale["Compute share of observed drawdown vs stop level"]
  Scale --> Level{"Level classification"}
  Level -->|Below reduce| Positive["Positive bar"]
  Level -->|Between reduce and stop| Warning["Warning bar"]
  Level -->|At or above stop| Negative["Negative bar"]
  Positive --> Draw["Draw bar and threshold marks"]
  Warning --> Draw
  Negative --> Draw
  Draw --> Announce["Update accessible description"]
```

**Diagram sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

### Local Development Server Workflow
`tools/dashboard.mjs` provides the primary local development experience:

1. Reads `.env` and injects secrets such as `QODER_PAT`, `MOOMOO_MCP_TOKEN`, `TELEGRAM_BOT_TOKEN`, and `MOOMOO_MCP_URL`.
2. Loads `ids.json` for agent and deployment identifiers.
3. Loads `config/risk_limits.json` for configured guardrails.
4. Creates a seed dashboard from existing `data/sessions`, `data/desk/journal`, and `data/deployments.json` if no `functions/desk-seed.json` exists.
5. Initializes the shared desk service and writes `functions/desk-config.json`.
6. Offers `--build` to fetch fresh dashboard data, write a seed, export `web/snapshot.json`, and copy static assets into `dist/`.
7. In normal mode, starts a Node HTTP server bound to `127.0.0.1` with a configurable default port.
8. Serves only whitelisted static assets, `/snapshot.json`, and the `/functions/v1/app?action=dashboard` endpoint.
9. Rejects non-GET requests and restricts access to loopback hosts to resist DNS rebinding and cross-site reads.
10. Prints a PID and URL, and optionally opens the browser.

```mermaid
sequenceDiagram
  participant Dev as "Developer"
  participant Node as "tools/dashboard.mjs"
  participant Service as "Desk service"
  participant QCA as "Qoder Cloud Agents API"
  participant FS as "Filesystem"

  Dev->>Node: Run dashboard server
  Node->>FS: Load .env, ids.json, risk limits
  Node->>FS: Load seed or build from data/
  Node->>Service: createDeskService(seed, config, secrets)
  Note over Node,QCA: Local preview may use cached seed
  Dev->>Node: GET /functions/v1/app?action=dashboard
  Node->>Service: Handle request
  Service->>QCA: Refresh desk state
  QCA-->>Service: Dashboard payload
  Service-->>Node: Validated JSON
  Node-->>Dev: JSON response
```

**Diagram sources**
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)

**Section sources**
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)

### Python Launcher
`tools/desk_serve.py` is a compatibility layer:

- Default mode locates Node and execs `tools/dashboard.mjs --port <port>`, forwarding `--open`.
- Legacy mode serves its own simple report server built from `desk_report.py`.
- In both modes it runs `desk_sync.main()` periodically to keep the local mirror current.
- During market hours it syncs more frequently and pulls Yahoo Finance quotes to enhance the legacy report.
- If the Node runtime is missing, it exits with guidance to install Node or use `--legacy`.

**Section sources**
- [tools/desk_serve.py:1-161](file://tools/desk_serve.py#L1-L161)

### Data Synchronization
`tools/desk_sync.py` mirrors cloud desk state into `data/`:

- Requires `QODER_PAT` from `.env`.
- Paginates memory store contents and writes changed files atomically with a temporary file and rename.
- Maintains `data/desk_index.json` keyed by path and SHA to skip unchanged content.
- Downloads run sessions and their child thread events, redacting secrets in stored output.
- Downloads deployment schedules and writes `data/deployments.json`.
- Supports incremental sync by default and `--full` to refetch every run log.

```mermaid
flowchart TD
  Start["Run desk_sync.py"] --> Env["Load QODER_PAT from .env"]
  Env --> Memory["List memory store memories"]
  Memory --> WriteFiles["Write changed files under data/"]
  WriteFiles --> Sessions["List sessions for known agents"]
  Sessions --> Events["Download session events and threads"]
  Events --> Redact["Redact secrets in stored JSON"]
  Redact --> Schedules["Download deployments"]
  Schedules --> Index["Persist desk_index.json and deployments.json"]
  Index --> Done["Print sync summary"]
```

**Diagram sources**
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)

**Section sources**
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)

### Reporting Tool
`tools/desk_report.py` builds a comprehensive HTML report and markdown digest from the local mirror:

- Loads runs from `data/sessions`.
- Extracts broker-equivalent cash and position readings from MCP tool results for the paper account.
- Reads journal decisions, fills, veto lists, equity CSV, and risk state.
- Computes equity series, peak, drawdown, day loss, position weights, mode, and closed lots.
- Optionally accepts Yahoo Finance quotes to reprice positions and extend the equity trail.
- Writes `data/dashboard.html` and `data/digest.md`.
- Includes alerts for desk mode, strategy flags, stale pricing, errors, and credits usage.

The reporting tool is distinct from the live dashboard: it operates on already-mirrored data and is intended for review rather than continuous operation.

**Section sources**
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [tools/desk_report.py:201-479](file://tools/desk_report.py#L201-L479)

### Prompt Management
`tools/push_prompt.py` manages agent system prompts:

- Reads `prompts/<agent>.md` plus `prompts/_shared.md`.
- Compares the repo prompt with the deployed agent’s system prompt.
- Prints a unified diff when they differ.
- With `--apply`, posts the updated agent definition while keeping selected fields such as name, model, tools, skills, permissions, metadata, and version.
- Repoints matching deployments to the new agent version.
- Warns if other kept fields changed unexpectedly.

It does not touch tools, skills, model selection, or permissions unless those fields were explicitly preserved and changed by the remote agent object.

**Section sources**
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Architecture Overview
The end-to-end architecture separates presentation, local orchestration, cloud state, and local mirroring.

```mermaid
graph LR
  subgraph "Browser"
    HTML["index.html"]
    JS["dashboard.js"]
    CSS["dashboard.css"]
    Theme["appearance.js"]
  end

  subgraph "Local Machine"
    Serve["tools/desk_serve.py"]
    Preview["tools/dashboard.mjs"]
    Sync["tools/desk_sync.py"]
    Report["tools/desk_report.py"]
    Push["tools/push_prompt.py"]
    Data["data/"]
  end

  subgraph "Cloud"
    QCA["Qoder Cloud Agents API"]
  end

  HTML --> JS
  HTML --> CSS
  HTML --> Theme
  Serve --> Preview
  Preview --> QCA
  Sync --> QCA
  Sync --> Data
  Report --> Data
  Push --> QCA
  JS --> Preview
```

**Diagram sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)
- [web/dashboard.css:1-60](file://web/dashboard.css#L1-L60)
- [web/appearance.js:1-80](file://web/appearance.js#L1-L80)
- [tools/desk_serve.py:1-161](file://tools/desk_serve.py#L1-L161)
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Detailed Component Analysis

### Portfolio Overview View
The overview view presents:

- Account equity as the primary metric.
- Total return and total P&L where available.
- Unrealized P&L from the account query or, if unavailable, from recorded positions.
- Available cash.
- An equity history chart compared to the $100,000 paper start benchmark.
- Capital and P&L details, including market value, cash, realized P&L, and day P&L.
- A risk overview with observed drawdown and configured limits.
- A positions table with instrument, quantity, cost, mark, market value, P&L, and return.

Data semantics:

- Values come from the validated dashboard payload.
- Missing values are labeled unavailable rather than inferred.
- Position values reflect the position observation, which may differ from the account observation.
- Times are New York time.
- The chart connects recorded observations only; intraperiod moves are unknown.

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

### Orders View
The orders view shows execution records from logged broker responses:

- Filters by free-text search across symbol, ID, or note.
- Filters by status returned in the payload.
- Displays side, quantity, filled quantity, order price, average fill, update time, and record note.
- Labels scope as unknown until records load.
- Clarifies that this is not a live order book.

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)

### Agent Desk View
The agent desk view documents the specialists behind the paper trading workflow:

- Roster includes known desk roles such as desk lead, catalyst scout, momentum scout, options scout, trader, and reviewer.
- Unknown agents receive generated initials and a consistent avatar tone.
- The workflow diagram shows hand-offs between agents from run logs.
- The Advisor card explains that it is consulted within desk runs but is not a standalone agent in the returned roster.

**Section sources**
- [web/index.html:1-129](file://web/index.html#L1-L129)
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)

### Decisions View
The decision feed shows recorded reasoning:

- Supports filtering by agent and source.
- Supports free-text search across symbol, reasoning, or decision type.
- Groups decision types into chips.
- Displays newest-first entries with New York timestamps.
- Supports loading more decisions incrementally.

Sources include journal entries and agent summaries.

**Section sources**
- [web/index.html:93-129](file://web/index.html#L93-L129)
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)

### Runs View
The runs view inspects QCA sessions:

- Left pane lists runs filtered by agent, status, and free-text search.
- Right pane shows selected run metadata, summary, credits, tool calls, errors, and log entries.
- Log entries are paginated.
- Run IDs must be unique and stable so selection survives refreshes.

**Section sources**
- [web/index.html:93-129](file://web/index.html#L93-L129)
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)

### Schedules View
The schedules view displays deployment automation:

- Deployment name, agent, status, cron expression, timezone, and upcoming times.
- Clarifies that upcoming times are supplied by QCA and do not guarantee a run occurred.

**Section sources**
- [web/index.html:93-129](file://web/index.html#L93-L129)

### Data Sources and Provenance Panel
The expandable “Data sources & coverage” panel shows:

- Whether the current view comes from Moomoo via agent logs.
- Broker observation timestamp and age.
- QCA data-fetched timestamp and age.
- Warnings returned by the dashboard payload.
- Refresh policy and keyboard shortcuts.

**Section sources**
- [web/index.html:93-129](file://web/index.html#L93-L129)
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)

### Duck Mascot and Accessibility Features
`appearance.js` adds optional, non-trading mascot features:

- Opens a dialog with themed duck artwork.
- Rotates quips based on recorded equity, decisions, fills, and agent count.
- Starts a parade of animated ducks or rain of falling ducks.
- Respects `prefers-reduced-motion`.
- Pauses animations when the page is hidden.
- Responds to Escape, R, and Q keys outside input fields.
- Never invents numbers or modifies dashboard data.

These features are purely cosmetic and have no effect on trading, authentication, or API calls.

**Section sources**
- [web/appearance.js:1-260](file://web/appearance.js#L1-L260)
- [web/index.html:93-129](file://web/index.html#L93-L129)

## Dependency Analysis
The components form a layered dependency graph with clear boundaries:

| Layer | Depends On | Direction |
|---|---|---|
| Browser UI | `dashboard.js`, `dashboard.css`, `appearance.js` | Reads DOM, makes same-origin JSON requests |
| Local preview server | `dashboard.mjs`, shared desk service, filesystem | Serves assets, proxies API, seeds dashboard |
| Mirror tool | Qoder Cloud Agents API, filesystem | Writes `data/` mirror |
| Report tool | Filesystem mirror | Generates static report and digest |
| Prompt tool | Qoder Cloud Agents API, filesystem | Updates agent system prompts and deployments |

```mermaid
graph TB
  UI["Dashboard UI<br/>web/*"]
  LocalPreview["Local preview<br/>tools/dashboard.mjs"]
  Mirror["Mirror<br/>tools/desk_sync.py"]
  Report["Report<br/>tools/desk_report.py"]
  Prompts["Prompts<br/>tools/push_prompt.py"]
  QCA["Qoder Cloud Agents API"]
  Data["Local mirror<br/>data/"]

  UI --> LocalPreview
  LocalPreview --> QCA
  Mirror --> QCA
  Mirror --> Data
  Report --> Data
  Prompts --> QCA
```

**Diagram sources**
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

**Section sources**
- [web/dashboard.js:1-200](file://web/dashboard.js#L1-L200)
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_report.py:1-200](file://tools/desk_report.py#L1-L200)
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Performance Considerations
- The dashboard polls the API every 60 seconds only while the page is visible.
- Network requests abort after 20 seconds.
- Financial values animate transitions only when motion is allowed and the element is visible.
- The equity chart uses SVG paths rather than heavy canvas rendering.
- Long market closures are compressed in the chart to avoid flat horizontal lines.
- Tables support independent horizontal scrolling instead of forcing layout across many columns.
- The local server binds to loopback and rejects non-GET methods, reducing unnecessary work and attack surface.
- The sync tool avoids rewriting unchanged files by comparing SHA hashes.
- The report tool processes mirrored JSON files locally and should be run after syncing rather than continuously during market hours unless enhanced quotes are needed.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

| Symptom | Likely Cause | Resolution |
|---|---|---|
| Dashboard says “Connecting” indefinitely | No API or snapshot response arrived | Confirm the local server is running or that the browser can reach `/functions/v1/app?action=dashboard` |
| “Sign-in required” notice | Remote dashboard requires authentication | Authenticate through the hosted site; localhost sign-in is not supported |
| “Access denied” notice | Account lacks dashboard permission | Contact the site owner |
| “Dashboard service unavailable” notice | Backend could not refresh the desk | Wait and refresh later |
| “Dashboard response could not be verified” notice | Response was not the expected JSON contract | Inspect backend health; raw errors and login pages are rejected |
| “Snapshot preview · not API-refreshed” | Page is loaded from a file or the first API request is still pending | Use the local HTTP server or wait for the API request to succeed |
| Dashboard data is stale | API marked response stale or fetch timestamp is older than three minutes | Refresh manually or verify QCA refresh completed |
| Local server cannot start | Port already in use | Choose another port with `--port` |
| `node tools/dashboard.mjs` fails because `ids.json` is missing | Local desk configuration is incomplete | Create `ids.json` with valid agent and deployment identifiers |
| Sync fails without `QODER_PAT` | Environment variable is missing | Add `QODER_PAT` to `.env` |
| Yahoo Finance quote fetch fails in legacy mode | Network or API error | Retry; failures are logged and last mirror values remain visible |
| Prompt push reports no change | Deployed system prompt matches repo | No action needed |
| Prompt push warns about changed fields | Other kept fields besides `system` changed remotely | Review the warning and decide whether to preserve or adjust them |

**Section sources**
- [web/dashboard.js:201-418](file://web/dashboard.js#L201-L418)
- [tools/dashboard.mjs:1-107](file://tools/dashboard.mjs#L1-L107)
- [tools/desk_sync.py:1-139](file://tools/desk_sync.py#L1-L139)
- [tools/desk_serve.py:1-161](file://tools/desk_serve.py#L1-L161)
- [tools/push_prompt.py:1-74](file://tools/push_prompt.py#L1-L74)

## Conclusion
The dashboard and operations tools form a cohesive, read-only observability stack for a personal paper-trading desk. The static web dashboard provides structured views of portfolio data, orders, agents, decisions, runs, schedules, and risk metrics. The Node-based local preview server exposes the same dashboard API securely on loopback, while the Python tools mirror cloud state, render reports, and manage agent prompts.

The design emphasizes safety and clarity: financial values are validated, missing data remains unavailable, timestamps are consistently expressed in New York time, and the interface clearly distinguishes recorded observations from live market data. The local server protects against accidental exposure, and the Duck mascot offers optional, non-trading interactivity that respects reduced motion preferences.

For daily operations, the recommended workflow is:

1. Keep `ids.json` and `.env` configured.
2. Run `python3 tools/desk_sync.py` to refresh the local mirror.
3. Start the local dashboard with `node tools/dashboard.mjs`.
4. Review the read-only dashboard views and risk meter.
5. Use `python3 tools/desk_report.py --sync --open` for a full local report when needed.
6. Use `python3 tools/push_prompt.py <agent>` to compare or update agent system prompts.

[No sources needed since this section summarizes without analyzing specific files]