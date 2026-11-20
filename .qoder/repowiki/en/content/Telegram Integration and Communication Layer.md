# Telegram Integration and Communication Layer

<cite>
**Referenced Files in This Document**
- [skills/telegram-notify/scripts/notify.py](file://skills/telegram-notify/scripts/notify.py)
- [skills/telegram-notify/SKILL.md](file://skills/telegram-notify/SKILL.md)
</cite>

## Table of Contents
1. [Scope](#scope)
2. [Current Architecture](#current-architecture)
3. [Notification Skill](#notification-skill)
4. [API Surface](#api-surface)
5. [Security Considerations](#security-considerations)
6. [Operational Behavior](#operational-behavior)
7. [Troubleshooting Guide](#troubleshooting-guide)
8. [Integration Guidelines](#integration-guidelines)
9. [Conclusion](#conclusion)

## Scope
This page documents the Telegram integration as it exists in the repository: a one-way notification capability used to send short alerts to the desk owner's Telegram chat.

The bidirectional relay that previously connected Telegram user chats to Qoder Cloud Agents sessions has been removed. There is no longer a human interface through Telegram, no Flask webhook service, no message queuing between users and agents, no concierge session routing, and no Firestore state for inbound/outbound delivery tracking. The only remaining Telegram-related code is the `telegram-notify` skill, which sends plain-text alerts from internal processes such as fills, risk gate vetoes, trading mode changes, errors, and end-of-day summaries.

## Current Architecture
Telegram notifications are implemented as a thin Python script invoked by other parts of the system. It reads text from arguments or standard input, splits long messages into chunks, optionally formats the first line as bold HTML, and posts them to the Telegram Bot API.

```mermaid
graph TB
    Caller["Internal process or skill"] --> Notify["telegram-notify script"]
    Notify --> Env["Environment variables"]
    Env -->|TELEGRAM_BOT_TOKEN| Notify
    Env -->|TELEGRAM_CHAT_ID| Notify
    Notify --> TelegramAPI["Telegram Bot API sendMessage"]
    Notify --> Stdout["Diagnostics output"]
```

**Diagram sources**
- [skills/telegram-notify/scripts/notify.py:1-50](file://skills/telegram-notify/scripts/notify.py#L1-L50)

There is no persistent queue, no retry loop, no signature verification against an external webhook, and no two-way conversation flow. If the Telegram API is unreachable, the script prints diagnostics and exits successfully so a notification failure cannot break a trading run.

## Notification Skill

### Purpose
The `telegram-notify` skill sends short plain-text Telegram messages to the desk owner. Intended uses include:
- Trade fills.
- Risk gate vetoes.
- Trading mode changes such as `HALT_DAY` or `KILLED`.
- Errors that stop a run.
- End-of-day summary.

It is intentionally not a general-purpose messaging client and should not be extended into a command interpreter or interactive Telegram interface.

**Section sources**
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

### Invocation
The script supports two forms:

| Invocation | Description |
|---|---|
| `python3 scripts/notify.py "message text"` | Sends the provided argument as one message. |
| `echo "text" \| python3 scripts/notify.py -` | Reads text from standard input. |

If no text is supplied, it prints `nothing to send` and exits 0.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:21-27](file://skills/telegram-notify/scripts/notify.py#L21-L27)
- [skills/telegram-notify/SKILL.md:7-13](file://skills/telegram-notify/SKILL.md#L7-L13)

### Environment Variables
| Variable | Required | Meaning |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | Yes | Telegram bot authentication token. |
| `TELEGRAM_CHAT_ID` | Yes | Destination chat identifier for the desk owner. |

If either variable is missing, the script prints a notice indicating that the message was not sent and still exits 0.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:24-27](file://skills/telegram-notify/scripts/notify.py#L24-L27)
- [skills/telegram-notify/SKILL.md:7-10](file://skills/telegram-notify/SKILL.md#L7-L10)

### Request Schema
The script calls the Telegram Bot API endpoint `https://api.telegram.org/bot{token}/sendMessage` with:
- **Method**: `POST`
- **Content-Type**: `application/json`
- **Body**: A JSON object containing at least `chat_id` and `text`, plus optional formatting fields.

For the first chunk of a multi-line message, the script may use:
- `parse_mode`: `HTML`
- Bold title formatting around the first line before a newline
- Escaped body content

Subsequent chunks are sent as plain text without additional formatting.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:13-20](file://skills/telegram-notify/scripts/notify.py#L13-L20)
- [skills/telegram-notify/scripts/notify.py:33-46](file://skills/telegram-notify/scripts/notify.py#L33-L46)

### Response Handling
The script does not inspect the HTTP response body or status code. A successful call prints `sent`; a network or formatting exception prints `telegram send failed: <exception type>`. In both cases, the process continues and returns exit code 0 unless an unexpected unhandled exception escapes the function.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:33-49](file://skills/telegram-notify/scripts/notify.py#L33-L49)

## API Surface
The Telegram integration exposes no public web endpoints. Its surface is limited to the local CLI invocation of the notification script.

| Interface | Direction | Authentication | Notes |
|---|---:|---|---|
| `scripts/notify.py` | Outbound | Telegram bot token via environment variable | One-way alerting only |
| Telegram Bot API `sendMessage` | Outbound | Token embedded in URL path | No HMAC signature verification in this script |

Unlike the previous relay, there is no inbound webhook, no secret-token header verification, no request signature validation, and no protected REST API.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:1-50](file://skills/telegram-notify/scripts/notify.py#L1-L50)

## Security Considerations

### Chat ID Whitelisting
The script sends every non-empty message to the configured `TELEGRAM_CHAT_ID`. There is no sender authorization layer because the script is called internally rather than exposed as a public webhook. Authorization is therefore a deployment concern: ensure only trusted internal processes can invoke the script with valid credentials.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:24-27](file://skills/telegram-notify/scripts/notify.py#L24-L27)
- [skills/telegram-notify/SKILL.md:7-13](file://skills/telegram-notify/SKILL.md#L7-L13)

### Secret Management
Secrets are read directly from the process environment:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

The script does not perform secret rotation, caching, or comparison against multiple values. Secrets must be injected securely into the runtime environment, and the bot token must never appear in logs, prompts, or command history.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:24-27](file://skills/telegram-notify/scripts/notify.py#L24-L27)
- [skills/telegram-notify/SKILL.md:7-13](file://skills/telegram-notify/SKILL.md#L7-L13)

### Output Safety
The script uses `html.escape` when constructing HTML-formatted messages. This reduces the risk of injecting unsafe markup into Telegram responses, but callers should still avoid sending tokens, account numbers, or private trading details.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:33-46](file://skills/telegram-notify/scripts/notify.py#L33-L46)
- [skills/telegram-notify/SKILL.md:11-13](file://skills/telegram-notify/SKILL.md#L11-L13)

### No Webhook Signature Verification
Because the script only sends outbound messages, there is no incoming request to verify. Any new inbound Telegram channel added later should implement its own signature verification rather than relying on this script.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:1-12](file://skills/telegram-notify/scripts/notify.py#L1-L12)

## Operational Behavior

### Message Length and Chunking
Messages are split into chunks of up to 4,000 characters. Each chunk becomes a separate Telegram `sendMessage` call.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:10](file://skills/telegram-notify/scripts/notify.py#L10)
- [skills/telegram-notify/scripts/notify.py:30-46](file://skills/telegram-notify/scripts/notify.py#L30-L46)

### Multi-Line Formatting
For the first chunk, if the text contains a newline, the part before the newline is treated as a title and rendered in bold HTML; the remainder is escaped and appended. If HTML formatting is rejected by Telegram, the script falls back to sending the full chunk as plain text.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:33-46](file://skills/telegram-notify/scripts/notify.py#L33-L46)
- [skills/telegram-notify/SKILL.md:11-12](file://skills/telegram-notify/SKILL.md#L11-L12)

### Non-Fatal Failure Model
Network failures during Telegram delivery do not raise exceptions to the caller. Instead, the script prints a diagnostic line and continues processing subsequent chunks. This ensures that a Telegram outage cannot interrupt a trading run.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:36-49](file://skills/telegram-notify/scripts/notify.py#L36-L49)
- [skills/telegram-notify/SKILL.md:9-10](file://skills/telegram-notify/SKILL.md#L9-L10)

### Timeout
Each outbound Telegram request uses a timeout of 15 seconds.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:16-19](file://skills/telegram-notify/scripts/notify.py#L16-L19)

## Troubleshooting Guide

### Nothing Is Sent
Check these conditions in order:
1. Confirm the script received non-empty text.
2. Verify `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set in the environment.
3. Confirm the bot token belongs to a bot that can message the target chat.
4. Check whether Telegram is reachable from the runtime environment.

Expected behavior:
- Missing text → prints `nothing to send`.
- Missing environment variables → prints a notice about unset variables.
- Network error → prints `telegram send failed: <exception type>`.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:21-27](file://skills/telegram-notify/scripts/notify.py#L21-L27)
- [skills/telegram-notify/scripts/notify.py:36-49](file://skills/telegram-notify/scripts/notify.py#L36-L49)

### Messages Are Truncated
The script splits at fixed 4,000-character boundaries. Long titles or bodies may produce multiple messages. Use shorter messages and reserve extra notifications for important events such as fills, risk gate actions, mode changes, errors, or daily summaries.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:10](file://skills/telegram-notify/scripts/notify.py#L10)
- [skills/telegram-notify/SKILL.md:8-13](file://skills/telegram-notify/SKILL.md#L8-L13)

### HTML Formatting Fails
If Telegram rejects the formatted message, the script automatically retries the first chunk as plain text. Inspect the output for `telegram send failed` to determine whether the fallback succeeded. Avoid embedding raw HTML or sensitive data in titles.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:33-46](file://skills/telegram-notify/scripts/notify.py#L33-L46)

### Exit Code Confusion
The script is designed to exit 0 even when Telegram delivery fails. Consumers should not treat the exit code as a delivery confirmation. Instead, inspect stdout for `sent` or diagnostic lines describing the failure.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:33-49](file://skills/telegram-notify/scripts/notify.py#L33-L49)
- [skills/telegram-notify/SKILL.md:9-10](file://skills/telegram-notify/SKILL.md#L9-L10)

## Integration Guidelines

### Adding a New Internal Alert Channel
Follow the same principle demonstrated by `telegram-notify`:
- Read configuration from the process environment.
- Treat notification delivery as best-effort.
- Print diagnostics instead of failing the caller.
- Keep the implementation narrow: authenticate, format safely, deliver, and log.
- Do not expose the notifier as a public webhook without adding proper authentication, authorization, rate limiting, and signature verification.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:1-50](file://skills/telegram-notify/scripts/notify.py#L1-L50)
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

### Extending With Additional Command Handlers
Do not add command parsing or interactive behavior to this script. Commands belong in higher-level services or agents. The notification skill should remain focused on alert delivery.

**Section sources**
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)

### Integrating Other Notification Channels
When adding another channel (for example, email, Slack, or an internal dashboard):
- Keep each notifier independent.
- Preserve the non-fatal model for operational alerts.
- Validate inputs and escape output.
- Avoid coupling notification transport to trading logic.
- Ensure privileged channels are isolated from untrusted inputs.

**Section sources**
- [skills/telegram-notify/scripts/notify.py:1-50](file://skills/telegram-notify/scripts/notify.py#L1-L50)

## Conclusion
The current Telegram integration is a small, one-way notification utility. It takes text from a caller, sends it to the desk owner's Telegram chat, handles long messages by chunking, formats a simple title for the first line, and treats delivery failures as non-fatal diagnostics. There is no bidirectional relay, no webhook handling, no message queuing between users and Qoder sessions, and no Firestore-backed cursor state. Operational reliability comes from secure environment configuration, careful separation of transport from business logic, and accepting that alerts may fail silently while keeping trading runs intact.