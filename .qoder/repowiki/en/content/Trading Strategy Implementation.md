# Trading Strategy Implementation

<cite>
**Referenced Files in This Document**
- [STRATEGY.md](file://STRATEGY.md)
- [README.md](file://README.md)
- [config/risk_limits.json](file://config/risk_limits.json)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/risk-gate/scripts/risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md)
- [skills/market-calendar/scripts/session.py](file://skills/market-calendar/scripts/session.py)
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
This document explains the trading strategy implementation for a paper-trading desk operating over an eight-session competition window. The strategy is hypothesis-driven: it targets liquid US stocks that move on fresh, verifiable catalysts with unusual volume and tends to hold them for one to three sessions. It does not assume this behavior is proven; it measures performance against explicit risk limits and stops.

The system separates proposal from execution. Scouts propose setups, the desk lead coordinates regime assessment and shortlisting, the risk gate computes deterministic position sizes and enforces hard limits, and only the trader places orders from an approved list. A reviewer reconciles fills, audits compliance, and evaluates whether the strategy remains valid after enough trades have closed.

## Project Structure
The repository is organized by function rather than by programming language alone:

- `STRATEGY.md` defines the thesis, regime filter, setups, exits, invalidation policy, separation of duties, and known limitations.
- `README.md` describes agents, schedules, build steps, preflight, credit budgeting, and operational guidance.
- `config/risk_limits.json` holds the numerical risk limits used across the desk.
- `skills/` contains reusable skills: risk gate, market calendar, Telegram notifications, and trade journal.
- `prompts/` contains agent role definitions and procedures.
- `relay/` provides a Telegram relay deployment outside the main agent environment.
- `tests/test_scripts.py` runs offline tests for the Python scripts.

```mermaid
graph TB
    StrategyDoc["Strategy definition<br/>STRATEGY.md"] --> DeskLead["Desk lead agent"]
    CatalystScout["Catalyst scout prompt"] --> DeskLead
    MomentumScout["Momentum scout prompt"] --> DeskLead
    DeskLead --> RiskGate["Risk gate skill"]
    Trader["Trader prompt"] --> RiskGate
    Reviewer["Reviewer prompt"] --> Journal["Trade journal skill"]
    RiskGate --> Journal
    Calendar["Market calendar skill"] --> DeskLead
    Calendar --> Trader
    Config["Risk limits JSON"] --> RiskGate
    README["Project README"] --> DeskLead
    README --> Trader
```

**Diagram sources**
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)
- [README.md:1-163](file://README.md#L1-L163)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [prompts/catalyst-scout.md:1-30](file://prompts/catalyst-scout.md#L1-L30)
- [prompts/momentum-scout.md:1-36](file://prompts/momentum-scout.md#L1-L36)
- [prompts/reviewer.md:1-35](file://prompts/reviewer.md#L1-L35)
- [prompts/trader.md:1-80](file://prompts/trader.md#L1-L80)

**Section sources**
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)
- [README.md:1-163](file://README.md#L1-L163)

## Core Components
The core components are:

| Component | Responsibility | Primary files |
|---|---|---|
| Strategy definition | Thesis, regimes, setups, exits, invalidation, duty separation | [STRATEGY.md](file://STRATEGY.md) |
| Risk gate | Deterministic sizing, exposure caps, daily loss halt, drawdown response, kill switch | [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md), [skills/risk-gate/scripts/risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py), [config/risk_limits.json](file://config/risk_limits.json) |
| Market calendar | Session state, holiday detection, half-day close, last session flag | [skills/market-calendar/SKILL.md](file://skills/market-calendar/SKILL.md), [skills/market-calendar/scripts/session.py](file://skills/market-calendar/scripts/session.py) |
| Scouts | Propose gap-and-hold and trend-breakout ideas without placing orders | [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md), [prompts/momentum-scout.md](file://prompts/momentum-scout.md) |
| Trader | Execute only approved orders, manage stops, scale exits, flatten when required | [prompts/trader.md](file://prompts/trader.md) |
| Reviewer | Reconcile fills, audit approvals, compute metrics, trigger strategy flags | [prompts/reviewer.md](file://prompts/reviewer.md) |
| Agent orchestration | Agents, schedule, preflight, permissions, credits | [README.md](file://README.md) |

**Section sources**
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [prompts/catalyst-scout.md:1-30](file://prompts/catalyst-scout.md#L1-L30)
- [prompts/momentum-scout.md:1-36](file://prompts/momentum-scout.md#L1-L36)
- [prompts/trader.md:1-80](file://prompts/trader.md#L1-L80)
- [prompts/reviewer.md:1-35](file://prompts/reviewer.md#L1-L35)
- [README.md:1-163](file://README.md#L1-L163)

## Architecture Overview
The trading workflow proceeds through proposal, risk evaluation, execution, position management, and review.

```mermaid
sequenceDiagram
    participant Desk as "Desk lead"
    participant Scout as "Scouts"
    participant Advisor as "Advisor"
    participant Calendar as "Market calendar"
    participant Gate as "Risk gate"
    participant Trader as "Trader"
    participant Broker as "Paper broker"
    participant Review as "Reviewer"

    Desk->>Calendar: Check trading day and session state
    Desk->>Scout: Request gap-and-hold ideas
    Desk->>Scout: Request trend-breakout ideas
    Scout-->>Desk: Proposed ideas with entry, stop, target, thesis
    Desk->>Advisor: Bear-case challenge
    Desk->>Trader: Approved order file and regime
    Trader->>Broker: Fetch portfolio and account state
    Trader->>Gate: Status check and order approval
    Gate-->>Trader: Approved or vetoed orders
    Trader->>Broker: Place approved limit buys and stops
    Broker-->>Trader: Fills and quotes
    Trader->>Trader: Manage scaling, trailing, time stops, earnings checks
    Trader->>Gate: Record entries, exits, stop-outs
    Review->>Broker: Fetch executed trades and equity
    Review->>Gate: Audit approved vs filled
    Review-->>Review: Metrics, lessons, strategy flag
```

**Diagram sources**
- [README.md:39-76](file://README.md#L39-L76)
- [prompts/catalyst-scout.md:1-30](file://prompts/catalyst-scout.md#L1-L30)
- [prompts/momentum-scout.md:1-36](file://prompts/momentum-scout.md#L1-L36)
- [prompts/trader.md:1-80](file://prompts/trader.md#L1-L80)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [prompts/reviewer.md:1-35](file://prompts/reviewer.md#L1-L35)

## Detailed Component Analysis

### Regime Filter System
The desk classifies broad-market conditions each morning into one of three regimes:

| Regime | Classification rule | Maximum gross exposure | New entries allowed |
|---|---|---|---|
| Risk on | SPY and QQQ above their 20-day average, VIX below 20, neither index down more than 0.75% today | 90% | Up to 3 |
| Neutral | Any condition not matching risk-on or risk-off | 50% | Up to 1 |
| Risk off | SPY below its 50-day average, or VIX above 28, or either index down more than 1.5% today | 0% | None |

The regime is not computed by the risk gate script itself; it is supplied as input to the gate via the `regime` argument. The risk gate then applies the corresponding gross exposure cap from `risk_limits.json`.

```mermaid
flowchart TD
    Start(["Morning regime assessment"]) --> CheckSPYQQQ["Check SPY and QQQ vs 20-day averages"]
    CheckSPYQQQ --> CheckVIX["Check VIX level"]
    CheckVIX --> CheckDailyDrop["Check daily drop of SPY or QQQ"]
    CheckDailyDrop --> RiskOn{"SPY and QQQ above 20-day MA,<br/>VIX below 20,<br/>neither down more than 0.75%?"}
    RiskOn -->|Yes| RiskOnState["Regime: risk on<br/>Exposure: 90%<br/>New entries: up to 3"]
    RiskOn -->|No| RiskOff{"SPY below 50-day MA,<br/>or VIX above 28,<br/>or either down more than 1.5%?"}
    RiskOff -->|Yes| RiskOffState["Regime: risk off<br/>Exposure: 0%<br/>New entries: none"]
    RiskOff -->|No| NeutralState["Regime: neutral<br/>Exposure: 50%<br/>New entries: up to 1"]
```

**Diagram sources**
- [STRATEGY.md:10-24](file://STRATEGY.md#L10-L24)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

The risk gate uses these exposure limits together with current positions to determine how much additional gross exposure is available. If no new entries are allowed, all buy proposals are vetoed regardless of setup quality.

**Section sources**
- [STRATEGY.md:10-24](file://STRATEGY.md#L10-L24)
- [skills/risk-gate/scripts/risk_gate.py:120-170](file://skills/risk-gate/scripts/risk_gate.py#L120-L170)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

### Long-Only Setup 1: Gap and Hold
The gap-and-hold setup targets liquid US stocks moving higher on a named, verifiable catalyst with unusual volume.

Concrete requirements from the strategy definition and scout prompt:

- **Universe**: US-listed common stocks and plain ETFs, price at least $10, average daily dollar volume at least $50 million. No options, shorts, leveraged ETFs, or margin.
- **Gap requirement**: At least a 3% gap up from yesterday’s close.
- **Catalyst requirement**: A named, sourced catalyst from today or the previous evening. Rumours and paid promotions are rejected.
- **Relative volume**: At least 2x normal volume for the elapsed part of the day, or clearly unusual versus the 20-day average if intraday profiles are unavailable.
- **Intraday structure**: Price must be above the high of the first 15 minutes and not more than 3% above it.
- **Entry**: Current price or just above the opening range high.
- **Initial stop**: Just below the opening range low.
- **Stop bounds**: Must be between 1.5% and 8% below entry.
- **Target**: At least 2R above entry.
- **Invalidation**: An observable fact recorded per idea that proves the trade wrong.
- **Earnings avoidance**: Names with earnings before the next session are rejected.

A concrete example scenario can be described without quoting code:

- A stock gaps up 4% after a named analyst upgrade published overnight.
- Relative volume is 2.5x for the time of day.
- Price remains above the first 15-minute high.
- The opening range low is $47.50 while the entry is near $49.00, giving a roughly 3.1% stop distance.
- The target is set so that the reward is at least twice the initial stop distance.
- Invalidation might be “price closes back below the opening range low.”

```mermaid
flowchart TD
    Start(["Candidate identified"]) --> Universe["Price >= $10<br/>ADV >= $50M<br/>Common stock or plain ETF"]
    Universe --> Gap["Gap up >= 3%"]
    Gap --> Catalyst["Named catalyst from today or last night"]
    Catalyst --> RelVol["Relative volume >= 2x"]
    RelVol --> ORHigh["Price above first 15-minute high<br/>and within 3% of it"]
    ORHigh --> Entry["Entry at current price or just above opening range high"]
    Entry --> Stop["Stop below opening range low<br/>1.5%-8% below entry"]
    Stop --> Target["Target >= 2R above entry"]
    Target --> Invalid["Record observable invalidation"]
    Invalid --> Earnings{"Earnings before next session?"}
    Earnings -->|Yes| Reject["Reject candidate"]
    Earnings -->|No| Proposal["Write gap_hold idea"]
```

**Diagram sources**
- [STRATEGY.md:26-45](file://STRATEGY.md#L26-L45)
- [prompts/catalyst-scout.md:1-30](file://prompts/catalyst-scout.md#L1-L30)

**Section sources**
- [STRATEGY.md:26-45](file://STRATEGY.md#L26-L45)
- [prompts/catalyst-scout.md:1-30](file://prompts/catalyst-scout.md#L1-L30)

### Long-Only Setup 2: Trend Breakout
The trend-breakout setup targets sector leaders making new 20-day highs with volume confirmation.

Concrete requirements from the strategy definition and scout prompt:

- **Universe**: Same liquidity and instrument filters as gap-and-hold.
- **Sector strength**: Use top-three sectors based on five-session return.
- **Trend condition**: Price above both its 20-day and 50-day moving averages.
- **Breakout condition**: Today’s price is above the highest close of the previous 20 sessions.
- **Relative volume**: At least 1.5x normal.
- **Entry**: Above the breakout level.
- **Initial stop**: Below today’s low or 1.5 times the 14-day ATR below entry, whichever is nearer.
- **Stop bounds**: Must be between 1.5% and 8% below entry.
- **Target**: At least 2R above entry.
- **Invalidation**: For example, a close back below the breakout level.
- **Earnings avoidance**: Names with earnings before the next session are rejected.

A concrete example scenario:

- A technology stock is among the top three sectors measured over five sessions.
- Its price is above its 20-day and 50-day averages.
- Today’s high closes above the previous 20-day high.
- Relative volume is 1.7x.
- The 14-day ATR is $1.20, so 1.5 times ATR equals $1.80.
- Today’s low is $98.00 and entry is $100.00, so the stop is placed at $98.00 because it is nearer than $98.20 (entry minus 1.5 × ATR).
- The target is set so the reward is at least twice the $2.00 stop distance.
- Invalidation might be “closes back below the breakout level.”

```mermaid
flowchart TD
    Start(["Sector ranking"]) --> TopSectors["Top three sectors by five-session return"]
    TopSectors --> Leaders["Check liquid leaders in those sectors"]
    Leaders --> MAs["Price above 20-day and 50-day averages"]
    MAs --> Breakout["Price above highest close of previous 20 sessions"]
    Breakout --> Volume["Relative volume >= 1.5x"]
    Volume --> StopCalc["Stop = nearer of today's low<br/>or entry - 1.5 × ATR(14)"]
    StopCalc --> Bounds{"Stop 1.5%-8% below entry?"}
    Bounds -->|No| Reject["Reject candidate"]
    Bounds -->|Yes| Target["Target >= 2R"]
    Target --> Invalidation["Record breakout invalidation"]
    Invalidation --> Proposal["Write trend_breakout idea"]
```

**Diagram sources**
- [STRATEGY.md:26-45](file://STRATEGY.md#L26-L45)
- [prompts/momentum-scout.md:1-36](file://prompts/momentum-scout.md#L1-L36)

**Section sources**
- [STRATEGY.md:26-45](file://STRATEGY.md#L26-L45)
- [prompts/momentum-scout.md:1-36](file://prompts/momentum-scout.md#L1-L36)

### Exit Hierarchy
Exits are managed by the trader during every scheduled run. The hierarchy is:

1. **Stop hit**: Sell all shares.
2. **Scaling at +2R**: When the last price reaches entry plus two times the initial stop distance, sell half and move the stop to entry.
3. **Trailing after scaling**: Once scaled, raise the stop to the higher of entry and the prior session’s low. Stops may never be lowered.
4. **Time-based exit**: If a position has been held for three sessions or more and is below entry plus 0.5R, sell all.
5. **Idea invalidation**: If the recorded invalidation condition occurs, sell all.
6. **Earnings avoidance**: Before the next open, sell any position with an earnings report.
7. **Final session flattening**: On the last competition session, cancel all orders and sell everything before the early close.

```mermaid
flowchart TD
    Start(["Position check"]) --> StopHit["Last price <= stop?"]
    StopHit -->|Yes| FullExit["Sell all<br/>Record stopout result"]
    StopHit -->|No| ScaleCheck["Last price >= entry + 2R<br/>and not yet scaled?"]
    ScaleCheck -->|Yes| ScaleHalf["Sell half<br/>Move stop to entry<br/>Mark scaled"]
    ScaleCheck -->|No| TrailCheck["Scaled?"]
    TrailCheck -->|Yes| TrailStop["Raise stop to max(entry, prior session low)<br/>Never lower"]
    TrailCheck -->|No| TimeCheck["Held >= 3 sessions<br/>and below entry + 0.5R?"]
    TimeCheck -->|Yes| TimeExit["Sell all<br/>Record exit result"]
    TimeCheck -->|No| InvalidationCheck["Invalidation occurred?"]
    InvalidationCheck -->|Yes| InvalidExit["Sell all<br/>Record exit result"]
    InvalidationCheck -->|No| PreCloseCheck["PRECLOSE and earnings before next open?"]
    PreCloseCheck -->|Yes| EarningsExit["Sell position"]
    PreCloseCheck -->|No| LastSessionCheck["Last session?"]
    LastSessionCheck -->|Yes| Flatten["Cancel orders<br/>Sell everything"]
    LastSessionCheck -->|No| End(["Keep position"])
```

**Diagram sources**
- [STRATEGY.md:47-61](file://STRATEGY.md#L47-L61)
- [prompts/trader.md:28-65](file://prompts/trader.md#L28-L65)
- [skills/market-calendar/scripts/session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)

**Section sources**
- [STRATEGY.md:47-61](file://STRATEGY.md#L47-L61)
- [prompts/trader.md:28-65](file://prompts/trader.md#L28-L65)

### Strategy Evaluation Framework
The evaluation framework treats the strategy as a testable hypothesis rather than a proven edge.

Key rules:

- After eight or more closed trades, compute the average result in R multiples.
- If the average result is below -0.25R, flag the strategy.
- While flagged, the desk takes only conviction 8+ ideas until a human reviews the strategy.
- The reviewer writes the strategy flag file and includes the numbers in the end-of-day summary.
- The reviewer also updates lessons, metrics, and the dashboard.

```mermaid
flowchart TD
    Start(["After-close review"]) --> CountClosed["Count closed trades"]
    CountClosed --> Enough{"Eight or more closed trades?"}
    Enough -->|No| KeepNormal["Continue normal operations"]
    Enough -->|Yes| AvgR["Compute average result in R"]
    AvgR --> Threshold{"Average < -0.25R?"}
    Threshold -->|No| KeepNormal
    Threshold -->|Yes| Flag["Write strategy flag<br/>Require conviction 8+ ideas"]
    Flag --> HumanReview["Await human review"]
```

**Diagram sources**
- [STRATEGY.md:63-75](file://STRATEGY.md#L63-L75)
- [prompts/reviewer.md:28-35](file://prompts/reviewer.md#L28-L35)

**Section sources**
- [STRATEGY.md:63-75](file://STRATEGY.md#L63-L75)
- [prompts/reviewer.md:28-35](file://prompts/reviewer.md#L28-L35)

### Separation of Duties
The system enforces strict role boundaries:

| Role | Can do | Cannot do |
|---|---|---|
| Scouts and desk lead | Propose ideas, assess regime, challenge bear cases | Place orders |
| Risk gate | Size positions, approve or veto orders, enforce limits | Make subjective trading decisions |
| Trader | Place approved orders, manage positions and exits | Choose what to buy |
| Reviewer | Audit fills, reconcile metrics, write review and lessons | Change risk limits |
| Concierge / human | Pause, resume, kill, flatten via Telegram | Bypass deterministic logic silently |

Order-tool lockdown further ensures that only the trader and concierge can place orders. The system acknowledges that model-based breaches are detected nightly rather than prevented at runtime, so tool permissions and auditing are essential.

**Section sources**
- [STRATEGY.md:63-75](file://STRATEGY.md#L63-L75)
- [README.md:105-132](file://README.md#L105-L132)
- [prompts/trader.md:1-15](file://prompts/trader.md#L1-L15)
- [prompts/reviewer.md:1-10](file://prompts/reviewer.md#L1-L10)

### Risk Gate Mechanics
The risk gate is the only component that computes position size. It reads:

- Portfolio state: equity, cash, positions, and sectors.
- Proposed orders: symbol, side, entry, stop, target, sector, setup, thesis, invalidation, and average daily dollar volume.
- Regime: `risk_on`, `neutral`, or `risk_off`.
- Limits: fixed values from `risk_limits.json`.

It writes:

- Approved orders with shares, entry limit, stop, target, and binding limit.
- Vetoed orders with reasons.

```mermaid
classDiagram
    class RiskGate {
        +status(equity, date)
        +check(portfolio, orders, regime)
        +record(event, symbol, r)
        +audit(approved, fills)
        +pause()
        +resume(equity)
        +kill()
    }

    class State {
        +peak_equity
        +date
        +day_start_equity
        +stopouts_today
        +entries_today
        +paused
        +killed
        +last_equity
        +closed_trades
        +sum_r
    }

    class Limits {
        +starting_equity
        +risk_per_trade_pct
        +max_position_pct
        +max_positions
        +max_per_sector
        +max_new_entries_per_day
        +gross_exposure_pct
        +min_price
        +min_avg_dollar_volume
        +min_stop_pct
        +max_stop_pct
        +min_reward_risk
        +daily_loss_halt_pct
        +max_stopouts_per_day
        +drawdown_reduce_pct
        +reduce_factor
        +drawdown_kill_pct
    }

    RiskGate --> State : "loads and saves"
    RiskGate --> Limits : "reads"
```

**Diagram sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/risk-gate/scripts/risk_gate.py:1-200](file://skills/risk-gate/scripts/risk_gate.py#L1-L200)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

#### Sizing Logic
For each approved buy:

1. Compute the risk budget: equity multiplied by the risk-per-trade percentage, adjusted by the size factor if the desk is in reduced mode.
2. Divide the risk budget by the stop distance to get raw shares.
3. Apply caps:
   - Risk cap: raw shares from the fixed risk budget.
   - Position cap: maximum 15% of equity divided by entry.
   - Exposure cap: remaining gross exposure allowed under the regime cap divided by entry.
   - Cash cap: available cash divided by entry.
4. Take the minimum of those caps.
5. Reject orders that violate field requirements, instrument restrictions, price thresholds, stop-distance bounds, reward-to-risk minimums, daily entry limits, position count limits, or sector concentration limits.

```mermaid
flowchart TD
    Start(["Proposed buy order"]) --> ValidateFields["Validate fields and instrument type"]
    ValidateFields --> PriceChecks["Minimum price and ADV checks"]
    PriceChecks --> StopBounds{"Stop distance 1.5%-8%?"}
    StopBounds -->|No| VetoStop["Veto"]
    StopBounds -->|Yes| RRCheck{"Reward:risk >= 2.0?"}
    RRCheck -->|No| VetoRR["Veto"]
    RRCheck -->|Yes| Capacity["Check already held, entries left,<br/>position count, sector limit"]
    Capacity --> Budget["Risk budget × size factor"]
    Budget --> Caps["Apply risk, position, exposure, cash caps"]
    Caps --> Shares["Shares = minimum of caps"]
    Shares --> Approve["Approve with shares and binding limit"]
```

**Diagram sources**
- [skills/risk-gate/scripts/risk_gate.py:120-200](file://skills/risk-gate/scripts/risk_gate.py#L120-L200)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

**Section sources**
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/risk-gate/scripts/risk_gate.py:1-200](file://skills/risk-gate/scripts/risk_gate.py#L1-L200)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

### Market Calendar and Competition Window
The market calendar identifies:

- Whether the market is open.
- Holidays, including Thanksgiving on 26 November 2026.
- Half-day sessions, closing at 13:00 New York time on 27 November 2026.
- The last competition session.
- Minutes since open and minutes to close during regular hours.

On the last session, the trader flattens the book before the early close. The schedule explicitly forbids new entries on 27 November.

**Section sources**
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [skills/market-calendar/scripts/session.py:1-52](file://skills/market-calendar/scripts/session.py#L1-L52)
- [README.md:78-104](file://README.md#L78-L104)
- [STRATEGY.md:55-61](file://STRATEGY.md#L55-L61)

## Dependency Analysis
The following diagram shows the main dependencies among strategy artifacts, prompts, skills, and configuration.

```mermaid
graph LR
    STRATEGY["STRATEGY.md"] --> PROMPTS["Agent prompts"]
    PROMPTS --> TRADER["Trader"]
    PROMPTS --> SCOUTS["Scouts"]
    PROMPTS --> REVIEWER["Reviewer"]
    SKILLS["Skills"] --> RISK_GATE["Risk gate"]
    SKILLS --> CALENDAR["Market calendar"]
    CONFIG["Risk limits JSON"] --> RISK_GATE
    TRADER --> RISK_GATE
    TRADER --> CALENDAR
    REVIEWER --> RISK_GATE
    README["README.md"] --> TRADER
    README --> PROMPTS
```

**Diagram sources**
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)
- [README.md:1-163](file://README.md#L1-L163)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [prompts/trader.md:1-80](file://prompts/trader.md#L1-L80)
- [prompts/reviewer.md:1-35](file://prompts/reviewer.md#L1-L35)

**Section sources**
- [STRATEGY.md:1-75](file://STRATEGY.md#L1-L75)
- [README.md:1-163](file://README.md#L1-L163)
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)
- [skills/risk-gate/SKILL.md:1-43](file://skills/risk-gate/SKILL.md#L1-L43)
- [skills/market-calendar/SKILL.md:1-17](file://skills/market-calendar/SKILL.md#L1-L17)
- [prompts/trader.md:1-80](file://prompts/trader.md#L1-L80)
- [prompts/reviewer.md:1-35](file://prompts/reviewer.md#L1-L35)

## Performance Considerations
Performance should be evaluated within the competition’s eight-session timeframe. The strategy is explicitly designed as a hypothesis tested over that period, not as a long-term proven edge.

Key considerations:

- **Sample size**: The strategy flag threshold activates after eight or more closed trades. With only eight sessions, small samples can dominate results.
- **Regime sensitivity**: Broad-market weakness reduces effectiveness. Risk-off days allow no new entries, which protects capital but reduces opportunity.
- **Execution realism**: Paper fills may be better than live fills. Order-tool lockdown depends on permission policies being applied correctly.
- **Run frequency**: If the broker does not support stop orders, stops are enforced only at scheduled runs. Additional runs around midday and pre-close help reduce slippage.
- **Credit cost**: Morning, midday, pre-close, and review runs consume credits; monitoring actual usage helps avoid running out before the final session.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

| Symptom | Likely cause | Recommended action |
|---|---|---|
| Session waits with requires_action | MCP tools default to ask for approval | Apply explicit tool permission policies so only the trader and concierge can place orders |
| Agent creation fails on mcp_toolset | Schema differs from permission-policy documentation | Remove the problematic toolset entry and rerun setup |
| Preflight marker not seen | Memory store is not a writable folder | Move persistence to a compatible memory API or object storage |
| Scripts not found | Skills mount at an unexpected path | Inspect the path reported by the agent and adjust accordingly |
| Moomoo MCP is not a URL | Local OpenD cannot be attached as a remote MCP server | Use the workshop connection method instead |
| No stop orders on paper account | Broker limitation | Add scheduled runs at additional times such as 11:30 and 14:30 New York time |
| Strategy average below -0.25R after eight trades | Negative expected value under current parameters | Require conviction 8+ ideas and await human review |
| Daily loss halt triggered | Day loss reached 2.5% or stop-out count reached three | No new entries that day; exits still allowed |
| Kill switch activated | Drawdown reached 8% from peak or manual kill requested | Cancel orders, sell everything, wait for human resume |

**Section sources**
- [README.md:134-163](file://README.md#L134-L163)
- [STRATEGY.md:63-75](file://STRATEGY.md#L63-L75)
- [skills/risk-gate/scripts/risk_gate.py:40-118](file://skills/risk-gate/scripts/risk_gate.py#L40-L118)

## Conclusion
This trading strategy is a disciplined, hypothesis-driven system. It focuses on liquid US stocks moving on fresh catalysts, restricts activity to favorable regimes, and enforces hard risk controls through deterministic code. The gap-and-hold and trend-breakout setups share common constraints: long-only exposure, defined initial stops, minimum reward-to-risk ratios, invalidation conditions, and strict position management.

The risk gate is the single source of truth for sizing and approval. Scouts propose, the trader executes only approved orders, and the reviewer audits outcomes. Over the eight-session competition window, performance evaluation should emphasize process discipline, adherence to limits, and the decision to escalate human review when the average result falls below -0.25R.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Appendix A: Key Risk Limits Summary
| Limit | Value |
|---|---|
| Starting equity | $100,000 |
| Risk per trade | 1.0% of equity |
| Maximum position size | 15% of equity |
| Maximum open positions | 6 |
| Maximum positions per sector | 2 |
| Maximum new entries per day | 3 |
| Gross exposure: risk on | 90% |
| Gross exposure: neutral | 50% |
| Gross exposure: risk off | 0% |
| Minimum price | $10 |
| Minimum average daily dollar volume | $50,000,000 |
| Stop distance bounds | 1.5% to 8% |
| Minimum reward-to-risk | 2.0 |
| Daily loss halt | 2.5% |
| Maximum stop-outs per day | 3 |
| Drawdown reduction trigger | 5% from peak |
| Reduce factor | 0.5 |
| Kill switch | 8% from peak |

**Section sources**
- [config/risk_limits.json:1-22](file://config/risk_limits.json#L1-L22)

### Appendix B: Modification Guidance
When modifying strategies within risk constraints:

- Do not let models change limits. Edit `risk_limits.json` manually, upload a new skill version, and document the change and reason.
- Tune entry filters, relative-volume thresholds, ATR multipliers, or session windows, but keep stop bounds, reward-to-risk minimums, exposure caps, and kill switches intact unless a human explicitly approves broader changes.
- Evaluate parameter changes against the eight-session timeframe and track whether they improve or worsen the average R result.
- Preserve the separation of duties: scouts propose, the risk gate sizes, the trader executes, and the reviewer audits.

**Section sources**
- [README.md:154-163](file://README.md#L154-L163)
- [STRATEGY.md:63-75](file://STRATEGY.md#L63-L75)
- [skills/risk-gate/SKILL.md:1-12](file://skills/risk-gate/SKILL.md#L1-L12)