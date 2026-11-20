# Market Session and Calendar Management

<cite>
**Referenced Files in This Document**
- [session.py](file://skills/market-calendar/scripts/session.py)
- [SKILL.md](file://skills/market-calendar/SKILL.md)
- [desk-lead.md](file://prompts/desk-lead.md)
- [trader.md](file://prompts/trader.md)
- [reviewer.md](file://prompts/reviewer.md)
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
This document explains the market session management sub-component that powers US equity session timing for the competition desk. The implementation is a small Python CLI tool that reports whether the market is open, how many minutes remain until close, whether today is a holiday or half-day, and whether the current date falls within the competition window or is the last scheduled session.

The component is designed to be timezone-aware by computing all trading times in America/New_York while still reporting Singapore time. It is consumed by the desk-lead coordinator, the trader execution agent, and the reviewer. Scheduled deployments fire at fixed New York times regardless of where the scheduler runs.

## Project Structure
The market calendar skill is intentionally compact:

| Path | Responsibility |
|---|---|
| `skills/market-calendar/scripts/session.py` | Session clock implementation and JSON output schema |
| `skills/market-calendar/SKILL.md` | Skill metadata and public contract for agents |
| `prompts/desk-lead.md` | Desk-lead coordination procedure using session state |
| `prompts/trader.md` | Trader execution rules gated by session phase and last-session logic |
| `prompts/reviewer.md` | End-of-day review gating based on closed-market state |
| `README.md` | Deployment schedule, timezone expectations, and operational notes |

```mermaid
graph TB
    Session["session.py<br/>Market session clock"] --> DeskLead["desk-lead.md<br/>Regime and delegation"]
    Session --> Trader["trader.md<br/>Execution and position management"]
    Session --> Reviewer["reviewer.md<br/>End-of-day reconciliation"]
    README["README.md<br/>Schedule and timezone policy"] --> Session
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [trader.md:1-77](file://prompts/trader.md#L1-L77)
- [reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [README.md:1-163](file://README.md#L1-L163)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [README.md:1-163](file://README.md#L1-L163)

## Core Components
The session clock exposes one command-line interface and returns one JSON object per invocation. Its responsibilities are:

1. Parse an optional `--now` argument so tests and deterministic runs can override system time.
2. Convert the effective time to America/New_York.
3. Determine whether the effective date is a weekday and not a holiday.
4. Compute the session open and close times, with 13:00 ET closes for half-days.
5. Classify the current phase as pre_market, open, after_close, or closed.
6. Report minutes since open and minutes to close only during the open phase.
7. Indicate whether the date is inside the competition window and whether it is the last session.
8. Print a single indented JSON payload.

Key data definitions in the implementation include:

| Definition | Meaning |
|---|---|
| `ET = ZoneInfo("America/New_York")` | Primary trading timezone |
| `SGT = ZoneInfo("Asia/Singapore")` | Reporting timezone for operators outside New York |
| `HOLIDAYS` | Closed dates such as Thanksgiving Day |
| `HALF_DAYS` | Dates that close early, such as the day after Thanksgiving |
| `WINDOW` | Competition start and end dates |
| `LAST_SESSION` | Final trading date used to suppress new entries |

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [SKILL.md:1-17](file://skills/market-calendar/SKILL.md#1-L17)

## Architecture Overview
At runtime, each agent calls `scripts/session.py`. The script does not persist state itself; instead, it computes state from the supplied or local time and prints structured JSON. Agents then make decisions based on fields like `phase`, `is_trading_day`, `minutes_to_close`, `is_half_day`, `in_competition_window`, and `is_last_session`.

```mermaid
sequenceDiagram
    participant Scheduler as "Scheduled Deployment"
    participant Agent as "Agent Process"
    participant Session as "session.py"
    participant SystemTime as "System Clock"
    
    Scheduler->>Agent: "Start agent run"
    Agent->>Session: "Run scripts/session.py [--now ISO]"
    Session->>SystemTime: "Read local time"
    Session->>Session: "Convert to America/New_York"
    Session->>Session: "Compute phase, holidays, half-day, minutes to close"
    Session-->>Agent: "JSON session state"
    Agent->>Agent: "Apply desk, execution, or review policy"
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [README.md:1-163](file://README.md#L1-L163)

## Detailed Component Analysis

### Timezone Handling
The implementation uses Python’s `zoneinfo.ZoneInfo` rather than string-based offsets. This avoids manual offset math and delegates leap-second and historical transition handling to the standard library.

- All trading calculations use the New York timezone.
- The input ISO timestamp may include any offset; it is converted to New York before date and time comparisons.
- The output includes both `now_et` and `now_sgt` so operators can verify scheduling across regions.

```mermaid
flowchart TD
    Start(["Input timestamp"]) --> HasNow{"--now provided?"}
    HasNow -->|Yes| ParseNow["Parse ISO timestamp"]
    HasNow -->|No| LocalNow["Read system time"]
    ParseNow --> ToET["Convert to America/New_York"]
    LocalNow --> ToET
    ToET --> DateExtract["Extract New York date"]
    DateExtract --> TradingCheck["Weekday check and holiday lookup"]
    TradingCheck --> PhaseCalc["Compute phase and boundaries"]
    PhaseCalc --> Output["Print JSON with ET and SGT times"]
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

### Holiday Detection
Holiday detection is table-driven. A date is considered a non-trading day when:

- It is Saturday or Sunday, or
- Its ISO date string appears in the `HOLIDAYS` mapping.

For Thanksgiving in this competition window, the date is marked closed. The output includes `closed_reason`, which is either the holiday name or `"weekend"` when applicable.

```mermaid
flowchart TD
    Date["Effective New York date"] --> Weekday{"Weekday < 5?"}
    Weekday -->|No| Closed["Closed reason: weekend"]
    Weekday -->|Yes| InHoliday{"Date in HOLIDAYS?"}
    InHoliday -->|Yes| HolidayClosed["Closed reason: holiday name"]
    InHoliday -->|No| TradingDay["Trading day"]
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

### Half-Day Session Handling
Half-days are represented separately from full holidays. On a half-day:

- The session remains a trading day.
- The close time is set to 13:00 ET.
- `is_half_day` is true.
- `minutes_to_close` is computed against the earlier close.

This allows the same phase logic to reuse the open/close boundary without special-casing half-days in every consumer.

```mermaid
flowchart TD
    Date["Effective New York date"] --> IsHalfDay{"Date in HALF_DAYS?"}
    IsHalfDay -->|Yes| EarlyClose["Close at 13:00 ET"]
    IsHalfDay -->|No| NormalClose["Close at 16:00 ET"]
    EarlyClose --> Open["Open at 09:30 ET"]
    NormalClose --> Open
    Open --> Phase["Determine phase"]
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

### Minutes to Close and Session Phases
Phase determination follows a strict order:

1. If not a trading day, phase is `closed`.
2. Before 09:30 ET, phase is `pre_market`.
3. Between 09:30 ET and the effective close, phase is `open`.
4. After the effective close, phase is `after_close`.

`minutes_since_open` and `minutes_to_close` are integers computed from total seconds and are present only when phase equals `open`. This prevents consumers from interpreting stale minute counts after hours.

```mermaid
flowchart TD
    Entry(["Effective time and date"]) --> TradingDay{"Is trading day?"}
    TradingDay -->|No| Closed["Phase: closed"]
    TradingDay -->|Yes| BeforeOpen{"Before 09:30 ET?"}
    BeforeOpen -->|Yes| Pre["Phase: pre_market"]
    BeforeOpen -->|No| BeforeClose{"Before effective close?"}
    BeforeClose -->|Yes| Open["Phase: open<br/>minutes_since_open and minutes_to_close"]
    BeforeClose -->|No| After["Phase: after_close"]
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

### CLI Interface and Query Contract
The command-line interface accepts:

| Argument | Type | Purpose |
|---|---|---|
| `--now` | ISO timestamp with offset | Overrides system time for testing or deterministic runs |

There are no positional arguments and no configuration file required. The tool writes one JSON object to standard output.

Public output fields:

| Field | Type | Meaning |
|---|---|---|
| `now_et` | String | Effective New York time |
| `now_sgt` | String | Equivalent Singapore time |
| `trading_date` | String | Effective New York date as ISO string |
| `is_trading_day` | Boolean | True for weekdays outside `HOLIDAYS` |
| `closed_reason` | String or null | Holiday name or `"weekend"` when not a trading day |
| `is_half_day` | Boolean | True for early-close dates |
| `phase` | String | One of `pre_market`, `open`, `after_close`, `closed` |
| `minutes_since_open` | Integer or null | Minutes elapsed since 09:30 ET when open |
| `minutes_to_close` | Integer or null | Minutes remaining until effective close when open |
| `in_competition_window` | Boolean | Whether the date falls between the competition start and end |
| `is_last_session` | Boolean | True for the final competition session |

The skill documentation also states that agents should log a skip decision and stop when the market is closed or the phase is unexpected.

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)

### Integration with Desk-Lead Coordinator
The desk-lead uses the session clock before regime assessment and delegation:

- It runs `session.py`.
- If today is not a trading day or the phase is not `open`, it logs a `skip` decision and stops.
- When `is_last_session` is true, it does not allow new entries and delegates `MIDDAY` to the trader.
- Regime assessment proceeds only after confirming an appropriate trading-phase context.

```mermaid
sequenceDiagram
    participant DeskLead as "Desk lead"
    participant Session as "session.py"
    participant Scouts as "Scout agents"
    participant Trader as "Trader agent"
    
    DeskLead->>Session: "Query session state"
    alt "Not trading day or wrong phase"
        Session-->>DeskLead: "closed or other phase"
        DeskLead->>DeskLead: "Log skip and stop"
    else "Last session"
        Session-->>DeskLead: "is_last_session = true"
        DeskLead->>Trader: "Delegate MIDDAY"
        DeskLead->>DeskLead: "Stop new entries"
    else "Normal open session"
        Session-->>DeskLead: "phase = open"
        DeskLead->>DeskLead: "Assess regime"
        DeskLead->>Scouts: "Delegate idea generation"
    end
```

**Diagram sources**
- [desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)

### Integration with Trader Agent
The trader enforces session-aware execution windows:

- Every run except PREFLIGHT starts by running `session.py`.
- If it is not a trading day or the market is not open, it logs a `skip` decision and stops.
- During PRECLOSE, it cancels unfilled buy orders.
- If `is_last_session` is true, it cancels all orders and sells everything.

This makes the session clock the authoritative gate for both entry and exit behavior.

```mermaid
flowchart TD
    Start(["Trader run"]) --> SessionCheck["Run session.py"]
    SessionCheck --> ValidDay{"Trading day and open?"}
    ValidDay -->|No| Skip["Log skip and stop"]
    ValidDay -->|Yes| Mode{"Mode"}
    Mode --> Execute["EXECUTE approved orders"]
    Mode --> Midday["MIDDAY position management"]
    Mode --> PreClose["PRECLOSE: cancel unfilled buys"]
    Mode --> Flatten["FLATTEN: cancel and sell"]
    PreClose --> LastSession{"is_last_session?"}
    LastSession -->|Yes| FlattenAll["Cancel orders and sell positions"]
    FlattenAll --> End(["Exit"])
    Execute --> End
    Midday --> End
    Flatten --> End
```

**Diagram sources**
- [trader.md:1-77](file://prompts/trader.md#L1-L77)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [trader.md:1-77](file://prompts/trader.md#L1-L77)

### Integration with Reviewer
The reviewer is gated by end-of-day conditions:

- It runs `session.py`.
- It skips if today was not a trading day, if the market is still open, or if the daily review file already exists.
- After confirmation, it reconciles fills, runs metrics, writes the review, updates lessons, checks strategy flags, produces dashboard artifacts, and sends a Telegram summary.

This ensures the reviewer does not run prematurely during the trading day or repeatedly on the same date.

**Section sources**
- [reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

### Scheduled Deployments and New York-Time Consistency
The deployment schedule is expressed in New York time. This means:

- Cron expressions stay correct even when the scheduler host is in another timezone.
- `desk-morning` fires at 09:50 New York time.
- `desk-midday` fires at 13:00 New York time.
- `desk-preclose` fires at 15:40 New York time.
- `desk-review` fires at 16:10 New York time.
- Special half-day schedules fire at 12:40 and 13:10 New York time on the half-day date.

On Thanksgiving, scheduled runs start but see a closed market and stop. On the half-day last session, there are no new entries and the book is flattened at the preclose time.

```mermaid
graph TB
    NYTime["New York Time Schedule"] --> Morning["09:50 desk-morning"]
    NYTime --> Midday["13:00 desk-midday"]
    NYTime --> Preclose["15:40 desk-preclose"]
    NYTime --> Review["16:10 desk-review"]
    NYTime --> HalfdayPre["12:40 halfday preclose"]
    NYTime --> HalfdayReview["13:10 halfday review"]
    Morning --> Session["session.py determines phase"]
    Midday --> Session
    Preclose --> Session
    Review --> Session
    HalfdayPre --> Session
    HalfdayReview --> Session
```

**Diagram sources**
- [README.md:1-163](file://README.md#L1-L163)
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [README.md:1-163](file://README.md#L1-L163)

### State Persistence Across Agent Invocations
The session clock itself is stateless: it recomputes state from the current time. Persistent state relevant to sessions lives elsewhere:

- `$DESK_HOME/state/positions.json` holds position plans.
- `$DESK_HOME/state/capabilities.json` records broker capabilities.
- `$DESK_HOME/state/strategy_flag.json` signals strategy invalidation.
- Preflight marker files prove persistence across invocations.

Agents combine fresh session queries with these persistent files to form a complete view of trading state.

**Section sources**
- [trader.md:1-77](file://prompts/trader.md#L1-L77)
- [reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)

## Dependency Analysis
The session module has minimal external dependencies:

| Dependency | Role |
|---|---|
| `argparse` | Parses `--now` |
| `datetime` | Handles timestamps, dates, and arithmetic |
| `json` | Serializes session state |
| `zoneinfo` | Provides timezone objects including America/New_York |

It has no network I/O, no database access, and no shared mutable global state beyond module-level constants.

```mermaid
graph LR
    Argparse["argparse"] --> Session["session.py"]
    Datetime["datetime"] --> Session
    JSON["json"] --> Session
    ZoneInfo["zoneinfo"] --> Session
    Session --> DeskLead["desk-lead.md"]
    Session --> Trader["trader.md"]
    Session --> Reviewer["reviewer.md"]
```

**Diagram sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [desk-lead.md:1-62](file://prompts/desk-lead.md#L1-L62)
- [trader.md:1-77](file://prompts/trader.md#L1-L77)
- [reviewer.md:1-34](file://prompts/reviewer.md#L1-L34)

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

## Performance Considerations
The session clock is extremely lightweight:

- Timezone conversion is O(1).
- Holiday and half-day lookups are dictionary lookups.
- Date and time arithmetic uses native datetime operations.
- There is no loop over large datasets.
- JSON serialization involves only a small object.

Per-invocation cost is negligible compared to broker API calls, model inference, or portfolio reconciliation. The main performance consideration is ensuring that agents do not call the session clock excessively within a tight loop; calling it once per agent run is sufficient.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Issues

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `minutes_to_close` is null outside the open phase | Expected behavior | Only compute and consume minute counters when `phase == "open"` |
| Agent thinks the market is closed on a weekday | Wrong timezone or incorrect `--now` value | Verify the effective time is interpreted as America/New_York |
| Half-day close is ignored | Consumer reads only `is_trading_day` | Also inspect `is_half_day` and the effective close implied by `minutes_to_close` |
| Thanksgiving shows as open | Holiday calendar not updated | Add the date to `HOLIDAYS` |
| Last-session logic allows new entries | `LAST_SESSION` not aligned with `WINDOW` | Align both constants with the intended competition end date |
| DST change causes off-by-one hour | External scheduler uses local time | Ensure cron expressions are in New York time as documented |
| Leap year affects February scheduling | Not directly relevant to US equity sessions | Confirm calendar updates if extending to other observatories |
| New holiday is missing | Calendar table is hard-coded | Add the date to `HOLIDAYS` and add a test |
| Half-day schedule breaks PRECLOSE | Half-day preclose deployment is not configured | Add a half-day preclose deployment as done for the day after Thanksgiving |

### Daylight Saving Time Transitions
Because the script converts all inputs to `America/New_York`, a transition such as spring-forward or fall-back is handled by the underlying timezone database. Operators should still ensure:

- The scheduler uses New York time.
- Tests pass through explicit `--now` values covering both sides of the transition.
- Half-day and preclose deployments remain anchored to New York times.

### Leap Year Handling
US equity session timing is defined in wall-clock New York time, so leap days do not change 09:30 or 16:00 session boundaries. However, calendar maintenance should still treat February 29 as a normal date unless an exchange publishes a special holiday.

### Calendar Updates
To add a new holiday:

1. Add the ISO date to `HOLIDAYS`.
2. Decide whether it is fully closed or a half-day.
3. If it is a half-day, add it to `HALF_DAYS`.
4. Update `WINDOW` or `LAST_SESSION` if the competition timeline changes.
5. Add a test case under the offline test suite.
6. Verify the desk-lead, trader, and reviewer behaviors for the affected date.

### Extending to Additional Market Observatories
The current design assumes US equities. To support additional observatories:

- Introduce a registry of exchanges with their own open/close rules, holidays, half-days, and timezones.
- Replace the single `HOLIDAYS` and `HALF_DAYS` tables with per-exchange calendars.
- Make the CLI accept an exchange identifier.
- Return an extended result set containing per-exchange phases and minutes to close.
- Update agents to select the appropriate exchange, typically US equities for this desk.

```mermaid
flowchart TD
    Current["Current single exchange model"] --> Registry["Exchange registry"]
    Registry --> USEquity["US equity calendar"]
    Registry --> OtherExch["Other observatory calendar"]
    USEquity --> CLI["CLI selects exchange"]
    OtherExch --> CLI
    CLI --> MultiResult["Multi-exchange session output"]
```

[No sources needed since this diagram shows conceptual extension, not actual code structure]

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [README.md:1-163](file://README.md#L1-L163)

## Conclusion
The market session and calendar management component is a focused, deterministic gatekeeper for the competition desk. It translates local or injected timestamps into New York trading time, detects holidays and half-days, computes minutes to close, and signals whether the date is the last session. Agents consume its JSON output to enforce safe execution windows, while scheduled deployments remain stable by anchoring to New York time.

Its simplicity is a strength: low coupling, clear output, and explicit constants make it easy to audit, test, and extend. The primary maintenance work lies in keeping the holiday and half-day tables accurate, aligning the competition window, and ensuring that schedules and agent policies respect the New York-time semantics described here.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Session JSON Schema Summary

| Field | Present always | Example meaning |
|---|---:|---|
| `now_et` | Yes | Effective New York time |
| `now_sgt` | Yes | Equivalent Singapore time |
| `trading_date` | Yes | Effective New York date |
| `is_trading_day` | Yes | Weekday outside `HOLIDAYS` |
| `closed_reason` | Yes | Holiday name or weekend |
| `is_half_day` | Yes | Early-close flag |
| `phase` | Yes | `pre_market`, `open`, `after_close`, or `closed` |
| `minutes_since_open` | Only when open | Minutes since 09:30 ET |
| `minutes_to_close` | Only when open | Minutes until effective close |
| `in_competition_window` | Yes | Inside `WINDOW` |
| `is_last_session` | Yes | Equals `LAST_SESSION` |

**Section sources**
- [session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)