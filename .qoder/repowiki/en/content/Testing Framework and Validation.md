# Testing Framework and Validation

<cite>
**Referenced Files in This Document**
- [test_scripts.py](file://tests/test_scripts.py)
- [test_dashboard.mjs](file://tests/test_dashboard.mjs)
- [dashboard-acceptance.csv](file://tests/dashboard-acceptance.csv)
- [risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [journal.py](file://skills/trade-journal/scripts/journal.py)
- [session.py](file://skills/market-calendar/scripts/session.py)
- [notify.py](file://skills/telegram-notify/scripts/notify.py)
- [desk.mjs](file://functions/desk.mjs)
- [handler.mjs](file://functions/handler.mjs)
- [cloud-agents.mjs](file://functions/cloud-agents.mjs)
- [setup.py](file://setup.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Test Data Management](#test-data-management)
7. [Validation Criteria](#validation-criteria)
8. [Performance Considerations](#performance-considerations)
9. [Troubleshooting Guide](#troubleshooting-guide)
10. [Extending the Suite](#extending-the-suite)
11. [Conclusion](#conclusion)

## Introduction
This document describes the repository’s offline testing framework, which validates trading desk scripts and dashboard logic without requiring live broker accounts, Telegram access, Qoder connections, or external databases. The suite has two main layers:

| Layer | Purpose | Main file |
|---|---|---|
| Python script tests | Validate risk gate sizing, journal operations, market session timing, notification fallback, and deployment configuration | `tests/test_scripts.py` |
| Node.js dashboard tests | Validate session summarization, financial data construction, security filtering, cloud transport, handler identity checks, caching, and retry behavior | `tests/test_dashboard.mjs` |
| Acceptance log | Record manual or hybrid acceptance results for browser, hosted runtime, assets, and control-plane publication | `tests/dashboard-acceptance.csv` |

The primary entry point for script-level validation is:

```bash
python3 tests/test_scripts.py
```

Dashboard tests run with Node’s built-in test runner:

```bash
node --test tests/test_dashboard.mjs
```

Acceptance entries are human-readable records rather than executable assertions. They capture status, target artifact, timestamp, and evidence for each check.

**Section sources**
- [test_scripts.py:1-10](file://tests/test_scripts.py#L1-L10)
- [test_dashboard.mjs:1-20](file://tests/test_dashboard.mjs#L1-L20)
- [dashboard-acceptance.csv:1-27](file://tests/dashboard-acceptance.csv#L1-L27)

## Project Structure
The testing strategy separates deterministic business-rule validation from higher-level dashboard assembly and acceptance tracking:

```mermaid
graph TB
    TestScripts["tests/test_scripts.py"]
    RiskGate["skills/risk-gate/scripts/risk_gate.py"]
    Journal["skills/trade-journal/scripts/journal.py"]
    Session["skills/market-calendar/scripts/session.py"]
    Notify["skills/telegram-notify/scripts/notify.py"]
    TestDashboard["tests/test_dashboard.mjs"]
    Desk["functions/desk.mjs"]
    Handler["functions/handler.mjs"]
    CloudAgents["functions/cloud-agents.mjs"]
    Setup["setup.py"]
    Acceptance["tests/dashboard-acceptance.csv"]

    TestScripts --> RiskGate
    TestScripts --> Journal
    TestScripts --> Session
    TestScripts --> Notify
    TestScripts --> Setup
    TestDashboard --> Desk
    TestDashboard --> Handler
    TestDashboard --> CloudAgents
    Acceptance -.-> Desk
```

**Diagram sources**
- [test_scripts.py:1-273](file://tests/test_scripts.py#L1-L273)
- [test_dashboard.mjs:1-132](file://tests/test_dashboard.mjs#L1-L132)
- [dashboard-acceptance.csv:1-27](file://tests/dashboard-acceptance.csv#L1-L27)

**Section sources**
- [test_scripts.py:1-10](file://tests/test_scripts.py#L1-L10)
- [test_dashboard.mjs:1-10](file://tests/test_dashboard.mjs#L1-L10)

## Core Components
The suite covers four Python-backed components and one JavaScript-backed dashboard pipeline.

### Risk Gate
Tests validate CLI arguments, JSON output, state persistence, options pricing, regime-dependent exposure caps, calendar blackouts, pause/resume/kill controls, daily entry limits, stop-out halts, drawdown modes, and audit compliance.

### Trade Journal
Tests validate append-only decisions, fills, equity snapshots, metrics computation, HTML dashboard generation with escaped user text, per-day queries, and integration with the broader script runner.

### Market Session Clock
Tests validate phase calculation, holiday detection, half-day close, pre-holiday flags, timezone normalization, and weekend closed reasons.

### Telegram Notification Fallback
The notify script must not break a trading run when credentials are missing. Tests confirm it prints “not sent” instead of raising an exception.

### Dashboard Pipeline
Tests validate:

- Number parsing that treats null, undefined, empty strings, NaN, and Infinity as unavailable while preserving zero
- Broker data only after exact paper account identification and account-list confirmation
- Rejection of live-account tools and order mutations as financial data
- Handling of failed broker results, unknown order statuses, and partial pagination
- Position clearing when latest verified positions are empty
- Financial metrics that do not invent realized P&L, day P&L, or unrealized P&L
- Redaction of raw tool arguments, model reasoning, secrets, and tokens
- Preservation of previously observed orders under filtered or empty queries
- Drawdown observation using only equity at or before the broker observation
- Invalid journal timestamp handling, log truncation, cloud transport rejection, handler identity checks, stale cache preservation, and concurrent refresh deduplication

### Deployment Configuration
The script tests parse `setup.py` to verify deployment entries used by the automated desk scanner and checker agents. It asserts agent names, cron schedules, time ranges, and uniqueness of scheduled minutes.

**Section sources**
- [test_scripts.py:31-273](file://tests/test_scripts.py#L31-L273)
- [test_dashboard.mjs:20-132](file://tests/test_dashboard.mjs#L20-L132)

## Architecture Overview
The Python tests use subprocess execution and temporary filesystem isolation. The Node tests import dashboard functions directly and replace HTTP/network dependencies with in-memory fakes.

```mermaid
sequenceDiagram
    participant Runner as "Test Runner"
    participant RiskGate as "risk_gate.py"
    participant Journal as "journal.py"
    participant Session as "session.py"
    participant Notify as "notify.py"
    participant FS as "Temporary Filesystem"

    Runner->>RiskGate: "status --equity 100000"
    RiskGate->>FS: Read/write risk_state.json
    RiskGate-->>Runner: JSON desk mode

    Runner->>RiskGate: "check --portfolio ... --orders ..."
    RiskGate->>FS: Read portfolio/orders/state
    RiskGate-->>Runner: JSON approved/vetoed

    Runner->>Journal: "decision / fill / equity"
    Journal->>FS: Append JSONL and CSV files
    Journal-->>Runner: Success message

    Runner->>Session: "--now <timestamp>"
    Session-->>Runner: JSON session state

    Runner->>Notify: "message"
    Notify-->>Runner: Not sent because credentials are missing
```

**Diagram sources**
- [test_scripts.py:11-167](file://tests/test_scripts.py#L11-L167)
- [risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [journal.py](file://skills/trade-journal/scripts/journal.py)
- [session.py](file://skills/market-calendar/scripts/session.py)
- [notify.py](file://skills/telegram-notify/scripts/notify.py)

## Detailed Component Analysis

### Offline Script Test Runner Strategy
The runner performs three key isolation steps:

1. **Process isolation**: Each script is invoked via `subprocess.run`, so environment variables, working directory, and process state do not leak between tests.
2. **Filesystem isolation**: A temporary directory tree is created once and pointed to by `DESK_HOME`, ensuring deterministic risk gate and journal state.
3. **Credential removal**: `TELEGRAM_BOT_TOKEN` is removed from the inherited environment, forcing the notify script into its safe no-op path.

Helper functions simplify repeated operations:

| Helper | Purpose |
|---|---|
| `run` | Execute a script with captured stdout/stderr and optional failure handling |
| `gate` | Parse JSON output from the risk gate |
| `write` | Create JSON fixture files under the temporary workspace |
| `order` | Build a standardized long equity order proposal with default metadata |

```mermaid
flowchart TD
    Start["Start test_scripts.py"] --> MakeTmp["Create temporary directory"]
    MakeTmp --> SetEnv["Set DESK_HOME<br/>Remove TELEGRAM_BOT_TOKEN"]
    SetEnv --> RunStatus["Run risk gate status"]
    RunStatus --> WritePortfolio["Write portfolio fixture"]
    WritePortfolio --> WriteOrders["Write order proposals"]
    WriteOrders --> RunCheck["Run risk gate check"]
    RunCheck --> AssertApprovals["Assert approved shares and binding limits"]
    AssertApprovals --> AssertVetoes["Assert veto reasons"]
    AssertVetoes --> RunJournal["Run journal commands"]
    RunJournal --> RunSession["Run session clock"]
    RunSession --> RunNotify["Run Telegram notify"]
    RunNotify --> VerifySetup["Verify setup.py deployments"]
    VerifySetup --> Pass["all tests passed"]
```

**Diagram sources**
- [test_scripts.py:1-30](file://tests/test_scripts.py#L1-L30)
- [test_scripts.py:250-273](file://tests/test_scripts.py#L250-L273)

**Section sources**
- [test_scripts.py:1-30](file://tests/test_scripts.py#L1-L30)

### Risk Gate Validation
The risk gate evaluates multiple independent gates before approving a long entry:

1. Desk mode must allow new entries.
2. Required fields must be present.
3. Instrument characteristics must satisfy minimum price, liquidity, stop distance, reward-to-risk thresholds, bid-ask spread, delta constraints, expiry windows, and underlying-symbol rules.
4. The position must not already be held.
5. Daily entry and maximum position counts must permit the trade.
6. Sector concentration must remain within limits.
7. Sizing must respect risk budget, position cap, gross exposure cap, available cash, and regime-dependent caps.
8. Options are sized in contracts from premium budget with additional name, daily new-option, and total-premium constraints.
9. Sells of held positions are approved up to the held quantity.
10. Calendar overlays can block new entries regardless of other approvals.

Validation criteria used by the tests include:

| Scenario | Expected Behavior |
|---|---|
| Reward-to-risk too low | Veto with reward-to-risk reason |
| Stop distance outside allowed range | Veto with stop-distance reason |
| Price below minimum | Veto with minimum-price reason |
| Low average dollar volume | Veto with dollar-volume reason |
| Missing required fields | Veto with missing-fields reason |
| Selling without a held long | Veto unless shorting is enabled |
| Already holding the symbol | Veto add-to-position request |
| Daily entry limit reached | Veto with daily-new-entry-limit reason |
| Sector limit exceeded | Veto with sector-limit reason |
| Exposure cap binding | Approved shares reduced and marked with `exposure_cap` |
| Position cap binding | Approved shares reduced and marked with `position_cap` |
| Kill switch active | No new entries; flatten-all flag set |
| Reduced mode | Size factor halves the risk budget |
| Options disabled | Veto with options-disabled reason |
| Premium per trade too high | Veto with premium-per-trade reason |
| Total premium exceeded | Veto with total-premium reason |
| Wide bid-ask spread | Veto with spread reason |
| Far out-of-the-money option | Veto with delta reason |
| Expiry too near | Veto with days-to-expiry reason |
| Underlying not on allowed list | Veto with underlying-list reason |
| Calendar blackout | Veto with calendar-blackout reason |
| Gross-factor overlay | Exposure cap binds more aggressively |

The audit command validates that every recorded fill corresponds to an approved order. The test expects zero breaches for matching fills and two breaches for mismatched quantities and unknown symbols.

```mermaid
flowchart TD
    Entry["Order proposal"] --> ModeCheck{"Desk allows new entries?"}
    ModeCheck -->|No| VetoMode["Veto: desk mode"]
    ModeCheck -->|Yes| FieldCheck["Validate required fields"]
    FieldCheck -->|Missing| VetoFields["Veto: missing fields"]
    FieldCheck -->|Present| InstrumentCheck["Price, liquidity, stop, R:R"]
    InstrumentCheck -->|Invalid| VetoInstrument["Veto: instrument checks"]
    InstrumentCheck -->|Valid| PositionCheck["Not already held"]
    PositionCheck -->|Held| VetoHeld["Veto: already held"]
    PositionCheck -->|New| LimitsCheck["Daily entries, max positions, sector limit"]
    LimitsCheck -->|Exceeded| VetoLimits["Veto: limit exceeded"]
    LimitsCheck -->|Allowed| Size["Compute risk-sized shares or contracts"]
    Size --> Caps["Apply position, exposure, cash, and premium caps"]
    Caps --> Approve["Approve final shares or contracts"]
```

**Diagram sources**
- [risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [test_scripts.py:31-200](file://tests/test_scripts.py#L31-L200)

**Section sources**
- [test_scripts.py:31-200](file://tests/test_scripts.py#L31-L200)

### Trade Journal Operations
The journal treats every event as append-only:

- Decisions are written to per-day `decisions.jsonl`.
- Fills are written to per-day `fills.jsonl`.
- Equity snapshots are appended to `equity.csv`.
- Metrics compute return series, drawdown, volatility, Sharpe-like statistics, and fill counts.
- Dashboard generation escapes user-supplied text and renders an SVG polyline chart.
- Day queries reconstruct decisions and fills for a specific date.

The test exercises:

- Logging a plan decision with structured conviction data
- Logging a buy fill
- Recording equity at multiple values across phases
- Verifying final equity equals the last snapshot
- Confirming fill count equals one
- Confirming maximum drawdown equals one percent relative to the starting equity
- Generating an HTML dashboard containing escaped `<AAA>` text and a polyline element
- Querying the day’s first decision and first fill

```mermaid
classDiagram
    class Journal {
        +DECISIONS_JSONL
        +FILLS_JSONL
        +EQUITY_CSV
        +START_EQUITY
        +now()
        +day_dir(date)
        +append_jsonl(path, obj)
        +read_jsonl(path)
        +read_equity()
        +compute_metrics()
        +cmd_dashboard(args)
    }

    class Metrics {
        +equity
        +total_return_pct
        +max_drawdown_pct
        +daily_returns_pct
        +fills
        +points
    }

    class Dashboard {
        +svg_line(values)
        +html_document(metrics, equity_points)
    }

    Journal --> Metrics : "computes"
    Journal --> Dashboard : "generates"
```

**Diagram sources**
- [journal.py](file://skills/trade-journal/scripts/journal.py)
- [test_scripts.py:220-243](file://tests/test_scripts.py#L220-L243)

**Section sources**
- [test_scripts.py:220-243](file://tests/test_scripts.py#L220-L243)

### Market Session Calculations
The session clock computes phase, holiday status, half-day behavior, pre-holiday flags, competition-window membership, and trading-date normalization. Tests cover:

- Open phase with correct minutes-since-open calculation
- Weekend closed reason
- Thanksgiving as a non-trading day
- Half-day close and last-session flag
- After-close phase after market hours
- Pre-holiday detection for the day before Thanksgiving
- Correct trading-date normalization from any timezone input

```mermaid
flowchart TD
    Input["ISO timestamp with offset"] --> Convert["Convert to America/New_York"]
    Convert --> Date["Extract trading date"]
    Date --> TradingDay{"Weekday < 5<br/>and not holiday?"}
    TradingDay -->|No| Closed["Phase = closed"]
    TradingDay -->|Yes| Compare["Compare now with open/close times"]
    Compare --> BeforeOpen["Before open"]
    Compare --> DuringOpen["Between open and close"]
    Compare --> AfterClose["After close"]
    BeforeOpen --> PreMarket["Phase = pre_market"]
    DuringOpen --> Open["Phase = open"]
    AfterClose --> After["Phase = after_close"]
    Open --> Minutes["Compute minutes since open / minutes to close"]
```

**Diagram sources**
- [session.py](file://skills/market-calendar/scripts/session.py)
- [test_scripts.py:204-219](file://tests/test_scripts.py#L204-L219)

**Section sources**
- [test_scripts.py:204-219](file://tests/test_scripts.py#L204-L219)

### Telegram Notification Fallback
The notify script is intentionally resilient: it prints a “not sent” message when credentials are missing and never raises an exception that would break a trading run. The test verifies this behavior by removing `TELEGRAM_BOT_TOKEN` from the environment.

**Section sources**
- [test_scripts.py:245-247](file://tests/test_scripts.py#L245-L247)
- [notify.py](file://skills/telegram-notify/scripts/notify.py)

### Dashboard Acceptance Tests
The Node.js test suite validates the dashboard pipeline by importing `summarizeSession`, `assemble`, `createDeskService`, and `createHandler` directly from the implementation. It does not start a web server or connect to real services.

Key test categories:

| Category | What Is Verified |
|---|---|
| Number parsing | Null, undefined, empty string, NaN, and Infinity become unavailable; string zero stays zero |
| Broker identification | Only the exact paper account and confirmed account-list response produce broker data |
| Security filtering | Live-account tools and order mutations are excluded from financial summaries |
| Broker error handling | Failed results and unknown statuses are not treated as successful empty snapshots |
| Position lifecycle | Latest verified empty positions clear older holdings |
| Financial semantics | Realized P&L, day P&L, and unrealized P&L are not invented from incomplete data |
| Order history | Unknown statuses remain raw; partial pagination is flagged; filtered queries preserve previously observed orders |
| Redaction | Raw tool arguments, model thinking, bearer tokens, and secret-bearing JSON are removed from logs and summaries |
| Drawdown observation | Only equity at or before the broker observation is used |
| Journal timestamps | Invalid timestamps are skipped while valid ones remain |
| Log truncation | Long logs are truncated but retain first and last entries |
| Cloud transport | Requests fail before network access without making calls |
| Handler identity | Unauthenticated requests receive 401; malformed context receives 403; writes receive 405; invalid URLs receive 404 |
| Site isolation | Another site context cannot read challenge data |
| Concurrency | Concurrent dashboard requests share one refresh and cached responses |
| Failure resilience | Upstream failures preserve stale timestamps and avoid leaking errors |
| Retry behavior | Missing session-log cache entries are retried after partial failure |

```mermaid
sequenceDiagram
    participant Test as "test_dashboard.mjs"
    participant Desk as "desk.mjs"
    participant Handler as "handler.mjs"
    participant Cloud as "cloud-agents.mjs"
    participant FakeHTTP as "Fake fetch/request"

    Test->>Desk: summarizeSession + assemble
    Desk->>FakeHTTP: Fetch sessions/events (mocked)
    FakeHTTP-->>Desk: Event pages
    Desk-->>Test: Summarized dashboard

    Test->>Handler: Request with x-qoder-user-context
    Handler->>Cloud: Identity verification
    Cloud-->>Handler: Reject or accept
    Handler-->>Test: 401/403/405/404 or success

    Test->>Desk: createDeskService.get()
    Desk->>FakeHTTP: Refresh once per call group
    FakeHTTP-->>Desk: Stale or fresh data
    Desk-->>Test: Cached dashboard
```

**Diagram sources**
- [test_dashboard.mjs:1-132](file://tests/test_dashboard.mjs#L1-L132)
- [desk.mjs](file://functions/desk.mjs)
- [handler.mjs](file://functions/handler.mjs)
- [cloud-agents.mjs](file://functions/cloud-agents.mjs)

**Section sources**
- [test_dashboard.mjs:20-132](file://tests/test_dashboard.mjs#L20-L132)

### Acceptance Log Format
The acceptance CSV records manual or hybrid checks that cannot be fully automated in this repository. Columns include:

| Column | Meaning |
|---|---|
| Layer | Environment category such as Control plane, Browser, Local, Hosted runtime, Assets, Visual, or Isolation |
| Check | Human-readable description of the acceptance step |
| Status | `passed`, `pending`, or another outcome marker |
| Target release or artifact | Commit, URL, service endpoint, or related identifier |
| Time UTC | Timestamp of the acceptance run |
| Evidence or blocker | Result details, expected behaviors, known limitations, or blockers |

Example rows show published control-plane operations, local build passes, browser programmatic checks, credential scanning results, and pending items that require authenticated hosted environments or native pointer validation.

**Section sources**
- [dashboard-acceptance.csv:1-27](file://tests/dashboard-acceptance.csv#L1-L27)

## Test Data Management
The suite uses deterministic fixtures rather than live data.

### Portfolio and Order Fixtures
Equity portfolios are written as JSON objects containing equity, cash, and positions. Orders are built through the `order` helper, which supplies defaults for side, setup, thesis, invalidation, and average dollar volume. Option orders add `is_option`, `bid`, `ask`, `delta`, `open_interest`, and `underlying_price`.

Examples covered by tests:

| Fixture Type | Purpose |
|---|---|
| Empty portfolio | Exercise initial NORMAL mode and full risk budget |
| Partially filled portfolio | Exercise regime-dependent exposure caps |
| Full Tech sector portfolio | Exercise sector concentration limits |
| Held positions with sell orders | Exercise sell-side approval capped at held quantity |
| Option orders with varying premiums | Exercise contract sizing, name caps, daily new-option limits, and total premium |
| Disabled-options configuration | Exercise options-disabled veto via overridden `risk_limits.json` |

### Journal Fixtures
The journal tests create real filesystem state under `DESK_HOME`:

- One decision with structured conviction data
- One buy fill
- Three equity snapshots spanning growth and drawdown
- Generated HTML dashboard output
- Per-day query result

### Session Fixtures
The session tests pass explicit ISO timestamps with offsets to exercise:

- Normal trading-day open phase
- Weekend closed state
- Half-day close
- After-close phase
- Pre-holiday detection

### Dashboard Fixtures
The dashboard tests construct synthetic event sequences using `pair`, `verified`, and `summary`. Events simulate:

- Account listing and cash information
- Position lists
- Order history with pagination
- Tool-use events
- Model thinking and messages
- Journal decisions with mixed timestamp validity
- Long log streams

These fixtures ensure deterministic behavior without connecting to Moomoo, Qoder, Firestore, or any production API.

**Section sources**
- [test_scripts.py:31-247](file://tests/test_scripts.py#L31-L247)
- [test_dashboard.mjs:6-18](file://tests/test_dashboard.mjs#L6-L18)

## Validation Criteria
The suite enforces several classes of invariants.

### Risk Gate Invariants
- Fresh state starts in NORMAL mode with new entries allowed.
- Position sizing respects risk budget, maximum position percentage, gross exposure, and cash.
- Veto reasons identify the first failing constraint.
- Regime caps reduce allowable gross exposure.
- Sells of held positions are approved up to the held quantity.
- Four daily stop-outs halt trading for the day and reset the next day.
- Daily loss halts trigger HALT_DAY.
- Peak drawdown triggers REDUCED mode with a size factor.
- Larger peak drawdown triggers KILLED mode until resume.
- Pause transitions override normal mode.
- Calendar blackouts veto new entries.
- Audit mismatches return nonzero exit codes with breach details.

### Journal Invariants
- Final equity equals the last recorded equity snapshot.
- Fill count matches recorded fills.
- Maximum drawdown is computed from equity snapshots.
- Dashboard HTML contains escaped user text and SVG polyline elements.
- Per-day queries return both decisions and fills.

### Dashboard Invariants
- Invalid numbers become unavailable without creating false zeros.
- Broker data requires exact account identification.
- Live-account tools and order mutations are excluded from financial data.
- Failed broker results do not produce successful empty snapshots.
- Latest verified empty positions clear earlier holdings.
- Financial metrics are derived only from observed data.
- Unknown order statuses remain raw and paginated history is marked partial.
- Logs redact secrets, tokens, raw tool arguments, and model reasoning.
- Invalid journal timestamps are skipped.
- Cloud transport rejects requests before network access.
- Handler rejects unauthenticated, malformed, write, and invalid requests.
- Alternate site contexts cannot read challenge data.
- Concurrent dashboard requests share one refresh.
- Upstream failures preserve stale timestamps.
- Missing session-log cache entries are retried.

### Deployment Configuration Invariants
- Scanner and checker deployments use the `desk-lead` agent.
- Cron schedules target November 20 across all hours in the specified range.
- Scheduled minutes are unique and exclude prohibited intervals.
- All expected deployment names are present.

**Section sources**
- [test_scripts.py:31-273](file://tests/test_scripts.py#L31-L273)
- [test_dashboard.mjs:20-132](file://tests/test_dashboard.mjs#L20-L132)

## Performance Considerations
The offline tests prioritize determinism and reliability over load testing:

- Subprocess invocation avoids shared interpreter state between Python scripts.
- Temporary directories prevent filesystem pollution.
- No real network calls occur in the script-level tests.
- Dashboard tests import functions directly and mock HTTP/fetch behavior.
- Event sequences are small and constructed inline.
- Concurrency tests assert that duplicate refreshes are deduplicated.
- Stale-cache tests assert that upstream failures do not repeatedly call the network.

Optimization opportunities include:

- Reusing fixture objects where construction cost matters.
- Grouping related assertions to reduce subprocess overhead.
- Using parameterized test frameworks if either suite grows beyond manual assertions.
- Extracting shared event factories for complex dashboard scenarios.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Python Test Failures and Fixes

| Symptom | Likely Cause | Diagnostic Step | Fix |
|---|---|---|---|
| Risk gate returns unexpected veto | Portfolio or order fixture is incomplete | Print the approved/vetoed JSON from the failing assertion | Add missing fields such as `thesis`, `invalidation`, `setup`, `sector`, `bid`, `ask`, `delta`, or `underlying_price` |
| Risk gate rejects sells | Symbol is not held or shorting is disabled | Check existing positions and expected held quantity | Ensure portfolio contains the target position |
| Journal metrics show wrong drawdown | Equity snapshots are missing or out of order | Inspect `equity.csv` under the temporary `DESK_HOME` | Record enough snapshots so the closing value reflects the intended drawdown |
| Dashboard lacks chart elements | Fewer than two equity points | Add multiple equity snapshots | Include at least two values |
| Session phase is wrong | Timezone offset does not match New York expectations | Verify ISO timestamp includes correct offset | Use explicit `-05:00` or `-04:00` timestamps |
| Telegram notify raises an error | Credentials accidentally inherited from environment | Check whether `TELEGRAM_BOT_TOKEN` exists | Let the runner remove it or run in a clean environment |
| Audit fails unexpectedly | Fill quantity or symbol does not match approval | Inspect approved and fills fixtures | Align fill `qty` and `symbol` with the corresponding approval |
| Setup deployment test fails | Cron schedule or agent name changed | Inspect `setup.py` DEPLOYMENTS | Match the expected agent, month, day, weekday, and minute patterns |

### Common Dashboard Test Failures and Fixes

| Symptom | Likely Cause | Diagnostic Step | Fix |
|---|---|---|---|
| Broker data appears for wrong account | Test did not include the exact paper account or account-list confirmation | Inspect the simulated events and `acc_id` | Add `sim_trade_account_list` with the correct account |
| Financial metrics contain invented P&L | Test assumed realized, day, or unrealized P&L from incomplete data | Check which broker events were included | Remove assumptions about missing P&L fields |
| Secrets appear in logs | Tool argument, model thinking, or order note contains sensitive data | Inspect `s.logs` or assembled dashboard JSON | Redact secrets in test fixtures or verify the cleaner removes them |
| Cloud transport makes real requests | Fake fetch was not installed correctly | Count fake calls or inspect error output | Ensure `fetchImpl` or request replacement is applied before the first request |
| Handler accepts unauthorized requests | Identity header or site context is malformed | Inspect request headers and context payload | Use a properly base64url-encoded context with matching `site_id` |
| Stale cache is lost after failure | Service replaced fetchedAt on error | Inspect assembled dashboard fields | Preserve the original `fetchedAt` when upstream retrieval fails |
| Concurrent requests refresh twice | Caching is not sharing the refresh promise | Inspect call counter | Ensure `get()` returns the same cached dashboard for concurrent calls |

### Debugging Techniques

1. **Inspect subprocess output**: Modify `run` temporarily to print stderr when failures occur.
2. **Print intermediate JSON**: Call `gate("check", ...)` and inspect the returned dictionary before assertions.
3. **List temporary state**: Under the temporary `DESK_HOME`, inspect `state/risk_state.json`, `journal/equity.csv`, and per-day JSONL files.
4. **Pin timestamps**: Always pass `--date` to the risk gate and `--now` to the session script to avoid system-clock drift.
5. **Isolate dashboard failures**: Temporarily disable pagination or queueing logic in the event sequence to identify whether the issue is signature verification, event replay, or message forwarding.
6. **Use deterministic environments**: Clear `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and other network-related environment variables before running tests.
7. **Trace fake calls**: For dashboard tests, increment counters inside fake request handlers to verify how many times and in what order dependencies are called.
8. **Validate acceptance records**: Treat `pending` acceptance rows as known gaps rather than failures; they indicate checks that require authenticated hosted environments or native pointer capabilities.

**Section sources**
- [test_scripts.py:11-30](file://tests/test_scripts.py#L11-L30)
- [test_scripts.py:245-273](file://tests/test_scripts.py#L245-L273)
- [test_dashboard.mjs:80-132](file://tests/test_dashboard.mjs#L80-L132)

## Extending the Suite
Follow these patterns when adding tests:

### Adding a Risk Gate Scenario
1. Create a portfolio fixture representing the desired book state.
2. Build order(s) using `order` or an option helper.
3. Invoke `gate("check", ...)` with the appropriate regime and date.
4. Assert both approved outcomes and veto reasons.
5. If state changes matter, persist state using `record` or `pause`/`resume` before the next check.

### Adding a Journal Scenario
1. Use the journal CLI through `run(JOURNAL, ...)`.
2. Write decisions, fills, and equity snapshots in the intended chronological order.
3. Assert metrics and generated outputs rather than only success messages.
4. Keep user text deterministic so dashboard escaping remains predictable.

### Adding a Session Scenario
1. Construct an ISO timestamp with an explicit offset.
2. Assert phase, trading date, half-day flags, and closed reasons together.
3. Avoid relying on the current system time.

### Adding a Dashboard Scenario
1. Construct event pairs using `pair` or extend the helper for domain-specific tools.
2. Include `verified()` when broker data is relevant.
3. Assert structured summary fields rather than rendered HTML.
4. Mock network behavior through `request`, `fetchImpl`, or fake HTTP implementations.
5. Cover passing, failing, partial, and idempotent paths.

### Adding an Acceptance Entry
1. Choose the most appropriate layer.
2. Describe the check clearly.
3. Record a target artifact or URL.
4. Capture evidence or explain why the check is pending.
5. Update the status only after reproducible evidence exists.

### Best Practices for Reliability
- Inject deterministic inputs instead of reading global state.
- Prefer parsed JSON assertions over string matching.
- Mock external dependencies explicitly.
- Keep timestamps explicit.
- Fail loudly with descriptive assertions.
- Cover both passing and failing cases for each rule.
- Do not mix unrelated features in a single test function.
- Treat acceptance logs as evidence, not substitutes for automated assertions.

**Section sources**
- [test_scripts.py:11-30](file://tests/test_scripts.py#L11-L30)
- [test_scripts.py:31-273](file://tests/test_scripts.py#L31-L273)
- [test_dashboard.mjs:6-18](file://tests/test_dashboard.mjs#L6-L18)
- [dashboard-acceptance.csv:1-27](file://tests/dashboard-acceptance.csv#L1-L27)

## Conclusion
The testing framework provides comprehensive offline coverage for the trading desk’s core logic and dashboard pipeline. Python tests isolate business rules from external systems by using subprocess execution, temporary filesystem state, explicit timestamps, and carefully constructed fixtures. Node tests isolate dashboard assembly, security filtering, identity handling, and caching behavior behind mocked HTTP interfaces. The acceptance CSV records hybrid checks that require browser, hosted, or native environments.

Extending the suite should follow the established patterns: inject deterministic inputs, assert structured outputs, isolate filesystem and network state, mock external dependencies, avoid clocks and mutable globals, and keep acceptance evidence separate from automated assertions. This keeps the suite reliable across environments while still documenting operational reality.

[No sources needed since this section summarizes without analyzing specific files]