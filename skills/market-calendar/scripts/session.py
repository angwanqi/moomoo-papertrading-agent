#!/usr/bin/env python3
"""US equity session clock for the competition window. Prints one JSON object.

Usage: session.py [--now 2026-11-17T09:50:00-05:00]
"""
import argparse
import datetime as dt
import json
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SGT = ZoneInfo("Asia/Singapore")
HOLIDAYS = {"2026-11-26": "Thanksgiving Day"}
HALF_DAYS = {"2026-11-27": "Day after Thanksgiving (13:00 ET close)"}
WINDOW = ("2026-11-17", "2026-11-28")
LAST_SESSION = "2026-11-27"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--now", help="ISO timestamp with offset, for testing")
    a = p.parse_args()
    now = dt.datetime.fromisoformat(a.now).astimezone(ET) if a.now else dt.datetime.now(ET)
    d = now.date().isoformat()
    next_day = (now.date() + dt.timedelta(days=1)).isoformat()
    trading_day = now.weekday() < 5 and d not in HOLIDAYS
    open_t = now.replace(hour=9, minute=30, second=0, microsecond=0)
    close_t = now.replace(hour=13 if d in HALF_DAYS else 16, minute=0, second=0, microsecond=0)
    if not trading_day:
        phase = "closed"
    elif now < open_t:
        phase = "pre_market"
    elif now < close_t:
        phase = "open"
    else:
        phase = "after_close"
    print(json.dumps({
        "now_et": now.isoformat(timespec="seconds"),
        "now_sgt": now.astimezone(SGT).isoformat(timespec="seconds"),
        "trading_date": d,
        "is_trading_day": trading_day,
        "closed_reason": HOLIDAYS.get(d) or ("weekend" if now.weekday() >= 5 else None),
        "is_half_day": d in HALF_DAYS,
        "phase": phase,
        "minutes_since_open": int((now - open_t).total_seconds() // 60) if phase == "open" else None,
        "minutes_to_close": int((close_t - now).total_seconds() // 60) if phase == "open" else None,
        "in_competition_window": WINDOW[0] <= d <= WINDOW[1],
        "is_last_session": d == LAST_SESSION,
        "is_pre_holiday": next_day in HOLIDAYS,
    }, indent=2))


if __name__ == "__main__":
    main()
