# Trading Strategy Implementation

<cite>
**Referenced Files in This Document**
- [STRATEGY.md](file://STRATEGY.md)
- [README.md](file://README.md)
- [config/risk_limits.json](file://config/risk_limits.json)
- [skills/risk-gate/SKILL.md](file://skills/risk-gate/SKILL.md)
- [skills/risk-gate/scripts/risk_gate.py](file://skills/risk-gate/scripts/risk_gate.py)
- [prompts/desk-lead.md](file://prompts/desk-lead.md)
- [prompts/catalyst-scout.md](file://prompts/catalyst-scout.md)
- [prompts/momentum-scout.md](file://prompts/momentum-scout.md)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Hypothesis and Competition Window](#hypothesis-and-competition-window)
3. [Regime Filter System](#regime-filter-system)
4. [Stock Setups](#stock-setups)
5. [Options Add-On](#options-add-on)
6. [Exit Hierarchy](#exit-hierarchy)
7. [Strategy Evaluation Framework](#strategy-evaluation-framework)
8. [Separation of Duties](#separation-of-duties)
9. [Deterministic Risk Gate](#deterministic-risk-gate)
10. [Modification, Tuning, and Performance Evaluation](#modification-tuning-and-performance-evaluation)

## Introduction
This document explains the trading strategy implemented by the paper-trading desk: a hypothesis-driven system that targets liquid US stocks moving on fresh catalysts with unusual volume, holds them for one to three sessions, and restricts activity through regime filters and deterministic risk controls. The current implementation also includes long-only stock setups, bought options as an add-on, and explicit competition constraints ending on 27 November 2026.

The repository separates proposal from execution. Scouts propose ideas, the desk lead coordinates regime assessment and shortlisting, the risk gate computes deterministic position sizes and enforces hard limits, and only the trader places orders from an approved list. A reviewer audits fills and evaluates whether the strategy remains valid after enough trades have closed.

## Hypothesis and Competition Window
The core thesis is that liquid US stocks reacting to fresh, verifiable catalysts tend to continue in the same direction for one to three sessions, especially when broad-market conditions are supportive. The effect weakens when indices are falling. The desk does not claim this edge is proven; it treats it as a testable hypothesis evaluated over the eight-session competition window.

Key competition constraints include:

- US-listed stocks, plain ETFs, and bought calls or puts.
- Maximum 40% of equity exposure in any one name, including option notional plus any stock held in that name.
- Fills capped at 20% of the session's volume in that name.
- Maximum 200 orders per day across every account touched by the desk.
- No account reset during the contest; drawdowns are permanent.
- Scoring weights risk-adjusted return more than raw return, making drawdown and kill-switch behavior important.
- 26 November 2026 is Thanksgiving (closed); 27 November is a half day closing at 13:00 New York time and the final competition session.
- Calendar overlays block new entries on 25 and 27 November and halve the gross exposure cap on those dates.

```mermaid
flowchart TD
    Thesis["Liquid US stocks move on fresh catalysts<br/>for one to three sessions"] --> Regime["Regime filter gates activity"]
    Regime --> Setups["Stock setups and options add-on"]
    Setups --> RiskGate["Deterministic risk gate"]
    RiskGate --> Trader["Trader executes only approved orders"]
    Trader --> Reviewer["Reviewer audits results"]
    Reviewer --> Evaluation["Average result threshold flags strategy"]
```

**Diagram sources**
- [STRATEGY.md:1-9](file://STRATEGY.md#L1-L9)
- [STRATEGY.md:66-75](file://STRATEGY.md#L66-L75)

## Regime Filter System
Each morning, the desk lead classifies broad-market conditions into one of three regimes before delegating idea generation to scouts. The classification is based on SPY and QQQ trends, VIX levels, and daily index moves.

| Regime | Classification rule | Maximum gross exposure | New stock entries per run |
|---|---|---|---|
| Risk on | SPY and QQQ above their 20-day average, VIX below 20, neither index down more than 0.75% today | 95% | Up to 3 |
| Neutral | Any condition not matching risk-on or risk-off | 75% | Up to 3 |
| Risk off | SPY below its 50-day average, or VIX above 28, or either index down more than 1.5% today | 70% | Up to 3 |

Every proposed pick must score 5 or higher out of 10 in conviction, regardless of regime. The risk gate caps total new stock entries at six per day across runs. On 25 and 27 November, `calendar_overlays` override the table: no new entries are allowed and the gross exposure cap is multiplied by 0.5.

```mermaid
flowchart TD
    Start(["Morning regime assessment"]) --> Data["SPY and QQQ vs 20-day averages,<br/>VIX level, daily index moves"]
    Data --> CheckRiskOn{"SPY and QQQ above 20-day MA,<br/>VIX below 20,<br/>neither down more than 0.75%?"}
    CheckRiskOn -->|Yes| RiskOnState["Risk on<br/>Gross exposure: 95%<br/>New entries: up to 3"]
    CheckRiskOn -->|No| CheckRiskOff{"SPY below 50-day MA,<br/>or VIX above 28,<br/>or either down more than 1.5%?"}
    CheckRiskOff -->|Yes| RiskOffState["Risk off<br/>Gross exposure: 70%<br/>New entries: up to 3"]
    CheckRiskOff -->|No| NeutralState["Neutral<br/>Gross exposure: 75%<br/>New entries: up to 3"]
```

**Diagram sources**
- [STRATEGY.md:11-24](file://STRATEGY.md#L11-L24)
- [prompts/desk-lead.md:28-43](file://prompts/desk-lead.md#L28-L43)
- [config/risk_limits.json:6-12](file://config/risk_limits.json#L6-L12)

The regime is supplied to the risk gate via the `--regime` argument. The gate then applies the corresponding gross exposure cap from `risk_limits.json`, applies calendar overlays, and rejects new entries if the desk mode is HALT_DAY, PAUSED, or KILLED, or if the date falls under a blackout such as 25 or 27 November.

**Section sources**
- [STRATEGY.md:11-24](file://STRATEGY.md#L11-L24)
- [prompts/desk-lead.md:28-43](file://prompts/desk-lead.md#L28-L43)
- [config/risk_limits.json:6-12](file://config/risk_limits.json#L6-L12)
- [skills/risk-gate/scripts/risk_gate.py:227-241](file://skills/risk-gate/scripts/risk_gate.py#L227-L241)

## Stock Setups
The desk uses three long-only stock setups. All share the same universe and field requirements enforced by the risk gate.

### Universe and Common Requirements
- US-listed common stocks and plain ETFs.
- Price at least $10.
- Average daily dollar volume at least $50 million.
- No shorts, leveraged ETFs, or margin.
- One entry per symbol; adding to existing positions is rejected.
- Stop distance between 1.5% and 8% below entry.
- Minimum reward-to-risk ratio of 1.5.
- Each trade records an observable invalidation condition.
- Names with earnings before the next session are rejected by the scouts and desk lead.

### Setup 1: Gap and Hold
The gap-and-hold setup targets liquid stocks moving higher on a named, verifiable catalyst with unusual volume.

Concrete requirements:

- **Catalyst**: Named source from today or the previous evening, such as an earnings reaction, guidance change, analyst upgrade, contract win, or regulatory approval. Rumours and paid promotions are rejected.
- **Gap**: At least a 3% gap up from yesterday's close.
- **Relative volume**: At least 2x normal volume for the elapsed part of the day, or clearly unusual versus the 20-day average if intraday profiles are unavailable.
- **Intraday structure**: Price above the high of the first 15 minutes and not more than 3% above it.
- **Entry**: Current price or just above the opening range high.
- **Initial stop**: Just below the opening range low.
- **Target**: At least 1.5R above entry.
- **Invalidation**: An observable fact recorded per idea that proves the trade wrong, such as the price closing back below the opening range low.

Example scenario:

- A technology stock gaps up 4% after a named analyst upgrade published overnight.
- Relative volume is 2.5x for the time of day.
- Price remains above the first 15-minute high.
- The opening range low is $47.50 while the entry is near $49.00, giving roughly a 3.1% stop distance.
- The target is set so the reward is at least 1.5 times the initial stop distance.

```mermaid
flowchart TD
    Start(["Candidate identified"]) --> Universe["Price >= $10<br/>ADV >= $50M<br/>Common stock or plain ETF"]
    Universe --> Gap["Gap up >= 3%"]
    Gap --> Catalyst["Named catalyst from today or last night"]
    Catalyst --> RelVol["Relative volume >= 2x"]
    RelVol --> ORHigh["Price above first 15-minute high<br/>and within 3% of it"]
    ORHigh --> Entry["Entry at current price or just above opening range high"]
    Entry --> Stop["Stop below opening range low<br/>1.5%-8% below entry"]
    Stop --> Target["Target >= 1.5R above entry"]
    Target --> Invalid["Record observable invalidation"]
```

**Diagram sources**
- [STRATEGY.md:31-35](file://STRATEGY.md#L31-L35)
- [prompts/catalyst-scout.md:1-32](file://prompts/catalyst-scout.md#L1-L32)

### Setup 2: Trend Breakout
The trend-breakout setup targets sector leaders making new 20-day highs with volume confirmation.

Concrete requirements:

- **Sector strength**: Use top-three sectors based on five-session return.
- **Trend condition**: Price above both its 20-day and 50-day moving averages.
- **Breakout condition**: Today's price is above the highest close of the previous 20 sessions.
- **Relative volume**: At least 1.5x normal.
- **Entry**: Above the breakout level.
- **Initial stop**: Below today's low or 1.5 times the 14-day ATR below entry, whichever is nearer.
- **Stop bounds**: Must be between 1.5% and 8% below entry. If today's low is less than 1.5% away, use 1.5%; if more than 8% away, drop the idea.
- **Target**: At least 1.5R above entry.
- **Invalidation**: For example, a close back below the breakout level.

Example scenario:

- A technology stock is among the top three sectors measured over five sessions.
- Its price is above its 20-day and 50-day averages.
- Today's high closes above the previous 20-day high.
- Relative volume is 1.7x.
- The 14-day ATR is $1.20, so 1.5 times ATR equals $1.80.
- Today's low is $98.00 and entry is $100.00, so the stop is placed at $98.00 because it is nearer than $98.20 (entry minus 1.5 × ATR).
- The target is set so the reward is at least 1.5 times the $2.00 stop distance.

```mermaid
flowchart TD
    Start(["Sector ranking"]) --> TopSectors["Top three sectors by five-session return"]
    TopSectors --> Leaders["Check liquid leaders in those sectors"]
    Leaders --> MAs["Price above 20-day and 50-day averages"]
    MAs --> Breakout["Price above highest close of previous 20 sessions"]
    Breakout --> Volume["Relative volume >= 1.5x"]
    Volume --> StopCalc["Stop = nearer of today's low<br/>or entry - 1.5 × ATR(14)"]
    StopCalc --> Bounds{"Stop 1.5%-8% below entry?"}
    Bounds -->|No| Reject["Drop candidate"]
    Bounds -->|Yes| Target["Target >= 1.5R"]
    Target --> Invalidation["Record breakout invalidation"]
```

**Diagram sources**
- [STRATEGY.md:31-35](file://STRATEGY.md#L31-L35)
- [prompts/momentum-scout.md:1-51](file://prompts/momentum-scout.md#L1-L51)

### Setup 3: Pullback and Reclaim
The pullback-and-reclaim setup is designed to find leaders that remain in an uptrend but temporarily pulled back, then reclaimed strength. It can trigger while broader indexes are weaker.

Concrete requirements:

- **Uptrend intact**: Price above its 50-day average, or above its 20-day average with a five-session return better than QQQ's.
- **Pullback**: The lowest close of the last five sessions is 4% or more below the highest close of the previous 20 sessions.
- **Reclaim**: Today's price is above the prior session's high and the first 15 minutes' high, and the stock is up on the day.
- **Volume**: Normal or better, at least 1.0x relative volume.
- **Entry**: Above the reclaim levels described above.
- **Initial stop**: Below today's low.
- **Stop bounds**: Must be between 1.5% and 8% below entry.
- **Target**: At least 1.5R above entry.
- **Invalidation**: For example, the stock trades back below today's low.

```mermaid
flowchart TD
    Start(["Leader still in uptrend"]) --> Uptrend["Above 50-day MA,<br/>or above 20-day MA with better five-session return vs QQQ"]
    Uptrend --> Pullback["Lowest close of last 5 sessions<br/>>= 4% below highest close of previous 20 sessions"]
    Pullback --> Reclaim["Above prior session's high<br/>and first 15-minute high,<br/>stock up on day"]
    Reclaim --> Volume["Relative volume >= 1.0x"]
    Volume --> Stop["Stop below today's low<br/>1.5%-8% below entry"]
    Stop --> Target["Target >= 1.5R"]
    Target --> Invalidation["Record reclaim invalidation"]
```

**Diagram sources**
- [STRATEGY.md:31-35](file://STRATEGY.md#L31-L35)
- [prompts/momentum-scout.md:30-47](file://prompts/momentum-scout.md#L30-L47)

**Section sources**
- [STRATEGY.md:31-35](file://STRATEGY.md#L31-L35)
- [prompts/catalyst-scout.md:1-32](file://prompts/catalyst-scout.md#L1-L32)
- [prompts/momentum-scout.md:1-51](file://prompts/momentum-scout.md#L1-L51)

## Options Add-On
Bought calls and puts are an optional add-on, not a replacement for the stock setups. They allow the desk to express directional views without shorting stock, while keeping maximum loss limited to the premium paid.

Concrete rules:

- **Allowed structures**: Buy a call or buy a put only. No spreads, no selling premium, and no naked positions.
- **Allowed underlyings**: NVDA, AMD, AVGO, MU, TSM, MSFT, AAPL, GOOGL, META, AMZN, NFLX, TSLA, ORCL, CRM, PLTR, QQQ, SMH.
- **Premium per trade**: Up to $1,500, treated as the full risk for that option trade.
- **Total premium**: Up to $5,000 across at most four option positions, one per underlying.
- **Daily limit**: Three new option positions per day, up to two per desk run.
- **Expiry**: 21 days or more away when bought.
- **Contract quality**: Delta between 0.30 and 0.70, open interest at least 500, bid-ask spread at most 10%, minimum premium $0.50.
- **Exits**: Sell at half the premium (stop), double the premium (target), on the idea's invalidation, or before the underlying's earnings.
- **Close-out**: Every option is sold on 25 November; no new options are bought from that date.
- **Name cap**: Option notional plus stock in the same name stays under 40% of equity.
- **Execution**: Because the paper account may not support stop orders, option stops are checked at each scheduled run. A sell attempt is retried once if the limit order does not fill.

Option sizing is fully deterministic in the risk gate. For each approved option buy, the gate computes contracts using multiple caps: premium-per-trade, total premium, per-name notional, remaining gross exposure, and available cash. The gate sets the stop at 50% of the premium and the target at 100% of the premium.

```mermaid
flowchart TD
    Start(["Proposed option buy"]) --> Symbol["Contract code like NVDA261218P150000"]
    Symbol --> Underlying["Underlying must be on allowed list"]
    Underlying --> Expiry["21+ days to expiry"]
    Expiry --> Quote["Bid, ask, delta, open interest, spread checks"]
    Quote --> Caps["Premium-per-trade, total premium,<br/>name notional, exposure cap, cash cap"]
    Caps --> Contracts["Contracts = minimum of caps"]
    Contracts --> Targets["Stop = 50% of premium<br/>Target = 100% of premium"]
```

**Diagram sources**
- [STRATEGY.md:42-60](file://STRATEGY.md#L42-L60)
- [skills/risk-gate/SKILL.md:33-64](file://skills/risk-gate/SKILL.md#L33-L64)
- [skills/risk-gate/scripts/risk_gate.py:201-279](file://skills/risk-gate/scripts/risk_gate.py#L201-L279)
- [config/risk_limits.json:13-54](file://config/risk_limits.json#L13-L54)

**Section sources**
- [STRATEGY.md:42-60](file://STRATEGY.md#L42-L60)
- [skills/risk-gate/SKILL.md:33-64](file://skills/risk-gate/SKILL.md#L33-L64)
- [skills/risk-gate/scripts/risk_gate.py:201-279](file://skills/risk-gate/scripts/risk_gate.py#L201-L279)
- [config/risk_limits.json:13-54](file://config/risk_limits.json#L13-L54)

## Exit Hierarchy
Exits are managed by the trader during every scheduled run. The hierarchy differs slightly between stock and option positions.

### Stock Exits
1. **Stop hit**: Sell all shares.
2. **Scaling at +1.5R**: When the last price reaches entry plus 1.5 times the initial stop distance, sell half and move the stop to entry.
3. **Trailing after scaling**: Once scaled, raise the stop to the higher of entry and the prior session's low. Stops may never be lowered.
4. **Time-based exit**: If a position has been held for three sessions or more and is below entry plus 0.5R, sell all.
5. **Idea invalidation**: If the recorded invalidation condition occurs, sell all.
6. **Earnings avoidance**: Before the next open, sell any position with an earnings report.
7. **Final session flattening**: On 27 November, cancel all orders and sell everything before the early close.

### Option Exits
1. Bid at or below the stop: sell all contracts.
2. Bid at or above the target: sell all contracts.
3. The stated invalidation on the underlying has happened: sell all contracts.
4. `close_options` is true, the last session, the underlying reports earnings before the next open, or the option expires within seven days: sell all contracts.

```mermaid
flowchart TD
    Start(["Position check"]) --> StopHit["Last price <= stop?"]
    StopHit -->|Yes| FullExit["Sell all<br/>Record stopout result"]
    StopHit -->|No| ScaleCheck["Last price >= entry + 1.5R<br/>and not yet scaled?"]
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
- [STRATEGY.md:62-65](file://STRATEGY.md#L62-L65)
- [prompts/trader.md:28-65](file://prompts/trader.md#L28-L65)

**Section sources**
- [STRATEGY.md:62-65](file://STRATEGY.md#L62-L65)
- [prompts/trader.md:28-65](file://prompts/trader.md#L28-L65)

## Strategy Evaluation Framework
The evaluation framework treats the strategy as a testable hypothesis rather than a proven edge. After eight or more closed trades, the desk computes the average result in R multiples.

Key rules:

- Compute the average result after eight or more closed trades.
- If the average result is below -0.25R, flag the strategy.
- While flagged, take only ideas with conviction 8 or higher until a human reviews the strategy.
- The flag is represented by `$DESK_HOME/state/strategy_flag.json`.
- The reviewer writes the flag, updates lessons, metrics, and the dashboard, and ensures the end-of-day summary includes the numbers.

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
- [STRATEGY.md:77-80](file://STRATEGY.md#L77-L80)
- [prompts/desk-lead.md:48-53](file://prompts/desk-lead.md#L48-L53)

**Section sources**
- [STRATEGY.md:77-80](file://STRATEGY.md#L77-L80)
- [prompts/desk-lead.md:48-53](file://prompts/desk-lead.md#L48-L53)

## Separation of Duties
The system enforces strict role boundaries so models cannot independently size positions or bypass deterministic controls.

| Role | Can do | Cannot do |
|---|---|---|
| Scouts and desk lead | Propose ideas, assess regime, challenge bear cases, select shortlist | Place orders |
| Risk gate | Size positions, approve or veto orders, enforce limits, track state | Make subjective trading decisions |
| Trader | Place approved orders, manage positions and exits | Choose what to buy |
| Reviewer | Audit fills, reconcile metrics, write review and lessons | Change risk limits |
| Owner or human operator | Pause, resume, kill, flatten, modify limits explicitly | Bypass deterministic logic silently |

Order-tool lockdown further ensures that only the trader can place paper orders. The README documents that live-order tools are blocked for every agent. The system acknowledges that model-based breaches are detected nightly rather than prevented at runtime, so tool permissions and auditing are essential.

**Section sources**
- [STRATEGY.md:82-93](file://STRATEGY.md#L82-L93)
- [README.md:128-163](file://README.md#L128-L163)
- [prompts/trader.md:1-15](file://prompts/trader.md#L1-L15)

## Deterministic Risk Gate
The risk gate is the only component that computes position size. It reads portfolio state, proposed orders, the regime, and numerical limits from `risk_limits.json`. It writes approved orders with binding sizes and vetoed orders with reasons.

### Modes
| Mode | Meaning | New entries |
|---|---|---|
| NORMAL | Full size | Allowed |
| REDUCED | Drawdown from peak reached 5%; size halved | Allowed |
| HALT_DAY | Daily loss reached 2.5% or stop-outs reached four | Not allowed |
| PAUSED | Human paused the desk | Not allowed |
| KILLED | Kill switch activated; flatten all | Not allowed |

### Sizing Logic for Stocks
For each approved stock buy:

1. Compute the risk budget: equity multiplied by the risk-per-trade percentage, adjusted by the size factor if the desk is in reduced mode.
2. Divide the risk budget by the stop distance to get raw shares.
3. Apply caps:
   - Risk cap: raw shares from the fixed risk budget.
   - Position cap: maximum 15% of equity divided by entry.
   - Exposure cap: remaining gross exposure allowed under the regime cap divided by entry.
   - Cash cap: available cash divided by entry.
4. Take the minimum of those caps.
5. Reject orders that violate field requirements, instrument restrictions, price thresholds, stop-distance bounds, reward-to-risk minimums, daily entry limits, position count limits, or sector concentration limits.

### Sizing Logic for Options
For each approved option buy:

1. Treat the premium as the full risk for that option trade.
2. Validate the contract code, underlying, expiry, quote quality, delta, open interest, spread, and premium.
3. Apply caps:
   - Premium per trade.
   - Total premium across option positions.
   - Per-name notional cap of 40% of equity.
   - Remaining gross exposure.
   - Available cash.
4. Compute contracts as the minimum of those caps.
5. Set the stop at 50% of the premium and the target at 100% of the premium.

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
        +option_entries_today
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
        +allow_short
        +allow_options
        +options
        +calendar_overlays
    }

    RiskGate --> State : "loads and saves"
    RiskGate --> Limits : "reads"
```

**Diagram sources**
- [skills/risk-gate/SKILL.md:1-32](file://skills/risk-gate/SKILL.md#L1-L32)
- [skills/risk-gate/scripts/risk_gate.py:1-199](file://skills/risk-gate/scripts/risk_gate.py#L1-L199)
- [config/risk_limits.json:1-71](file://config/risk_limits.json#L1-L71)

#### Status and State Tracking
The status command rolls the day when needed, updates peak equity, computes drawdown and day-loss percentages, and returns the desk mode along with supporting values such as `new_entries_allowed`, `flatten_all`, `size_factor`, `drawdown_pct`, `day_loss_pct`, `stopouts_today`, `entries_today`, `option_entries_today`, and `close_options`.

The record command increments entry counts, stop-out counts, closed-trade counts, and cumulative R. The audit command compares approved buys against actual fills and exits with code 2 if any breach is found.

```mermaid
flowchart TD
    Start(["Proposed order"]) --> Side{"Buy or sell?"}
    Side -->|Sell| SellChecks["Hold exists?<br/>Quantity available?"]
    SellChecks --> SellApprove["Approve sell"]
    Side -->|Buy| Instrument{"Stock or option?"}
    Instrument -->|Stock| StockFlow["Field validation<br/>Price, ADV, stop bounds, RR<br/>Position and sector caps"]
    Instrument -->|Option| OptionFlow["Contract validation<br/>Underlying, expiry, delta, spread<br/>Premium and notional caps"]
    StockFlow --> SizeStock["Shares = min(risk, position, exposure, cash caps)"]
    OptionFlow --> SizeOption["Contracts = min(premium, total, notional, exposure, cash caps)"]
    SizeStock --> ApproveStock["Approve with shares and binding_limit"]
    SizeOption --> ApproveOption["Approve with contracts, stop, target"]
```

**Diagram sources**
- [skills/risk-gate/scripts/risk_gate.py:227-407](file://skills/risk-gate/scripts/risk_gate.py#L227-L407)
- [config/risk_limits.json:1-71](file://config/risk_limits.json#L1-L71)

**Section sources**
- [skills/risk-gate/SKILL.md:1-64](file://skills/risk-gate/SKILL.md#L1-L64)
- [skills/risk-gate/scripts/risk_gate.py:1-407](file://skills/risk-gate/scripts/risk_gate.py#L1-L407)
- [config/risk_limits.json:1-71](file://config/risk_limits.json#L1-L71)

## Modification, Tuning, and Performance Evaluation
When modifying strategies within risk constraints:

- Do not let models change limits. Edit `risk_limits.json` manually, upload a new skill version, and document the change and reason.
- Tune entry filters, relative-volume thresholds, ATR multipliers, session windows, or conviction scoring, but keep stop bounds, reward-to-risk minimums, exposure caps, daily loss halt, drawdown response, and kill switch intact unless a human explicitly approves broader changes.
- Evaluate parameter changes against the eight-session timeframe and track whether they improve or worsen the average R result.
- Preserve the separation of duties: scouts propose, the desk lead coordinates, the risk gate sizes, the trader executes, and the reviewer audits.
- Keep calendar overlays for 25 and 27 November unless the competition schedule itself changes.

Recommended performance evaluation focuses on:

- Whether the average result across eight or more closed trades stays above -0.25R.
- Whether regime classification reduces false signals during weakness.
- Whether the three stock setups together provide enough ideas under different market conditions.
- Whether the options add-on improves risk-adjusted returns without violating the 40% per-name cap.
- Whether the deterministic risk gate prevents overexposure, excessive position concentration, and unchecked drawdown.
- Whether the trader's exit hierarchy consistently scales winners, trails stops, enforces time stops, avoids earnings, and flattens on the final session.

```mermaid
flowchart TD
    Proposal["Scout proposes setup"] --> DeskLead["Desk lead scores and selects"]
    DeskLead --> RiskGate["Risk gate validates and sizes"]
    RiskGate --> Approved["Approved order"]
    Approved --> Trader["Trader executes and manages"]
    Trader --> Reviewer["Reviewer audits and measures"]
    Reviewer --> Decision["Keep, tune parameters, or escalate human review"]
```

**Diagram sources**
- [STRATEGY.md:82-93](file://STRATEGY.md#L82-L93)
- [README.md:164-188](file://README.md#L164-L188)

**Section sources**
- [STRATEGY.md:82-93](file://STRATEGY.md#L82-L93)
- [README.md:164-188](file://README.md#L164-L188)
- [config/risk_limits.json:1-71](file://config/risk_limits.json#L1-L71)