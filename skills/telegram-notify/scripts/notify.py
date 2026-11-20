#!/usr/bin/env python3
"""Send a Telegram message to the desk owner. The first line of a multi-line message is shown bold.

Usage: notify.py "text"      or      echo "text" | notify.py -
Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the environment.
Exits 0 even when Telegram is unreachable, so a notification can never break a trading run.
"""
import html
import json
import os
import sys
import urllib.request

LIMIT = 4000


def post(token, payload):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=15).read()


def main():
    text = sys.stdin.read() if sys.argv[1:] == ["-"] else " ".join(sys.argv[1:])
    text = text.strip()
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not text:
        print("nothing to send"); return
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set: message not sent"); return
    for i in range(0, len(text), LIMIT):
        chunk = text[i:i + LIMIT]
        title, sep, body = chunk.partition("\n")
        try:
            if i == 0 and sep:
                try:
                    post(token, {"chat_id": chat, "parse_mode": "HTML",
                                 "text": f"<b>{html.escape(title, quote=False)}</b>\n{html.escape(body, quote=False)}"})
                except Exception:  # formatting rejected: the plain message still has to arrive
                    post(token, {"chat_id": chat, "text": chunk})
            else:
                post(token, {"chat_id": chat, "text": chunk})
            print("sent")
        except Exception as exc:  # never fail the run because of a notification
            print(f"telegram send failed: {type(exc).__name__}")


if __name__ == "__main__":
    main()
