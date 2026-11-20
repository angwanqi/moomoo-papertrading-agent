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
| Risk on | SPY and QQQ above 20-day average, VIX below 20, neither index down more than 0.75% today | 95% | Up to 3 per run |
| Neutral | Anything else | 75% | Up to 3 per run |
| Risk off | SPY below 50-day average, or VIX above 28, or either index down more than 1.5% today | 70% | Up to 3 per run |

Every pick needs a conviction score of 5 or higher out of 10, in every regime. The gate caps new
stock entries at six per day across runs.

Changed on 18 Nov 2026 by the owner: risk off previously allowed 0% exposure and no entries. SPY
was about 4% below its 50-day average, which would have kept the desk flat for most of the
contest. Every other limit is unchanged.

Changed on 19 Nov 2026 by the owner, who wants more trades and a technology focus: risk off gross
cap 25% to 50%; risk off entries from one per run at conviction 8 to two per run at conviction 6;
neutral entries from one to two per run; positions per sector 2 to 4; a pullback setup added;
bought calls and puts allowed under the limits below. Risk per trade, the daily loss halt, the
drawdown response and the kill switch are unchanged.

On 25 and 27 November `calendar_overlays` overrides the table: no new entries and the gross cap is
halved. 25 November is the session before Thanksgiving; 27 November is a half day and the last
session of the competition.

Changed on 19 November 2026, final-week sprint: conviction floor 6 to 5; up to three picks per run
in every regime and six new stock entries per day; gross caps 95/75/70; positions per sector 5;
minimum reward to risk 2.0 to 1.5 with half sold at +1.5R; stop-outs per day 4; options up to
US$1,500 a trade and US$5,000 in total across four positions, three new a day; two entry scans
added at 10:30 and 14:30 New York time. The 1% risk budget, the 15% position cap, the daily loss
halt, the drawdown response and the kill switch are unchanged.

The owner's reason: the contest ends on 27 November with only four entry sessions left (19, 20, 23
and 24 November; 25 and 27 block new entries), and the desk had taken one position in two
sessions. More activity means a lower average idea score and a higher chance of stop-outs; the
risk controls bound the damage but do not remove it.

## Stock setups (long only)

| Setup | Entry conditions | Initial stop |
|---|---|---|
| Gap and hold | Gap up 3% or more on a named catalyst, relative volume 2x or more, above the first 15 minutes' high | Below the opening range low |
| Trend breakout | New 20-day high, relative volume 1.5x or more, above 20-day and 50-day averages | Below today's low or 1.5 x ATR(14), whichever is nearer |
| Pullback and reclaim | Uptrend intact (above the 50-day average, or above the 20-day and ahead of QQQ over five sessions), pulled back 4% or more from the 20-day closing high, today above the prior session's high and the first 15 minutes' high, volume at normal or better | Below today's low |

Universe: US-listed common stocks and plain ETFs, price 10 or more, average daily dollar volume
50 million or more. The momentum scout works a fixed list of about 28 liquid technology names
(semiconductors, software, internet, mega-cap) first. No shorts, leveraged ETFs or margin.

One-day exception, 19 Nov 2026, owner-directed: `ipo_day` on ANT (Anthropic's first session),
a breakout above its first 30 minutes' high. It never triggered: ANT opened at 111.50 and fell to
a 92.72 low.

One-day exception, 20 Nov 2026, owner-directed: `ipo_reclaim` on ANT. One entry only, if ANT stays
above the first-day low of 92.72 and breaks above its own first 30 minutes' high, with the stop
just under 92.72 and no wider than 8%. The risk gate sizes it at the usual 1% risk.

## Options (bought calls and puts only)

| Rule | Limit |
|---|---|
| Structures | Buy a call or buy a put. No spreads, no selling premium |
| Underlyings | NVDA, AMD, AVGO, MU, TSM, MSFT, AAPL, GOOGL, META, AMZN, NFLX, TSLA, ORCL, CRM, PLTR, QQQ, SMH |
| Premium per trade | US$1,500 (the whole premium is treated as the risk) |
| Premium in total | US$5,000 across at most 4 option positions, one per underlying |
| New option positions | 3 per day, up to 2 per desk run |
| Expiry | 21 days or more away when bought |
| Contract | Delta 0.30 to 0.70, open interest 500 or more, bid-ask spread 10% or less |
| Exits | Sell at half the premium (stop) or at double (target); on the idea's invalidation; before the underlying's earnings |
| Close-out | Every option is sold on 25 November; none bought from that date |
| Name cap | Option notional plus stock in the same name stays under 40% of equity |

A call needs the underlying in an uptrend and strong on the day; a put needs it below its 20-day
average and breaking the prior session's low. Puts are how the desk can act on weakness, since it
does not short stock. The account has no stop orders, so option stops are checked at each
scheduled run (every 30 minutes) and an option can lose more than half its premium between checks.
The most the desk can lose on options is the premium paid.

## Exits

1. Stop hit: sell all.
2. At +1.5R: sell half and move the stop to entry.
3. After scaling: trail the stop under the prior session's low.
4. Time stop: below +0.5R after three sessions.
5. Idea invalidated (each trade records its own invalidation condition).
6. Never hold through an earnings report.
7. Last session (27 Nov): flatten by 12:40 New York time. The close is at 13:00, the last 20
   minutes are thin and the contest scores mark to the close, so an unfilled market order there is
   the expensive failure mode.

## Contest constraints

- US-listed stocks, ETFs and options; this desk trades stocks, plain ETFs and bought options.
- 40% of equity maximum in any one name, including options notional.
- Fills are capped at 20% of the session's volume in that name.
- 200 orders per day maximum, across every account the desk touches.
- No account reset: a drawdown is permanent for the competition.
- Scoring weights risk-adjusted return more than raw return, so the drawdown and kill-switch
  controls matter as much as the entry rule.
- 26 November is closed (Thanksgiving). 27 November is a half day with a 13:00 New York close and
  is the last session.

## Risk controls (enforced in code by the risk-gate skill)

| Control | Limit |
|---|---|
| Risk per trade | 1.0% of equity |
| Position size cap | 15% of equity |
| Open positions | 6 |
| Positions per sector | 5 |
| New entries per day | 6 |
| Stop distance | 1.5% to 8% of entry |
| Minimum reward to risk | 1.5 |
| Options | Contracts, stop and target are computed by the gate; the caps in the options table are checked in code |
| Daily loss halt | 2.5% from the day's opening equity: no new entries that day |
| Stop-outs per day | 4: no new entries that day |
| Drawdown response | 5% from peak: position size halved |
| Kill switch | 8% from peak: cancel orders, sell everything, stop until a human resumes |
| Human controls | Pause, resume, kill, flatten; each is a manual `risk_gate.py` command and is logged |

## Strategy invalidation

After eight or more closed trades, an average result below -0.25R flags the strategy. The desk
then takes only conviction 8+ ideas until a human reviews it.

## Separation of duties

- Three scouts (catalyst, momentum, options) and desk-lead propose. They cannot place orders.
- The risk gate sizes and approves in code. No model computes a position size.
- Only the trader places orders, and only from the approved list.
- The reviewer audits every fill against the approvals each night.
- The Advisor argues the bear case before any order is written.

## Documented but not funded

Volatility-core rotation, pairs trades, option spreads, selling premium and any short stock leg
are out of scope for this eight-session window. Each would need its own entry, sizing and exit
rules, and the desk already runs more setups than eight sessions can validate. They are recorded here so a later version does not
re-invent them, not because the desk trades them.

## Known limits

- Order-tool lockdown depends on per-tool permission policies being set after preflight.
- The trader is a model following the approved list; the nightly audit detects a breach, it does
  not prevent one.
- If the paper account has no stop orders, stops are enforced only at each scheduled run.
- Paper fills can be better than live fills. Results do not predict live returns.
