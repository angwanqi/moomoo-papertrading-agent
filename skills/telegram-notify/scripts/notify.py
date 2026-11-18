#!/usr/bin/env python3
"""Send a plain-text Telegram message to the desk owner.

Usage: notify.py "text"      or      echo "text" | notify.py -
Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the environment.
Exits 0 even when Telegram is unreachable, so a notification can never break a trading run.
"""
import json
import os
import sys
import urllib.request

LIMIT = 4096


def main():
    text = sys.stdin.read() if sys.argv[1:] == ["-"] else " ".join(sys.argv[1:])
    text = text.strip()
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not text:
        print("nothing to send"); return
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set: message not sent"); return
    for i in range(0, len(text), LIMIT):
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat, "text": text[i:i + LIMIT]}).encode(),
            headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=15).read()
            print("sent")
        except Exception as exc:  # never fail the run because of a notification
            print(f"telegram send failed: {type(exc).__name__}")


if __name__ == "__main__":
    main()
