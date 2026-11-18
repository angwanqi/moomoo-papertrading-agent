# Strategy and risk design

## Thesis

Liquid US stocks that move on a fresh, verifiable catalyst with unusual volume tend to keep moving
in the same direction for one to three sessions. The effect is weaker when the broad market is
falling. The desk takes only those setups, only when the market regime allows, with a fixed risk
budget per trade and a hard stop. This is a hypothesis to be tested over eight sessions, not a
proven edge.

## Regime filter (set every morning by desk-lead)

| Regime | Rule | Maximum gross exposure | New entries |
|---|---|---|---|
| Risk on | SPY and QQQ above 20-day average, VIX below 20, neither index down more than 0.75% today | 90% | Up to 3 |
| Neutral | Anything else | 50% | Up to 1 |
| Risk off | SPY below 50-day average, or VIX above 28, or either index down more than 1.5% today | 0% | None |

## Setups (long only)

| Setup | Entry conditions | Initial stop |
|---|---|---|
| Gap and hold | Gap up 3% or more on a named catalyst, relative volume 2x or more, above the first 15 minutes' high | Below the opening range low |
| Trend breakout | New 20-day high, relative volume 1.5x or more, above 20-day and 50-day averages, top-3 sector over five sessions | Below today's low or 1.5 x ATR(14), whichever is nearer |

Universe: US-listed common stocks and plain ETFs, price 10 or more, average daily dollar volume
50 million or more. No options, shorts, leveraged ETFs or margin.

## Exits

1. Stop hit: sell all.
2. At +2R: sell half and move the stop to entry.
3. After scaling: trail the stop under the prior session's low.
4. Time stop: below +0.5R after three sessions.
5. Idea invalidated (each trade records its own invalidation condition).
6. Never hold through an earnings report.
7. Last session (27 Nov): flatten before the 13:00 New York close.

## Risk controls (enforced in code by the risk-gate skill)

| Control | Limit |
|---|---|
| Risk per trade | 1.0% of equity |
| Position size cap | 15% of equity |
| Open positions | 6 |
| Positions per sector | 2 |
| New entries per day | 3 |
| Stop distance | 1.5% to 8% of entry |
| Minimum reward to risk | 2.0 |
| Daily loss halt | 2.5% from the day's opening equity: no new entries that day |
| Stop-outs per day | 3: no new entries that day |
| Drawdown response | 5% from peak: position size halved |
| Kill switch | 8% from peak: cancel orders, sell everything, stop until a human resumes |
| Human controls | Pause, resume, kill, flatten, by Telegram; each one is logged |

## Strategy invalidation

After eight or more closed trades, an average result below -0.25R flags the strategy. The desk
then takes only conviction 8+ ideas until a human reviews it.

## Separation of duties

- Scouts and desk-lead propose. They cannot place orders.
- The risk gate sizes and approves in code. No model computes a position size.
- Only the trader places orders, and only from the approved list.
- The reviewer audits every fill against the approvals each night.
- The Advisor argues the bear case before any order is written.

## Known limits

- Order-tool lockdown depends on per-tool permission policies being set after preflight.
- The trader is a model following the approved list; the nightly audit detects a breach, it does
  not prevent one.
- If the paper account has no stop orders, stops are enforced only at each scheduled run.
- Paper fills can be better than live fills. Results do not predict live returns.
