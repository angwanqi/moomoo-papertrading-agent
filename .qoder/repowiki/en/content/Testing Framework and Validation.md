# Testing Framework and Validation

<cite>
**Referenced Files in This Document**
- [test_scripts.py](file://tests/test_scripts.py)
- [risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [journal.py](file://skills/trade-journal/scripts/journal.py)
- [session.py](file://skills/market-calendar/scripts/session.py)
- [notify.py](file://skills/telegram-notify/scripts/notify.py)
- [test_relay.py](file://relay/test_relay.py)
- [main.py](file://relay/main.py)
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
10. [Appendices](#appendices)

## Introduction
This document explains the offline testing framework for the Moomoo paper-trading desk. The suite validates four core scripts without live broker, Telegram, Qoder, or database connections:

- Risk gate sizing and approval logic
- Trade journal append-only operations, metrics, and dashboard generation
- US market session clock behavior
- Telegram notification fallback when credentials are absent
- Relay webhook routing between Telegram and Qoder using fully mocked external services

The primary entry point is `python3 tests/test_scripts.py`. A separate relay test suite exercises HTTP webhooks, signature verification, pagination, and state persistence through fake modules.

**Section sources**
- [README.md:7-12](file://README.md#L7-L12)
- [test_scripts.py:1-10](file://tests/test_scripts.py#L1-L10)
- [test_relay.py:1-5](file://relay/test_relay.py#L1-L5)

## Project Structure
The testing strategy is split across two layers:

| Layer | Purpose | Main file |
|---|---|---|
| Script-level offline tests | Validate CLI commands, JSON output, filesystem state, and business rules | `tests/test_scripts.py` |
| Relay integration-style tests | Validate HTTP endpoints, security, event replay, and mock storage | `relay/test_relay.py` |

```mermaid
graph TB
    TestScripts["tests/test_scripts.py"]
    RiskGate["skills/risk-gate/scripts/risk_gate.py"]
    Journal["skills/trade-journal/scripts/journal.py"]
    Session["skills/market-calendar/scripts/session.py"]
    Notify["skills/telegram-notify/scripts/notify.py"]
    TestRelay["relay/test_relay.py"]
    RelayMain["relay/main.py"]

    TestScripts --> RiskGate
    TestScripts --> Journal
    TestScripts --> Session
    TestScripts --> Notify
    TestRelay --> RelayMain
```

**Diagram sources**
- [test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)
- [main.py](file://relay/main.py)

**Section sources**
- [README.md:13-29](file://README.md#L13-L29)
- [test_scripts.py:1-10](file://tests/test_scripts.py#L1-L10)

## Core Components
The offline test suite covers these components:

### Risk Gate
The risk gate determines desk mode, approves or vetoes order proposals, records daily events, reconciles fills against approvals, and supports pause/resume/kill controls. Tests exercise:

- Initial NORMAL status from a fresh equity value
- Position sizing capped by risk budget, maximum position percentage, gross exposure, and cash
- Veto reasons including reward-to-risk, stop distance, minimum price, liquidity, missing fields, already held positions, sector limits, daily entry limits, and sell-side constraints
- Regime-dependent exposure caps
- Sell orders always approved up to held quantity
- Daily stop-out halts and next-day reset
- Drawdown-based REDUCED and KILLED modes
- Manual pause and resume transitions
- Audit validation that every fill matches an approval

### Trade Journal
The journal writes decisions, fills, and equity snapshots under `$DESK_HOME/journal`. Tests validate:

- Decision logging with agent, type, symbol, text, and structured data
- Fill logging with side, quantity, price, and note
- Equity snapshots across phases
- Metrics computation including equity, fill count, and maximum drawdown
- HTML dashboard generation containing escaped decision text and SVG polyline chart elements
- Per-day query returning decisions and fills

### Market Session Clock
The session script computes trading-phase information for New York time, holidays, half days, and competition window boundaries. Tests assert:

- Pre-market and open phases with correct minutes since open
- Non-trading days such as weekends and Thanksgiving
- Half-day close timing and last-session flags
- After-close phase and weekend closed reason

### Telegram Notification Fallback
The notify script exits successfully even without network access or credentials. Tests confirm that missing `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID` produces a “not sent” message instead of raising an error.

### Relay Webhook Routing
The relay test replaces Firestore, Telegram, and Qoder HTTP calls with in-memory fakes. It validates:

- Telegram secret verification
- Ignoring messages from non-owner chats
- Forwarding owner messages to Qoder
- Signature and timestamp validation for Qoder webhooks
- Event pagination and cursor persistence
- Duplicate delivery idempotency
- Queueing during busy sessions

**Section sources**
- [test_scripts.py:11-167](file://tests/test_scripts.py#L11-L167)
- [risk_gate.py:1-120](file://skills/risk-gate/scripts/risk_gate.py#L1-L120)
- [journal.py:1-120](file://skills/trade-journal/scripts/journal.py#L1-L120)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)

## Architecture Overview
The test runner uses subprocess calls to execute each script in isolation. State is isolated under a temporary directory controlled by `DESK_HOME`, ensuring deterministic results across runs.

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
- [risk_gate.py:1-120](file://skills/risk-gate/scripts/risk_gate.py#L1-L120)
- [journal.py:1-120](file://skills/trade-journal/scripts/journal.py#L1-L120)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)

## Detailed Component Analysis

### Offline Test Runner Strategy
The runner performs three key isolation steps:

1. **Process isolation**: Each script is invoked via `subprocess.run`, so environment variables, working directory, and process state do not leak.
2. **Filesystem isolation**: `tempfile.mkdtemp()` creates a fresh directory tree, and `DESK_HOME` points risk gate and journal state there.
3. **Credential removal**: The runner explicitly removes `TELEGRAM_BOT_TOKEN` from the inherited environment, forcing the notify script into its safe no-op path.

Helper functions simplify repeated operations:

| Helper | Purpose |
|---|---|
| `run` | Execute a script with captured stdout/stderr and optional failure handling |
| `gate` | Parse JSON output from the risk gate |
| `write` | Create JSON fixture files under the temporary workspace |
| `order` | Build a standardized long order proposal with default metadata |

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
    RunNotify --> Pass["All tests passed"]
```

**Diagram sources**
- [test_scripts.py:11-167](file://tests/test_scripts.py#L11-L167)

**Section sources**
- [test_scripts.py:1-30](file://tests/test_scripts.py#L1-L30)

### Risk Gate Validation
The risk gate evaluates multiple independent gates before approving a long entry:

1. Desk mode must allow new entries.
2. Required fields must be present.
3. Instrument characteristics must satisfy minimum price, liquidity, stop distance, and reward-to-risk thresholds.
4. The position must not already be held.
5. Daily entry and maximum position counts must permit the trade.
6. Sector concentration must remain within limits.
7. Sizing must respect risk budget, position cap, gross exposure cap, and available cash.
8. Sells of held positions are approved up to the held quantity.

Validation criteria used by the tests include:

| Scenario | Expected Behavior |
|---|---|
| Reward-to-risk too low | Veto with reward-to-risk reason |
| Stop distance outside allowed range | Veto with stop-distance reason |
| Price below minimum | Veto with minimum-price reason |
| Low average dollar volume | Veto with liquidity reason |
| Missing required fields | Veto with missing-fields reason |
| Selling without a held long | Veto unless shorting is enabled |
| Already holding the symbol | Veto add-to-position request |
| Daily entry limit reached | Veto with daily-new-entry-limit reason |
| Sector limit exceeded | Veto with sector-limit reason |
| Exposure cap binding | Approved shares reduced and marked with `exposure_cap` |
| Position cap binding | Approved shares reduced and marked with `position_cap` |
| Kill switch active | No new entries; flatten-all flag set |
| Reduced mode | Size factor halves the risk budget |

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
    LimitsCheck -->|Allowed| Size["Compute risk-sized shares"]
    Size --> Caps["Apply position, exposure, and cash caps"]
    Caps --> Approve["Approve final shares"]
```

**Diagram sources**
- [risk_gate.py:80-200](file://skills/risk-gate/scripts/risk_gate.py#L80-L200)
- [test_scripts.py:31-115](file://tests/test_scripts.py#L31-L115)

**Section sources**
- [risk_gate.py:1-200](file://skills/risk-gate/scripts/risk_gate.py#L1-L200)
- [test_scripts.py:31-115](file://tests/test_scripts.py#L31-L115)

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
- [journal.py:1-180](file://skills/trade-journal/scripts/journal.py#L1-L180)

**Section sources**
- [journal.py:1-180](file://skills/trade-journal/scripts/journal.py#L1-L180)
- [test_scripts.py:136-153](file://tests/test_scripts.py#L136-L153)

### Market Session Calculations
The session clock computes phase, holiday status, half-day behavior, and competition-window membership. Tests cover:

- Open phase with correct minutes-since-open calculation
- Weekend closed reason
- Thanksgiving as a non-trading day
- Half-day close and last-session flag
- After-close phase after market hours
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
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [test_scripts.py:117-134](file://tests/test_scripts.py#L117-L134)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [test_scripts.py:117-134](file://tests/test_scripts.py#L117-L134)

### Telegram Relay Message Processing
The notify script is intentionally resilient: it prints a “not sent” message when credentials are missing and never raises an exception that would break a trading run. The test verifies this behavior by removing `TELEGRAM_BOT_TOKEN` from the environment.

For more complex routing, the relay test suite mocks:

| External Service | Mock Strategy |
|---|---|
| Google Cloud Firestore | In-memory dictionary with fake `Client`, `CollectionReference`, and `DocumentReference` objects |
| Telegram HTTP API | Fake POST responses recording sent messages |
| Qoder HTTP API | Fake POST/GET handlers recording events and supporting pagination |
| Request library | `requests.post` and `requests.get` replaced with fake implementations |

```mermaid
sequenceDiagram
    participant Client as "Telegram/Qoder Caller"
    participant Relay as "relay/main.py"
    participant FakeStore as "In-memory Firestore"
    participant FakeTG as "Fake Telegram"
    participant FakeQ as "Fake Qoder"

    Client->>Relay: POST /telegram
    Relay->>Relay: Verify secret and chat ownership
    Relay->>FakeQ: POST session events
    FakeQ-->>Relay: Acknowledge event
    Relay->>FakeStore: Update cursor
    Relay->>FakeTG: Send message if needed

    Client->>Relay: POST /qoder
    Relay->>Relay: Verify signature and timestamp
    Relay->>FakeStore: Load cursor
    Relay->>FakeQ: GET paginated events
    FakeQ-->>Relay: Event pages
    Relay->>FakeTG: Forward agent messages
```

**Diagram sources**
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)
- [main.py](file://relay/main.py)

**Section sources**
- [notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)
- [test_scripts.py:154-167](file://tests/test_scripts.py#L154-L167)
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)

## Dependency Analysis
The test suite has clear layering and minimal coupling:

| Dependency Direction | Meaning |
|---|---|
| `test_scripts.py` → `risk_gate.py` | Validates CLI arguments, JSON output, and state persistence |
| `test_scripts.py` → `journal.py` | Validates append-only logs, metrics, and generated HTML |
| `test_scripts.py` → `session.py` | Validates timezone-aware market clock |
| `test_scripts.py` → `notify.py` | Validates graceful degradation without credentials |
| `test_relay.py` → `main.py` | Replaces all real dependencies and asserts endpoint behavior |
| `test_relay.py` → fake Firestore | Avoids GCP dependency |
| `test_relay.py` → fake HTTP | Avoids Telegram and Qoder network calls |

```mermaid
graph LR
    TestScripts["tests/test_scripts.py"]
    TestRelay["relay/test_relay.py"]
    RiskGate["risk_gate.py"]
    Journal["journal.py"]
    Session["session.py"]
    Notify["notify.py"]
    RelayMain["relay/main.py"]
    FakeFirestore["Fake Firestore"]
    FakeHTTP["Fake HTTP"]

    TestScripts --> RiskGate
    TestScripts --> Journal
    TestScripts --> Session
    TestScripts --> Notify
    TestRelay --> RelayMain
    TestRelay --> FakeFirestore
    TestRelay --> FakeHTTP
```

**Diagram sources**
- [test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)

**Section sources**
- [test_scripts.py:1-167](file://tests/test_scripts.py#L1-L167)
- [test_relay.py:1-200](file://relay/test_relay.py#L1-L200)

## Performance Considerations
The offline tests are designed for speed and determinism rather than load testing:

- Subprocess invocation avoids shared interpreter state between scripts.
- Temporary directories prevent filesystem pollution.
- No real network calls occur in the script-level tests.
- The relay tests use small in-memory collections and tiny page sizes to exercise pagination quickly.
- JSON fixtures are constructed inline, avoiding expensive I/O.

Optimization opportunities include:

- Reusing fixture objects where construction cost matters.
- Grouping related assertions to reduce subprocess overhead.
- Using parameterized test frameworks such as `pytest` if the suite grows beyond manual `assert` statements.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Test Failures and Fixes

| Symptom | Likely Cause | Diagnostic Step | Fix |
|---|---|---|---|
| Risk gate returns unexpected veto | Portfolio or order fixture is incomplete | Print the approved/vetoed JSON from the failing assertion | Add missing fields such as `thesis`, `invalidation`, `setup`, or `sector` |
| Risk gate rejects sells | Symbol is not held or shorting is disabled | Check existing positions and expected held quantity | Ensure portfolio contains the target position |
| Journal metrics show wrong drawdown | Equity snapshots are missing or out of order | Inspect `equity.csv` under the temporary `DESK_HOME` | Record enough snapshots so the closing value reflects the intended drawdown |
| Dashboard lacks chart elements | Fewer than two equity points | Add multiple equity snapshots | Include at least two values |
| Session phase is wrong | Timezone offset does not match New York expectations | Verify ISO timestamp includes correct offset | Use explicit `-05:00` or `-04:00` timestamps |
| Telegram notify raises an error | Credentials accidentally inherited from environment | Check whether `TELEGRAM_BOT_TOKEN` exists | Let the runner remove it or run in a clean environment |
| Relay test imports fail | Fake modules were not installed before import | Ensure fake modules replace `google.cloud.firestore` and `requests` | Move module replacement before importing `main` |
| Relay webhook rejected | Secret, chat ID, signature, or timestamp mismatch | Inspect fake request headers and stored cursor | Match the hardcoded secret and chat ID used by the test helpers |

### Debugging Techniques

1. **Inspect subprocess output**: Modify `run` temporarily to print stderr when failures occur.
2. **Print intermediate JSON**: Call `gate("check", ...)` and inspect the returned dictionary before assertions.
3. **List temporary state**: Under the temporary `DESK_HOME`, inspect `state/risk_state.json`, `journal/equity.csv`, and per-day JSONL files.
4. **Pin timestamps**: Always pass `--date` to the risk gate and `--now` to the session script to avoid system-clock drift.
5. **Isolate relay failures**: Temporarily disable pagination or queueing logic in the relay test to identify whether the issue is signature verification, event replay, or message forwarding.
6. **Use deterministic environments**: Clear `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and other network-related environment variables before running tests.

**Section sources**
- [test_scripts.py:11-30](file://tests/test_scripts.py#L11-L30)
- [test_scripts.py:154-167](file://tests/test_scripts.py#L154-L167)
- [test_relay.py:1-60](file://relay/test_relay.py#L1-L60)

## Conclusion
The testing framework provides comprehensive offline coverage for the trading desk’s core logic. It isolates business rules from external systems by using subprocess execution, temporary filesystem state, explicit timestamps, and carefully constructed fixtures. The risk gate tests validate safety-critical approval and sizing logic, the journal tests validate append-only integrity and derived metrics, the session tests validate timezone-aware market timing, and the relay tests validate secure webhook routing with fully mocked infrastructure.

Extending the suite should follow the same patterns: inject deterministic inputs, assert structured outputs, isolate filesystem state, mock external dependencies, and avoid reliance on clocks, networks, or mutable global state.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### How to Run the Test Suite
Run the script-level tests:

```bash
python3 tests/test_scripts.py
```

Expected outcome:

- All assertions pass
- Final line prints `all tests passed`

Run the relay tests:

```bash
python3 relay/test_relay.py
```

Expected outcome:

- All relay assertions pass
- No real network requests are made
- Firestore state remains in memory only

**Section sources**
- [README.md:7-12](file://README.md#L7-L12)
- [test_scripts.py:1-10](file://tests/test_scripts.py#L1-L10)
- [test_relay.py:1-10](file://relay/test_relay.py#L1-L10)

### Interpreting Results
- A nonzero exit code means a subprocess failed or an assertion failed.
- Risk gate veto reasons explain why an order was rejected.
- Journal metrics provide performance summaries based on recorded equity snapshots.
- Session output shows exact phase, trading date, and competition-window membership.
- Telegram notify output indicates whether a message was skipped due to missing credentials.

**Section sources**
- [test_scripts.py:11-167](file://tests/test_scripts.py#L11-L167)

### Extending Tests for New Functionality
Follow these patterns:

1. **Add a helper**: If a repeated operation appears more than twice, create a helper like `order`, `write`, or `sess`.
2. **Inject fixtures**: Write JSON objects to the temporary directory instead of relying on global files.
3. **Assert structured output**: Prefer parsing JSON and asserting keys over printing strings.
4. **Mock external dependencies**: Replace network calls, databases, or third-party libraries with simple in-memory objects.
5. **Keep timestamps deterministic**: Use `--date` and `--now` arguments.
6. **Fail loudly**: Use explicit assertions so failures clearly identify the violated invariant.
7. **Cover edge cases**: For each rule, add at least one passing case and one failing case.

**Section sources**
- [test_scripts.py:11-30](file://tests/test_scripts.py#L11-L30)
- [test_relay.py:1-100](file://relay/test_relay.py#L1-L100)