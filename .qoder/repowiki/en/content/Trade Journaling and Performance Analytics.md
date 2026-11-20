# Trade Journaling and Performance Analytics

<cite>
**Referenced Files in This Document**
- [journal.py](file://skills/trade-journal/scripts/journal.py)
- [SKILL.md](file://skills/trade-journal/SKILL.md)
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
This document explains the trade journaling sub-component that records agent decisions, broker fills, and equity snapshots as append-only data, then computes performance metrics and renders a self-contained HTML dashboard. The implementation is designed for paper-trading desks where every decision, execution, and equity checkpoint must remain immutable and auditable across trading sessions.

The journal lives under `$DESK_HOME/journal`, uses New York time (`America/New_York`) for all timestamps, and writes one day directory containing `decisions.jsonl` and `fills.jsonl`, plus a top-level `equity.csv`. Metrics are derived from those files, and the dashboard visualizes equity, fills, and decisions without requiring external assets.

**Section sources**
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)
- [README.md:1-28](file://README.md#L1-L28)

## Project Structure
The trade journaling capability is implemented as a single Python script with a CLI interface. Its runtime output is organized by date so that historical analysis remains stable and reproducible.

```mermaid
graph TB
    CLI["CLI entry point<br/>python skills/trade-journal/scripts/journal.py"] --> Decision["Decision logging<br/>decisions.jsonl per day"]
    CLI --> Fill["Fill recording<br/>fills.jsonl per day"]
    CLI --> Equity["Equity snapshot<br/>equity.csv at desk root"]
    CLI --> Metrics["Metrics computation<br/>JSON output"]
    CLI --> Day["Day summary<br/>decisions + fills for one date"]
    CLI --> Dashboard["HTML dashboard<br/>self-contained report"]
    Decision --> Store["$DESK_HOME/journal/<date>/decisions.jsonl"]
    Fill --> Store
    Equity --> EquityStore["$DESK_HOME/journal/equity.csv"]
    Metrics --> Store
    Metrics --> EquityStore
    Dashboard --> Store
    Dashboard --> EquityStore
```

**Diagram sources**
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)
- [journal.py:201-221](file://skills/trade-journal/scripts/journal.py#L201-L221)
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

**Section sources**
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)

## Core Components
The component exposes six CLI commands through `argparse`:

| Command | Purpose | Output or effect |
|---|---|---|
| `decision --agent A --type T [--symbol S] --text "..." [--data '{...}']` | Record an agent’s reasoning, idea, plan, veto, order suggestion, exit, skip, review, human intervention, or error. | Append to `$DESK_HOME/journal/<date>/decisions.jsonl`. |
| `fill --symbol S --side buy\|sell --qty N --price P [--order-id X] [--note "..."]` | Record a confirmed broker fill. | Append to `$DESK_HOME/journal/<date>/fills.jsonl`. |
| `equity --value E [--phase open\|midday\|preclose\|close]` | Snapshot account value with a session phase tag. | Append row to `$DESK_HOME/journal/equity.csv`. |
| `metrics` | Compute return, drawdown, volatility, Sharpe, and other statistics. | Print JSON metrics. |
| `day [--date YYYY-MM-DD]` | Read one day’s decisions and fills. | Print JSON with `date`, `decisions`, and `fills`. |
| `dashboard --out FILE.html` | Build a self-contained HTML report. | Write HTML file with tiles, SVG equity curve, fills table, and decision log. |

Key configuration points:

| Setting | Default or behavior | Notes |
|---|---|---|
| `DESK_HOME` | Environment variable, default `/data/.qoder/awareness/desk` | All journal files live under this path. |
| `JOURNAL` | `$DESK_HOME/journal` | Parent directory for daily folders and `equity.csv`. |
| `START_EQUITY` | Environment variable, default `100000` | Used as the baseline for total return and chart base line. |
| Timezone | `America/New_York` | All timestamps and dates use Eastern Time. |
| File format | Append-only JSONL and CSV | Existing records are never rewritten. |

**Section sources**
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)
- [journal.py:24-43](file://skills/trade-journal/scripts/journal.py#L24-L43)
- [journal.py:183-221](file://skills/trade-journal/scripts/journal.py#L183-L221)
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

## Architecture Overview
The trade journaling system follows a simple append-only pipeline:

1. **Ingestion**: Agents and external processes call the CLI to record decisions, fills, and equity snapshots.
2. **Persistence**: Each event is appended to a durable file; no record is updated or deleted.
3. **Computation**: Metrics read all equity snapshots and fills.
4. **Presentation**: The dashboard reads the same files and generates static HTML with embedded SVG charts.

```mermaid
sequenceDiagram
    participant Agent as "Agent or process"
    participant CLI as "journal.py CLI"
    participant FS as "$DESK_HOME/journal filesystem"
    participant Metrics as "compute_metrics()"
    participant Dashboard as "cmd_dashboard()"
    
    Agent->>CLI: "decision / fill / equity"
    CLI->>FS: "Append JSONL or CSV row"
    FS-->>CLI: "Success"
    Agent->>CLI: "metrics"
    CLI->>Metrics: "Read equity.csv + fills.jsonl"
    Metrics-->>CLI: "Metrics JSON"
    Agent->>CLI: "dashboard --out FILE.html"
    CLI->>Dashboard: "Build report"
    Dashboard->>FS: "Read equity.csv, decisions.jsonl, fills.jsonl"
    Dashboard-->>Agent: "HTML file"
```

**Diagram sources**
- [journal.py:183-221](file://skills/trade-journal/scripts/journal.py#L183-L221)
- [journal.py:44-182](file://skills/trade-journal/scripts/journal.py#L44-L182)

**Section sources**
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)
- [journal.py:183-221](file://skills/trade-journal/scripts/journal.py#L183-L221)

## Detailed Component Analysis

### Decision Logging
Decision logging captures agent reasoning with structured fields:

- `ts`: ISO timestamp in Eastern Time.
- `agent`: Agent identifier.
- `type`: Decision category such as regime, idea, plan, veto, order, exit, skip, review, human_intervention, or error.
- `symbol`: Optional symbol, normalized to uppercase when present.
- `text`: Human-readable explanation.
- `data`: Optional arbitrary JSON payload passed through `json.loads`.

Implementation details:

- The current date directory is created via `day_dir`, which returns `$DESK_HOME/journal/<YYYY-MM-DD>` using Eastern Time.
- Records are appended to `decisions.jsonl` using `append_jsonl`, which opens the file in append mode and writes one JSON object per line.
- The command prints confirmation text after successful persistence.

```mermaid
flowchart TD
    Start(["decision command"]) --> MakeTS["Create ET timestamp"]
    MakeTS --> BuildRec["Build decision record<br/>agent, type, symbol, text, optional data"]
    BuildRec --> DayDir["Resolve $DESK_HOME/journal/<date>"]
    DayDir --> AppendDec["Append to decisions.jsonl"]
    AppendDec --> Confirm["Print 'logged decision'"]
```

**Diagram sources**
- [journal.py:183-197](file://skills/trade-journal/scripts/journal.py#L183-L197)
- [journal.py:33-43](file://skills/trade-journal/scripts/journal.py#L33-L43)

**Section sources**
- [journal.py:183-197](file://skills/trade-journal/scripts/journal.py#L183-L197)
- [SKILL.md:10-24](file://skills/trade-journal/SKILL.md#L10-L24)

### Fill Recording
Fill recording captures confirmed executions:

- `ts`: Eastern Time timestamp.
- `symbol`: Uppercase ticker.
- `side`: Must be `buy` or `sell`.
- `qty`: Quantity as float.
- `price`: Fill price as float.
- `order_id`: Optional order identifier.
- `note`: Optional free-form note.

Implementation details:

- Fills are appended to `fills.jsonl` in the current day directory.
- No validation beyond `argparse` constraints is performed, so callers should ensure quantities and prices are sensible.
- Only confirmed fills should be recorded, according to the skill description.

```mermaid
flowchart TD
    Start(["fill command"]) --> Validate["Validate side, qty, price"]
    Validate --> MakeTS["Create ET timestamp"]
    MakeTS --> BuildFill["Build fill record"]
    BuildFill --> AppendFill["Append to fills.jsonl"]
    AppendFill --> Confirm["Print 'logged fill'"]
```

**Diagram sources**
- [journal.py:197-201](file://skills/trade-journal/scripts/journal.py#L197-L201)
- [SKILL.md:10-24](file://skills/trade-journal/SKILL.md#L10-L24)

**Section sources**
- [journal.py:197-201](file://skills/trade-journal/scripts/journal.py#L197-L201)
- [SKILL.md:10-24](file://skills/trade-journal/SKILL.md#L10-L24)

### Equity Snapshots and CSV Format
Equity snapshots track account value over time and support performance analytics.

CSV columns:

| Column | Meaning |
|---|---|
| `ts` | Eastern Time ISO timestamp. |
| `date` | Eastern Time calendar date. |
| `phase` | Session phase such as `open`, `midday`, `preclose`, `close`, or `snapshot`. |
| `equity` | Account equity value as a number. |

Behavior:

- If `equity.csv` does not exist, the header row is written first.
- Every `equity` command appends exactly one row.
- The initial baseline for metrics is `START_EQUITY`, not necessarily the first CSV row.
- The last snapshot per calendar date is used as the daily close for daily returns.

```mermaid
flowchart TD
    Start(["equity command"]) --> CheckCSV{"equity.csv exists?"}
    CheckCSV -->|No| CreateHeader["Write CSV header"]
    CheckCSV -->|Yes| OpenAppend["Open equity.csv in append mode"]
    CreateHeader --> OpenAppend
    OpenAppend --> WriteRow["Append ts, date, phase, equity"]
    WriteRow --> Confirm["Print 'logged equity'"]
```

**Diagram sources**
- [journal.py:201-211](file://skills/trade-journal/scripts/journal.py#L201-L211)

**Section sources**
- [journal.py:201-211](file://skills/trade-journal/scripts/journal.py#L201-L211)

### Metrics Computation
`compute_metrics` builds performance statistics from equity snapshots and fills.

Inputs:

- `equity.csv`: Read through `read_equity`.
- All `fills.jsonl` files under `$DESK_HOME/journal/<date>`.
- `START_EQUITY` environment variable.

Outputs include:

| Metric | Meaning |
|---|---|
| `points` | Number of equity snapshots. |
| `fills` | Total number of fills across all days. |
| `equity` | Final equity from the last snapshot. |
| `total_return_pct` | `(final_equity - START_EQUITY) / START_EQUITY * 100`. |
| `max_drawdown_pct` | Largest peak-to-trough percentage decline across the full equity series starting with `START_EQUITY`. |
| `return_over_max_drawdown` | Total return divided by maximum drawdown; `None` when drawdown is zero. |
| `trading_days` | Number of distinct calendar dates represented in equity snapshots. |
| `daily_returns_pct` | Daily percentage return based on last snapshot per day. |
| `daily_vol_pct` | Sample standard deviation of daily returns expressed as a percentage. |
| `sharpe_annualised` | Mean daily return divided by daily standard deviation, multiplied by square root of 252; `None` when standard deviation is zero. |
| `best_day_pct` | Maximum daily return percentage. |
| `worst_day_pct` | Minimum daily return percentage. |

Algorithm highlights:

- The equity series starts with `START_EQUITY`, then each snapshot equity value.
- Drawdown is computed as a running peak-to-trough ratio.
- Daily returns are calculated between successive daily closes.
- Standard deviation uses sample variance with `n - 1` degrees of freedom.

```mermaid
flowchart TD
    Start(["compute_metrics"]) --> ReadEquity["Read equity.csv"]
    ReadEquity --> ReadFills["Read all fills.jsonl"]
    ReadEquity --> EmptyCheck{"Any snapshots?"}
    EmptyCheck -->|No| ReturnMinimal["Return points, fills, note"]
    EmptyCheck -->|Yes| BuildSeries["Build series starting with START_EQUITY"]
    BuildSeries --> PeakDD["Compute peak and maximum drawdown"]
    PeakDD --> DailyCloses["Map last snapshot per day to daily close"]
    DailyCloses --> Returns["Compute daily returns"]
    Returns --> Stats["Mean, sample std, total return"]
    Stats --> Sharpe["Annualized Sharpe"]
    Sharpe --> Result["Return metrics JSON"]
```

**Diagram sources**
- [journal.py:58-111](file://skills/trade-journal/scripts/journal.py#L58-L111)

**Section sources**
- [journal.py:44-111](file://skills/trade-journal/scripts/journal.py#L44-L111)

### Dashboard Generation
The dashboard command produces a self-contained HTML document with embedded CSS and SVG.

What it includes:

- Title and generation timestamp in Eastern Time.
- Starting equity context.
- Metric tiles for equity, total return, maximum drawdown, return over maximum drawdown, daily volatility, annualized Sharpe, trading days, and fills.
- An SVG equity curve with a dashed base line representing `START_EQUITY`.
- A fills table showing time, symbol, side, quantity, price, and note.
- A decision log table showing time, agent, type, symbol, and decision text.

SVG chart logic:

- Requires at least two values; otherwise returns placeholder text.
- Normalizes data into pixel coordinates within a fixed viewBox.
- Draws a polyline for the equity curve.
- Optionally draws a dashed base line when `START_EQUITY` falls between the minimum and maximum plotted values.
- Labels high and low equity values.

```mermaid
flowchart TD
    Start(["dashboard --out FILE.html"]) --> Compute["compute_metrics()"]
    Compute --> ReadEquity["read_equity()"]
    ReadEquity --> BuildRows["Build fills and decisions rows"]
    BuildRows --> RenderTiles["Render metric tiles"]
    RenderTiles --> RenderChart["Generate SVG equity curve"]
    RenderChart --> Assemble["Assemble HTML with embedded styles"]
    Assemble --> WriteFile["Write HTML file"]
    WriteFile --> Done["Print output filename"]
```

**Diagram sources**
- [journal.py:113-182](file://skills/trade-journal/scripts/journal.py#L113-L182)
- [journal.py:211-217](file://skills/trade-journal/scripts/journal.py#L211-L217)

**Section sources**
- [journal.py:113-182](file://skills/trade-journal/scripts/journal.py#L113-L182)
- [journal.py:211-217](file://skills/trade-journal/scripts/journal.py#L211-L217)

### Data Models

#### Decision Record
| Field | Type | Required | Description |
|---|---|---:|---|
| `ts` | String | Yes | Eastern Time ISO timestamp. |
| `agent` | String | Yes | Agent identity. |
| `type` | String | Yes | Decision category. |
| `symbol` | String or null | No | Optional symbol; stored as uppercase when provided. |
| `text` | String | Yes | Explanation of the decision. |
| `data` | Object or absent | No | Arbitrary JSON payload parsed by `json.loads`. |

#### Fill Record
| Field | Type | Required | Description |
|---|---|---:|---|
| `ts` | String | Yes | Eastern Time ISO timestamp. |
| `symbol` | String | Yes | Uppercase ticker. |
| `side` | String | Yes | `buy` or `sell`. |
| `qty` | Number | Yes | Executed quantity. |
| `price` | Number | Yes | Executed price. |
| `order_id` | String or null | No | Broker or internal order identifier. |
| `note` | String | No | Free-form execution note. |

#### Equity Snapshot Row
| Field | Type | Required | Description |
|---|---|---:|---|
| `ts` | String | Yes | Eastern Time ISO timestamp. |
| `date` | String | Yes | Eastern Time calendar date. |
| `phase` | String | Yes | Session phase tag. |
| `equity` | Number | Yes | Account value. |

#### Computed Metrics
| Field | Type | Description |
|---|---|---|
| `points` | Integer | Number of equity snapshots. |
| `fills` | Integer | Total fills across all days. |
| `equity` | Number | Last reported equity. |
| `total_return_pct` | Number | Percentage return from `START_EQUITY`. |
| `max_drawdown_pct` | Number | Peak-to-trough drawdown percentage. |
| `return_over_max_drawdown` | Number or null | Return-to-drawdown ratio. |
| `trading_days` | Integer | Distinct calendar dates with equity snapshots. |
| `daily_returns_pct` | Map | Daily return percentages keyed by date. |
| `daily_vol_pct` | Number | Annualized-style volatility proxy using sample standard deviation. |
| `sharpe_annualised` | Number or null | Annualized Sharpe-like ratio. |
| `best_day_pct` | Number | Best daily return percentage. |
| `worst_day_pct` | Number | Worst daily return percentage. |

**Section sources**
- [journal.py:44-111](file://skills/trade-journal/scripts/journal.py#L44-L111)
- [journal.py:183-217](file://skills/trade-journal/scripts/journal.py#L183-L217)

### Relationship with Other Components
The trade journaling component integrates naturally with the broader multi-agent trading desk:

- **Agent decision logging**: The `desk-lead`, scouts, trader, and reviewer can emit decisions explaining regime views, ideas, plans, vetoes, orders, exits, skips, reviews, interventions, and errors.
- **Trader execution reporting**: The trader agent runs the risk gate, places approved orders, manages stops and exits, and reports confirmed fills.
- **Reviewer analysis workflows**: The reviewer reconciles fills, metrics, reviews, lessons, and dashboards after market close.
- **Risk gate integration**: Risk limits and decisions should be captured as decisions so reviewers can audit why entries were rejected or positions were reduced.
- **Market calendar integration**: Session phases such as `open`, `midday`, `preclose`, and `close` align with the desk schedule documented in the project README.

```mermaid
graph LR
    DeskLead["desk-lead"] --> Journal["Trade journal"]
    Scouts["catalyst-scout / momentum-scout"] --> Journal
    Trader["trader"] --> Journal
    Reviewer["reviewer"] --> Journal
    RiskGate["risk-gate"] --> Journal
    MarketCalendar["market-calendar"] --> Journal
    Journal --> Metrics["metrics"]
    Journal --> Dashboard["dashboard"]
```

**Diagram sources**
- [README.md:29-66](file://README.md#L29-L66)
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

**Section sources**
- [README.md:29-66](file://README.md#L29-L66)
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)

## Dependency Analysis
At the code level, the main module depends only on Python standard libraries:

| Dependency | Usage |
|---|---|
| `argparse` | CLI parsing and subcommands. |
| `csv` | Reading and writing `equity.csv`. |
| `datetime` | Timestamps and dates. |
| `html` | Escaping user-provided strings for safe HTML rendering. |
| `json` | JSONL reading/writing and metrics output. |
| `math` | Square root and constants for Sharpe calculation. |
| `os` | Filesystem paths and directory creation. |
| `zoneinfo.ZoneInfo` | Eastern Time timezone handling. |

There are no third-party dependencies. The only external state is the filesystem under `$DESK_HOME/journal`.

```mermaid
graph TB
    Main["journal.py"] --> Argparse["argparse"]
    Main --> CSV["csv"]
    Main --> DateTime["datetime"]
    Main --> HTML["html"]
    Main --> JSON["json"]
    Main --> Math["math"]
    Main --> OS["os"]
    Main --> ZoneInfo["zoneinfo.ZoneInfo"]
    Main --> Disk["$DESK_HOME/journal"]
```

**Diagram sources**
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)

**Section sources**
- [journal.py:1-24](file://skills/trade-journal/scripts/journal.py#L1-L24)

## Performance Considerations
The journal is intentionally lightweight and append-only:

- **Append-only writes**: Decisions, fills, and equity snapshots use append mode, minimizing file locking and avoiding rewrite overhead.
- **Line-oriented JSONL**: Each record is one JSON string terminated by a newline, making streaming reads straightforward.
- **CSV reader simplicity**: Equity snapshots are read into memory as dictionaries keyed by column names.
- **Metrics complexity**: Reading fills requires scanning every day directory and every `fills.jsonl`; metrics also scan equity snapshots.
- **Dashboard complexity**: The dashboard reads equity, all fills, and all decisions before assembling HTML.

Complexity characteristics:

| Operation | Approximate complexity | Notes |
|---|---:|---|
| Append decision/fill | O(1) per write | File append operation. |
| Append equity snapshot | O(1) per write | CSV append; header written once. |
| Read equity snapshots | O(n) | Linear in number of rows. |
| Read fills for all days | O(f) | Linear in total fill records. |
| Compute metrics | O(n + f) | Reads equity and scans fills. |
| Generate dashboard | O(n + d + f) | Reads equity, decisions, and fills. |

Optimization opportunities while preserving immutability:

- Add a small index or manifest listing known dates if the journal grows very large.
- Cache metrics results for repeated dashboard generation within the same run.
- Avoid recomputing metrics when generating the dashboard multiple times by passing already-computed results internally.
- Keep equity snapshots reasonably frequent but not excessive; too many snapshots increase chart noise and memory usage.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### File Path and Permission Issues
**Symptoms**: Commands fail when trying to write to `$DESK_HOME/journal`.

**Likely causes**:
- `DESK_HOME` is unset or points to a non-writable location.
- The container or agent environment lacks write access to the configured path.
- `$DESK_HOME/journal` does not exist and cannot be created.

**Remediation**:
- Verify `DESK_HOME` is set correctly.
- Ensure the executing process has permission to create directories and files under that path.
- Use a writable path such as `/data/.qoder/awareness/desk` or another location available to the agent environment.

**Section sources**
- [journal.py:14-17](file://skills/trade-journal/scripts/journal.py#L14-L17)
- [journal.py:33-38](file://skills/trade-journal/scripts/journal.py#L33-L38)

### Timezone Handling
**Symptoms**: Dates or timestamps appear off by several hours.

**Likely causes**:
- Local machine timezone differs from Eastern Time.
- External integrators assume UTC or local time instead of `America/New_York`.

**Behavior**:
- `now()` returns the current time in Eastern Time.
- All timestamps and date directories are generated using that function.
- Dashboard timestamps and day summaries are also Eastern Time.

**Remediation**:
- Treat all journal timestamps as Eastern Time.
- When importing or exporting data, explicitly convert to or from Eastern Time.
- Do not rely on the host system timezone for correctness.

**Section sources**
- [journal.py:18-22](file://skills/trade-journal/scripts/journal.py#L18-L22)
- [journal.py:33-38](file://skills/trade-journal/scripts/journal.py#L33-L38)
- [journal.py:183-217](file://skills/trade-journal/scripts/journal.py#L183-L217)

### Missing Equity Data
**Symptoms**: Metrics report no equity snapshots or show incomplete charts.

**Likely causes**:
- No `equity` calls have been made.
- `equity.csv` was manually edited or replaced rather than appended.
- The journal path is different from the expected `$DESK_HOME/journal`.

**Remediation**:
- Run `equity --value <number> --phase <phase>` at least once.
- Do not overwrite `equity.csv`; always append.
- Check that the command writes to the same `DESK_HOME` used by agents.

**Section sources**
- [journal.py:58-71](file://skills/trade-journal/scripts/journal.py#L58-L71)
- [journal.py:201-211](file://skills/trade-journal/scripts/journal.py#L201-L211)

### Invalid JSON or CSV
**Symptoms**: Errors when reading journals or computing metrics.

**Likely causes**:
- A record in a JSONL file is malformed.
- A CSV row is missing or contains unexpected types.
- Manual edits broke the append-only structure.

**Remediation**:
- Inspect the latest lines in `decisions.jsonl`, `fills.jsonl`, and `equity.csv`.
- Restore from backup if the journal was modified externally.
- Prefer CLI commands over manual edits to preserve format integrity.

**Section sources**
- [journal.py:40-43](file://skills/trade-journal/scripts/journal.py#L40-L43)
- [journal.py:46-56](file://skills/trade-journal/scripts/journal.py#L46-L56)

### Dashboard Customization
**Symptoms**: Need different visuals, metrics, or styling.

**Guidance**:
- The dashboard HTML is fully embedded in the script and can be extended by adding new tiles, tables, or SVG elements.
- HTML escaping is already applied to user-supplied values through `html.escape`.
- For additional charts, follow the existing `svg_line` pattern: compute normalized coordinates, build point strings, and return an SVG element.
- Preserve the append-only principle: do not modify existing records; add new data through CLI commands or extenders.

**Section sources**
- [journal.py:113-182](file://skills/trade-journal/scripts/journal.py#L113-L182)

## Conclusion
The trade journaling component provides a minimal, robust foundation for paper-trading audits. By enforcing append-only logs for decisions, fills, and equity snapshots, it preserves an immutable history that supports metrics, daily summaries, and a self-contained HTML dashboard. Its design is easy to extend with additional metrics or visualizations, provided extensions continue to treat the journal as immutable and consistently use Eastern Time.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### CLI Reference

| Command | Example | Description |
|---|---|---|
| Decision | `python skills/trade-journal/scripts/journal.py decision --agent desk-lead --type idea --symbol AAPL --text "Gap-and-hold setup on catalyst"` | Log agent reasoning. |
| Fill | `python skills/trade-journal/scripts/journal.py fill --symbol AAPL --side buy --qty 100 --price 180.25 --order-id O123 --note "Morning entry"` | Record confirmed execution. |
| Equity | `python skills/trade-journal/scripts/journal.py equity --value 101200 --phase midday` | Snapshot account value. |
| Metrics | `python skills/trade-journal/scripts/journal.py metrics` | Print performance metrics as JSON. |
| Day | `python skills/trade-journal/scripts/journal.py day --date 2026-11-18` | Print decisions and fills for a date. |
| Dashboard | `python skills/trade-journal/scripts/journal.py dashboard --out desk-report.html` | Generate self-contained HTML report. |

**Section sources**
- [journal.py:183-221](file://skills/trade-journal/scripts/journal.py#L183-L221)
- [SKILL.md:10-24](file://skills/trade-journal/SKILL.md#L10-L24)

### File Layout Under `$DESK_HOME/journal`

```
$DESK_HOME/journal/
├── equity.csv
└── 2026-11-18/
    ├── decisions.jsonl
    └── fills.jsonl
```

- `equity.csv`: Top-level CSV with `ts`, `date`, `phase`, `equity`.
- `<YYYY-MM-DD>/decisions.jsonl`: One JSON object per line.
- `<YYYY-MM-DD>/fills.jsonl`: One JSON object per line.

**Section sources**
- [SKILL.md:1-24](file://skills/trade-journal/SKILL.md#L1-L24)
- [journal.py:33-56](file://skills/trade-journal/scripts/journal.py#L33-L56)