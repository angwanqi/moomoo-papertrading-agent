---
name: telegram-notify
description: Send a short plain-text Telegram message to the desk owner. Use for fills, risk gate vetoes, mode changes such as HALT_DAY or KILLED, errors that stop a run, and the end-of-day summary.
---

# Telegram notify

`python3 scripts/notify.py "message text"` or pipe text with `-` as the argument.

- Needs `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the environment. If they are missing it prints a notice and exits 0.
- Never fails the run: network errors are printed, not raised.
- Keep messages short. One message per run is the norm; send an extra one only for a fill, a KILLED or HALT_DAY mode, or an error.
- Write plain text with no Markdown or HTML. The script shows the first line of a multi-line message in bold, so put the title there. Never include tokens or account credentials.
