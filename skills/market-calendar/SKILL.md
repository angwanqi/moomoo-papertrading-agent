---
name: market-calendar
description: US equity market session clock for the 17-28 November 2026 competition window. Use at the start of any trading run to find out whether the market is open, how long until the close, and whether today is a holiday, half day or the last session.
---

# Market calendar

Run `scripts/session.py`. It prints one JSON object:

- `is_trading_day`, `closed_reason`: 26 Nov 2026 (Thanksgiving) is closed.
- `is_half_day`: 27 Nov 2026 closes at 13:00 New York time.
- `phase`: `pre_market`, `open`, `after_close` or `closed`.
- `minutes_since_open`, `minutes_to_close`: only while the market is open.
- `is_last_session`: true on 27 Nov 2026, the final session of the competition.
- `now_et`, `now_sgt`, `trading_date`.

If `is_trading_day` is false, or `phase` is not what your run expects, log one journal line and stop.
