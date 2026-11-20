# Improvement log

Entries follow `improvements/PLAYBOOK.md`. Newest pass at the bottom.

# Pass 1 · Wed 18 Nov 2026, 11:10 New York (mid-session, first trading day)

Based on 11 runs and 59 credits. No closed trades and no nightly review yet, so nothing here is
judged by results.

## I-001 · Skip the Advisor when no idea reaches the shortlist
- Status: proposed
- Kind: process
- Evidence: In the two full desk runs on 18 Nov (10:25, `sess_00vvowowipz40g2kjvty`; 10:35,
  `sess_00vvpryrk5j40ostp3dq`) the best idea scored 4/10. Step 6 of the desk lead's procedure
  drops anything under 6, so the shortlist was empty, yet the Advisor was still consulted. It cost
  6.3 and 7.7 model credits: 32% of each run (19.9 and 24.1 credits).
- Change: `prompts/desk-lead.md` step 7, add: "If no idea scored 6 or higher, skip the Advisor,
  write an empty `orders.json` and go to step 9."
- Expected effect: about 7 credits saved on every desk run that finds nothing. With three desk
  runs a day that is up to 20 credits a day. No effect on trades: the Advisor can only remove
  ideas, and there are none to remove.
- Check: next session. Advisor credits should be 0 in any run whose top score is under 6.
- Result:

## I-002 · Momentum scout never uses the broker's screener
- Status: proposed
- Kind: procedure
- Evidence: `capabilities.json` lists `quote_stock_screen`, and step 1 of the scout's procedure
  says to use a listed screener. In both runs it made no screener call. It made 11 and 14
  `quote_cur_kline` calls on the fixed list of ten large caps in the top three sectors and returned
  zero ideas both times. In the same runs the catalyst scout's screen found 208 US names up 3% or
  more.
- Change: `prompts/momentum-scout.md` step 1, name the tool and the filter: "Call
  `quote_stock_screen` for US stocks, price 10 or more, 20-day average dollar volume 50 million or
  more, up on the day, sorted by relative volume. Check the top 15 against step 4. Use steps 2 and
  3 only if the screener call fails." Step 4 (the entry rules) is unchanged.
- Expected effect: the scout looks at names that are actually breaking out, not ten fixed tickers.
  It widens where the desk looks, not what qualifies.
- Check: two sessions. At least one screener call per momentum run, and count the names that pass
  step 4. If the count is still zero after two sessions, the entry rules are the constraint.
- Result:

## I-003 · Gap-and-hold stop below the opening range makes 2R unreachable on big gaps
- Status: watching (1 of 3 observations)
- Kind: strategy
- Evidence: TJX, 18 Nov. The opening-range low put the stop 6.5% under entry, so the 2R target
  was 161.89 against resistance at 148.57. Reward to risk scored 0 of 2 and the idea scored 4/10.
  The owner then bought it as `owner_directed` (104 shares at 143.311). Its outcome is the first
  data point on whether that rejection was right.
- Change: none yet.
- Expected effect:
- Check: add every gap-and-hold rejected on reward to risk, and what the stock did over the next
  three sessions.
- Result:

## I-004 · VIX lookup costs a web search and often returns nothing usable
- Status: watching (3 of 3 runs, 1 session)
- Kind: process
- Evidence: 18 Nov. The broker has no valid VIX quote. The desk lead searched the web in each
  run and got "unavailable" once and an untimestamped 23.86 once. SPY was already below its
  50-day average, so VIX could not have changed the regime in any of them.
- Change: none yet. Candidate: skip the VIX lookup when SPY alone already sets `risk_off`.
- Expected effect:
- Check: needs a second session before proposing.
- Result:

## I-005 · Owner-directed: looser stock rules, technology focus, pullback setup, bought options
- Status: applied 18 Nov 21:20 ET on the owner's go-ahead (risk-gate skill version 1795054645447365;
  options-scout v1, desk-lead v9, trader, reviewer and both other scouts v8). First run under the
  new rules: desk-morning, 19 Nov 09:50 ET.
- Kind: strategy and risk limits (owner decision, so the evidence table does not apply)
- Evidence: 17 and 18 Nov. One order in two sessions (TJX, owner-directed). Best desk score on
  18 Nov was 4/10 in `risk_off`, which allowed one entry at conviction 8 under a 25% gross cap.
- Change: risk-off gross cap 25% to 50%; two entries per run in neutral and risk-off; conviction
  floor 6 in every regime; positions per sector 2 to 4; momentum scout works a fixed technology
  list and gains `pullback_reclaim`; new `options-scout`; the risk gate sizes bought calls and
  puts in contracts under a US$1,000 per trade and US$3,000 total premium cap, with every option
  closed on 25 Nov. Risk per trade, daily loss halt, drawdown response and kill switch unchanged.
- Expected effect: more entries per session. Expected cost: about 4 to 5 more credits per desk
  run for the third scout, and a lower average idea score.
- Check: entries per session, average R per setup, and option results separately from stock
  results. Option order test passed on 18 Nov 20:23 ET (order 3148692, NVDA 18 Dec 150 call,
  1 contract at 4.70, accepted then cancelled, nothing filled). A fill is still untested.
- Result:

## I-006 · Owner-directed final-week sprint: lower bar, more exposure, bigger options
- Status: approved 19 Nov by the owner ("I think you are too conservative", only a few days left)
- Kind: strategy and risk limits (owner decision, so the evidence table does not apply)
- Evidence: 17 and 18 Nov produced one position (TJX, owner-directed). On 18 Nov six ideas were
  scored and none was accepted; the best was 4/10 in `risk_off`. With new entries blocked on 25
  and 27 Nov, only four entry sessions remained (19, 20, 23, 24 Nov).
- Change: conviction floor 6 to 5; up to three stock picks per run in every regime; daily stock
  entries 3 to 6; gross caps 95/75/70 (risk_on/neutral/risk_off); positions per sector 5; minimum
  reward to risk 2.0 to 1.5 and scale half at +1.5R; stop-outs per day 4; options premium
  US$1,500 a trade and US$5,000 total across 4 positions, 3 new a day; extra desk scan at 14:30
  New York. Risk per trade, position cap, daily loss halt, drawdown response and kill switch
  unchanged.
- Expected effect: one to three new positions a session instead of zero to one; more stop-outs
  and a lower average setup score. Contest scoring favours risk-adjusted return, so this trades
  rank variance for participation.
- Check: fills per session and open positions on 19, 20, 23 and 24 Nov; average R at the review;
  drawdown stays under the 5% reduce trigger.
- Result:
