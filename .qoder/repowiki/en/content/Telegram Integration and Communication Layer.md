# Telegram Integration and Communication Layer

<cite>
**Referenced Files in This Document**
- [relay/main.py](file://relay/main.py)
- [relay/README.md](file://relay/README.md)
- [relay/test_relay.py](file://relay/test_relay.py)
- [skills/telegram-notify/scripts/notify.py](file://skills/telegram-notify/scripts/notify.py)
- [skills/telegram-notify/SKILL.md](file://skills/telegram-notify/SKILL.md)
- [prompts/concierge.md](file://prompts/concierge.md)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Security Considerations](#security-considerations)
9. [State Management and Retry Logic](#state-management-and-retry-logic)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Client Implementation Guidelines](#client-implementation-guidelines)
12. [Conclusion](#conclusion)

## Introduction
This document describes the bidirectional communication layer that connects a user's Telegram chat with a Qoder Cloud Agents session through a thin Flask relay service. The relay does not make trading decisions or implement strategy logic; it routes messages, verifies webhook authenticity, queues mid-turn requests, tracks delivery state in Google Cloud Firestore, and delivers agent replies back to the authorized Telegram chat.

The system has two inbound channels:
- Telegram webhooks deliver user messages to the concierge session.
- Qoder webhooks signal that an agent turn is complete, allowing the relay to fetch new agent responses and forward them to Telegram.

The relay also exposes a health endpoint for basic liveness checks.

**Section sources**
- [relay/main.py:1-20](file://relay/main.py#L1-L20)
- [relay/README.md:1-25](file://relay/README.md#L1-L25)

## Project Structure
The Telegram integration is implemented as a small Python package deployed to Google Cloud Run. The most important files are:

| Path | Responsibility |
|---|---|
| `relay/main.py` | Flask application, Telegram webhook handler, Qoder webhook handler, Firestore state access, message routing, signature verification, and Telegram/Qoder HTTP helpers. |
| `relay/README.md` | Deployment, secrets, webhook registration, environment variables, and operational notes. |
| `relay/test_relay.py` | Offline test harness using fakes for Firestore, Telegram, and Qoder. |
| `skills/telegram-notify/scripts/notify.py` | Standalone script for sending plain-text notifications to the desk owner's Telegram chat. |
| `skills/telegram-notify/SKILL.md` | Usage and operational guidance for the notification skill. |
| `prompts/concierge.md` | Behavior and command set for the concierge agent that receives routed user messages. |

```mermaid
graph TB
    subgraph "External Systems"
        TG["Telegram Bot API"]
        QODER["Qoder Cloud Agents API"]
        FIRESTORE["Google Cloud Firestore"]
    end

    subgraph "Relay Service"
        FLASK["Flask App"]
        TG_HANDLER["Telegram Webhook Handler"]
        QODER_HANDLER["Qoder Webhook Handler"]
        ROUTER["Message Router"]
        STATE["Firestore State Store"]
    end

    TG --> TG_HANDLER
    QODER --> QODER_HANDLER
    TG_HANDLER --> ROUTER
    ROUTER --> QODER
    QODER_HANDLER --> ROUTER
    ROUTER --> FIRESTORE
    ROUTER --> TG
```

**Diagram sources**
- [relay/main.py:65-120](file://relay/main.py#L65-L120)
- [relay/main.py:122-180](file://relay/main.py#L122-L180)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

**Section sources**
- [relay/main.py:1-20](file://relay/main.py#L1-L20)
- [relay/README.md:1-25](file://relay/README.md#L1-L25)

## Core Components
The relay implements these core responsibilities:

- **Configuration and secrets**: Reads environment variables for Telegram bot token, webhook secret, allowed chat ID, Qoder access token, session ID, Qoder webhook secret, and optional base URL.
- **Firestore client initialization**: Lazily creates a single Firestore client and provides a reference to the `relay/state` document.
- **Telegram helpers**: Sends paginated text messages and typing indicators to the whitelisted chat.
- **Qoder helpers**: Posts `user.message` events, paginates `agent.message` events, and verifies Qoder webhook signatures.
- **Telegram webhook route**: Verifies the Telegram secret token, drops unauthorized chats, forwards owner messages, handles busy-session conflicts, and updates cursor state.
- **Qoder webhook route**: Validates HMAC signature and timestamp, deduplicates webhook IDs, processes only the expected concierge session, fetches unread agent messages, updates the cursor, flushes queued messages, and returns safe status codes.

**Section sources**
- [relay/main.py:21-64](file://relay/main.py#L21-L64)
- [relay/main.py:65-120](file://relay/main.py#L65-L120)
- [relay/main.py:122-180](file://relay/main.py#L122-L180)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

## Architecture Overview
The messaging flow follows a thin-pipe design:

1. A user sends a message from their Telegram chat.
2. Telegram posts a webhook to `POST /telegram`.
3. The relay verifies the Telegram webhook secret token.
4. If the sender is not the allowed chat ID, the request is ignored but returns success so Telegram does not retry.
5. For the owner's chat, the relay posts a `user.message` event to the configured Qoder session.
6. If the Qoder session is mid-turn, the relay stores the message in a pending array and notifies the user.
7. When Qoder completes a turn, it calls `POST /qoder` with a `session.status_idled` event.
8. The relay verifies the Qoder webhook HMAC signature and timestamp.
9. It skips previously seen webhook IDs to avoid duplicate deliveries.
10. It reads any stored cursor, fetches new `agent.message` events after that cursor, and sends each text response to Telegram.
11. It updates the cursor and flushes any queued pending messages.

```mermaid
sequenceDiagram
    participant User as "Telegram User"
    participant Telegram as "Telegram Bot API"
    participant Relay as "Flask Relay"
    participant Qoder as "Qoder Cloud Agents"
    participant Firestore as "Cloud Firestore"

    User->>Telegram: Send message
    Telegram->>Relay: POST /telegram
    Relay->>Relay: Verify Telegram secret and chat ID
    Relay->>Qoder: POST user.message
    alt Session busy
        Relay->>Firestore: Append to pending queue
        Relay-->>User: Notify that message is queued
    else Success
        Relay->>Firestore: Set cursor if missing
        Relay-->>User: Typing indicator
    end

    Qoder-->>Relay: POST /qoder (session.status_idled)
    Relay->>Relay: Verify Qoder HMAC signature
    Relay->>Firestore: Deduplicate webhook ID
    Relay->>Firestore: Read cursor and pending queue
    Relay->>Qoder: GET agent.message events after cursor
    Qoder-->>Relay: Agent messages
    Relay->>Telegram: Send agent replies
    Relay->>Firestore: Update cursor and clear pending
```

**Diagram sources**
- [relay/main.py:122-180](file://relay/main.py#L122-L180)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

## Detailed Component Analysis

### Flask Endpoints

#### Health Check
- **Method**: `GET`
- **Path**: `/`
- **Purpose**: Liveness probe returning a simple success response.
- **Authentication**: None.
- **Request schema**: No body.
- **Response schema**: Plain text `ok`.
- **Status codes**: `200` on success.

**Section sources**
- [relay/main.py:122-126](file://relay/main.py#L122-L126)

#### Telegram Webhook
- **Method**: `POST`
- **Path**: `/telegram`
- **Authentication**: Telegram webhook secret token verification through header comparison.
- **Required headers**:
  - `X-Telegram-Bot-Api-Secret-Token`: Must match the configured `TELEGRAM_WEBHOOK_SECRET`.
- **Request body**: Telegram update object containing at least `message.chat.id` and `message.text`.
- **Routing rules**:
  - Rejects requests with an invalid secret with `403`.
  - Drops messages from chats other than `TELEGRAM_CHAT_ID`, returning `200` without forwarding.
  - Forwards valid owner messages as `user.message` events to the Qoder session.
  - Handles HTTP `409` from Qoder by queuing the message in Firestore.
- **Response schema**: Empty body with `200` for normal processing or dropped messages.
- **Error behavior**:
  - Network failures when calling Qoder log an error and notify the user through Telegram.
  - Non-`200` and non-`409` Qoder responses send an error notification to Telegram.

```mermaid
flowchart TD
    Start(["Telegram webhook received"]) --> VerifySecret["Verify X-Telegram-Bot-Api-Secret-Token"]
    VerifySecret --> SecretValid{"Secret valid?"}
    SecretValid -->|No| Reject["Return 403"]
    SecretValid -->|Yes| ParseMessage["Parse message.chat.id and message.text"]
    ParseMessage --> AllowedChat{"Chat matches TELEGRAM_CHAT_ID?"}
    AllowedChat -->|No| Ignore["Return 200 with empty body"]
    AllowedChat -->|Yes| SendMessage["Post user.message to Qoder session"]
    SendMessage --> QoderSuccess{"Qoder returned 200?"}
    QoderSuccess -->|Yes| UpdateCursor["Set cursor if missing"]
    UpdateCursor --> Typing["Send typing indicator"]
    Typing --> Ok["Return 200"]
    QoderSuccess -->|No| IsBusy{"Qoder returned 409?"}
    IsBusy -->|Yes| Queue["Append message to pending queue"]
    Queue --> NotifyQueue["Notify user that message is queued"]
    NotifyQueue --> Ok
    IsBusy -->|No| NotifyError["Notify user about Qoder HTTP error"]
    NotifyError --> Ok
```

**Diagram sources**
- [relay/main.py:128-180](file://relay/main.py#L128-L180)

**Section sources**
- [relay/main.py:128-180](file://relay/main.py#L128-L180)

#### Qoder Webhook
- **Method**: `POST`
- **Path**: `/qoder`
- **Authentication**: Qoder webhook HMAC signature validation plus timestamp tolerance.
- **Required headers**:
  - `Webhook-Id`: Unique webhook identifier used for deduplication.
  - `Webhook-Timestamp`: Unix timestamp for replay protection.
  - `Webhook-Signature`: Signature value prefixed with `v1,` and encoded as documented by Qoder.
- **Request body**: JSON payload containing `data.type`, `data.id`, and related webhook metadata.
- **Routing rules**:
  - Returns `401` if signature verification fails.
  - Ignores events whose type is not `session.status_idled`.
  - Ignores events for sessions other than `QODER_SESSION_ID`.
  - Deduplicates webhook IDs using a Firestore document under `relay_seen`.
  - Fetches unread agent messages after the stored cursor.
  - Sends each agent reply to Telegram.
  - Updates the cursor and clears the pending queue when applicable.
- **Response schema**: Empty body with `200` for normal processing.
- **Error behavior**:
  - Unhandled exceptions delete the seen-id record so retries can run again and return `500`.

```mermaid
flowchart TD
    Start(["Qoder webhook received"]) --> ReadRaw["Read raw request body"]
    ReadRaw --> VerifySignature["Verify Qoder HMAC signature and timestamp"]
    VerifySignature --> SigValid{"Signature valid?"}
    SigValid -->|No| Unauthorized["Return 401"]
    SigValid -->|Yes| ParsePayload["Parse data.type and data.id"]
    ParsePayload --> IsIdle{"Event is session.status_idled?"}
    IsIdle -->|No| IgnoreIdle["Return 200"]
    IsIdle -->|Yes| CorrectSession{"Session matches QODER_SESSION_ID?"}
    CorrectSession -->|No| IgnoreOther["Return 200"]
    CorrectSession -->|Yes| Deduplicate["Try to create relay_seen/webhook_id"]
    Deduplicate --> AlreadySeen{"Already exists?"}
    AlreadySeen -->|Yes| ReturnOk["Return 200"]
    AlreadySeen -->|No| ReadState["Read relay/state"]
    ReadState --> FetchMessages["Fetch agent.message events after cursor"]
    FetchMessages --> SendReplies["Send agent replies to Telegram"]
    SendReplies --> UpdateCursor["Update cursor if advanced"]
    UpdateCursor --> FlushPending["Flush pending queue if present"]
    FlushPending --> Done["Return 200"]
```

**Diagram sources**
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

**Section sources**
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

### Message Routing and Data Transformation

#### Inbound Telegram to Qoder
- Input: Telegram update object.
- Extraction: Chat ID from nested `message.chat.id`, text from `message.text`.
- Validation:
  - Header secret must match.
  - Chat ID must match `TELEGRAM_CHAT_ID`.
  - Text must be non-empty.
- Transformation: Convert plain text into a Qoder `user.message` event with a content block containing a text element.
- Output: Qoder HTTP response determines whether the message is sent, queued, or rejected.

**Section sources**
- [relay/main.py:65-120](file://relay/main.py#L65-L120)
- [relay/main.py:128-180](file://relay/main.py#L128-L180)

#### Outbound Qoder to Telegram
- Input: Qoder webhook payload identifying `session.status_idled`.
- State lookup: Cursor from `relay/state`.
- Retrieval: Paginate Qoder events starting after the cursor, filtering for `agent.message`.
- Transformation: Concatenate text content blocks into plain strings.
- Output: Split long responses according to Telegram's maximum character limit and send sequentially.

**Section sources**
- [relay/main.py:100-120](file://relay/main.py#L100-L120)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

### Authentication and Signature Verification

#### Telegram Webhook Secret Token
- Mechanism: Constant-time string comparison against the configured `TELEGRAM_WEBHOOK_SECRET`.
- Header name: `X-Telegram-Bot-Api-Secret-Token`.
- Failure mode: `403 Forbidden`.

**Section sources**
- [relay/main.py:128-137](file://relay/main.py#L128-L137)

#### Qoder Webhook HMAC Signature
- Mechanism:
  - Requires secret prefix `whsec_`.
  - Decodes the base64-encoded secret material.
  - Allows timestamp drift within a configurable tolerance.
  - Computes HMAC-SHA256 over the concatenation of webhook ID, timestamp, and raw request body.
  - Compares the resulting base64 signature against candidates prefixed with `v1,` in `Webhook-Signature`.
- Headers:
  - `Webhook-Id`
  - `Webhook-Timestamp`
  - `Webhook-Signature`
- Failure modes:
  - Missing or malformed values.
  - Unknown secret prefix.
  - Invalid base64 decoding.
  - Timestamp outside tolerance.
  - Mismatched signature.
  - Result: `401 Unauthorized`.

**Section sources**
- [relay/main.py:142-165](file://relay/main.py#L142-L165)
- [relay/main.py:182-205](file://relay/main.py#L182-L205)

### Error Handling Strategies

| Scenario | Behavior |
|---|---|
| Invalid Telegram secret | Returns `403` immediately. |
| Unauthorized Telegram chat | Silently returns `200` without forwarding. |
| Qoder network failure | Logs exception and sends an error notification to Telegram. |
| Qoder `409 Conflict` | Queues the message in Firestore and tells the user the agent is busy. |
| Other Qoder HTTP errors | Sends an error notification to Telegram. |
| Qoder webhook signature invalid | Returns `401`. |
| Duplicate Qoder webhook | Skips processing and returns `200`. |
| Unexpected exception in Qoder webhook handler | Deletes the seen-id entry and returns `500` so Qoder can retry. |

**Section sources**
- [relay/main.py:128-180](file://relay/main.py#L128-L180)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

## Dependency Analysis

```mermaid
graph LR
    Flask["Flask"] --> TelegramAPI["Telegram Bot API"]
    Flask --> QoderAPI["Qoder Cloud Agents API"]
    Flask --> Firestore["Google Cloud Firestore"]
    main_py["relay/main.py"] --> TelegramAPI
    main_py --> QoderAPI
    main_py --> Firestore
    test_relay["relay/test_relay.py"] --> main_py
    notify_script["skills/telegram-notify/scripts/notify.py"] --> TelegramAPI
```

**Diagram sources**
- [relay/main.py:1-20](file://relay/main.py#L1-L20)
- [relay/test_relay.py:1-40](file://relay/test_relay.py#L1-L40)
- [skills/telegram-notify/scripts/notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)

**Section sources**
- [relay/main.py:1-20](file://relay/main.py#L1-L20)
- [relay/test_relay.py:1-40](file://relay/test_relay.py#L1-L40)
- [skills/telegram-notify/scripts/notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)

## Performance Considerations
- **Telegram message length**: Responses longer than Telegram's character limit are split into multiple messages. This avoids truncation but increases outbound API calls.
- **Qoder event pagination**: The relay reads up to 20 pages of 100 events per idle webhook, providing a hard bound to prevent excessive loops during large turns.
- **Typing indicators**: Sent asynchronously and do not block message delivery.
- **Single session focus**: Only the configured Qoder session is processed, reducing unnecessary event filtering overhead.
- **Thin-pipe principle**: The relay performs minimal transformation and delegates business logic to the concierge agent.

[No sources needed since this section provides general guidance]

## Security Considerations

### Chat ID Whitelisting
Only messages from the configured `TELEGRAM_CHAT_ID` are forwarded. Messages from other chats are ignored and return `200`, preventing Telegram retry storms while protecting the owner's private channel.

**Section sources**
- [relay/main.py:138-145](file://relay/main.py#L138-L145)

### Telegram Webhook Secret Verification
Every `/telegram` request must include the correct `X-Telegram-Bot-Api-Secret-Token`. An incorrect value is rejected with `403`.

**Section sources**
- [relay/main.py:128-137](file://relay/main.py#L128-L137)

### Qoder Webhook HMAC Validation
The `/qoder` endpoint validates:
- Presence of required headers.
- Secret prefix.
- Base64-decoded key.
- Timestamp freshness.
- HMAC-SHA256 signature over webhook ID, timestamp, and raw body.

**Section sources**
- [relay/main.py:142-165](file://relay/main.py#L142-L165)
- [relay/main.py:182-205](file://relay/main.py#L182-L205)

### Owner Chat Isolation
The relay treats `TELEGRAM_CHAT_ID` as the sole trusted sender. Even if the Telegram webhook URL is public, unauthorized users cannot trigger Qoder actions.

**Section sources**
- [relay/main.py:138-145](file://relay/main.py#L138-L145)

### Rate Limiting Through Telegram API Limits
The relay respects Telegram's practical limits by:
- Sending one message per loop iteration.
- Using a fixed timeout for outbound calls.
- Not implementing its own rate limiter because the service is designed around Telegram's own throttling and retry behavior.

Operational deployment uses a single instance configuration, which helps reduce concurrent burst pressure.

**Section sources**
- [relay/main.py:65-80](file://relay/main.py#L65-L80)
- [relay/README.md:60-70](file://relay/README.md#L60-L70)

### Secrets Management
Secrets should be stored in Google Cloud Secret Manager and injected into Cloud Run through `--set-secrets`. The README documents the required secrets and IAM bindings for the runtime service account.

**Section sources**
- [relay/README.md:26-59](file://relay/README.md#L26-L59)

## State Management and Retry Logic

### Firestore Collections and Documents
| Collection or Document | Purpose | Key Fields |
|---|---|---|
| `relay/state` | Persistent relay state | `cursor`, `pending` |
| `relay/state/cursor` | Last processed agent message ID | String event ID |
| `relay/state/pending` | Messages queued while the agent was busy | Array of text strings |
| `relay_seen/{webhook_id}` | Deduplication of Qoder webhook deliveries | Server timestamp |

**Section sources**
- [relay/main.py:41-46](file://relay/main.py#L41-L46)
- [relay/main.py:156-164](file://relay/main.py#L156-L164)
- [relay/main.py:207-244](file://relay/main.py#L207-L244)

### Cursor Tracking
When a user message is successfully posted to Qoder and no cursor exists yet, the relay stores the returned event ID as the cursor. On idle processing, the relay fetches all agent messages after that cursor and advances it to the last delivered event.

**Section sources**
- [relay/main.py:156-164](file://relay/main.py#L156-L164)
- [relay/main.py:215-228](file://relay/main.py#L215-L228)

### Pending Message Queue
If Qoder returns `409`, indicating the session is mid-turn, the relay appends the incoming message to the `pending` array. On the next idle webhook, it joins all pending messages, posts them as a single batched event, clears the queue, and sends a typing indicator.

**Section sources**
- [relay/main.py:165-171](file://relay/main.py#L165-L171)
- [relay/main.py:229-241](file://relay/main.py#L229-L241)

### Retry and Idempotency
- **Qoder webhook deduplication**: Each successful webhook ID is recorded once. Repeated delivery is treated as idempotent and ignored.
- **Failure-based retry**: If handling an idle webhook raises an exception, the seen-id document is deleted so Qoder can retry safely.
- **Telegram delivery**: Telegram sends are best-effort; failures are logged but do not fail the overall webhook unless they occur inside the unhandled exception path.

**Section sources**
- [relay/main.py:207-244](file://relay/main.py#L207-L244)

### Retry Logic Flow

```mermaid
flowchart TD
    Start(["Qoder idle webhook"]) --> Deduplicate["Attempt to mark webhook_id as seen"]
    Deduplicate --> Seen{"Already seen?"}
    Seen -->|Yes| Skip["Skip processing"]
    Seen -->|No| Process["Fetch messages and send replies"]
    Process --> Success{"Processing succeeded?"}
    Success -->|Yes| Complete["Return 200"]
    Success -->|No| DeleteSeen["Delete seen-id to allow retry"]
    DeleteSeen --> Fail["Return 500"]
```

**Diagram sources**
- [relay/main.py:207-244](file://relay/main.py#L207-L244)

## Troubleshooting Guide

### Webhook Registration Issues

#### Telegram Webhook Not Delivering Messages
- Verify that the webhook URL points to the deployed service's `/telegram` path.
- Ensure the `secret_token` parameter matches `TELEGRAM_WEBHOOK_SECRET`.
- Confirm `allowed_updates` includes `message`.
- Check that the service is reachable over HTTPS from Telegram.
- Use `getUpdates` temporarily to verify the bot is receiving messages before relying on the webhook.

**Section sources**
- [relay/README.md:88-98](file://relay/README.md#L88-L98)

#### Qoder Webhook Not Triggering
- Register the endpoint with the exact `/qoder` path.
- Subscribe to `session.status_idled`.
- Use the Qoder personal access token when registering the webhook.
- After registration, capture and store the signing secret exactly once.
- Rotate the secret through Secret Manager and redeploy the service.

**Section sources**
- [relay/README.md:72-87](file://relay/README.md#L72-L87)

### Secret Rotation
- Generate a new Qoder webhook secret in Secret Manager.
- Update the Cloud Run service with the latest secret version.
- The relay compares the incoming signature against the currently loaded secret; there is no multi-secret fallback, so rotation should be coordinated with webhook re-registration if compatibility requires it.

**Section sources**
- [relay/README.md:82-87](file://relay/README.md#L82-L87)
- [relay/main.py:142-165](file://relay/main.py#L142-L165)

### Session Lifecycle Management
- If the concierge session is archived or replaced, update `QODER_SESSION_ID`.
- Delete the `relay/state` Firestore document so the relay starts tracking from the new session's first events.
- Scheduled trading sessions use different session IDs and are intentionally ignored by the relay.

**Section sources**
- [relay/README.md:100-106](file://relay/README.md#L100-L106)
- [relay/main.py:205-211](file://relay/main.py#L205-L211)

### Debugging Message Flow
- Inspect Cloud Run logs for Telegram and Qoder HTTP calls, signature failures, and exceptions.
- Use the offline test runner to validate routing without live dependencies.
- Confirm that the owner chat ID matches the chat that originally sent a message to the bot.
- Check Firestore `relay/state` for cursor and pending queue contents.
- Check `relay_seen` for repeated webhook IDs.

**Section sources**
- [relay/README.md:108-116](file://relay/README.md#L108-L116)
- [relay/test_relay.py:1-40](file://relay/test_relay.py#L1-L40)

### Common Status Codes
| Endpoint | Status Code | Meaning |
|---|---:|---|
| `/telegram` | `403` | Invalid Telegram webhook secret. |
| `/telegram` | `200` | Normal processing, dropped unauthorized chat, or queued message. |
| `/qoder` | `401` | Invalid Qoder webhook signature or timestamp. |
| `/qoder` | `200` | Normal processing, ignored event, or duplicate webhook. |
| `/qoder` | `500` | Unexpected exception during idle processing; retry is enabled. |

**Section sources**
- [relay/main.py:128-137](file://relay/main.py#L128-L137)
- [relay/main.py:182-244](file://relay/main.py#L182-L244)

## Client Implementation Guidelines

### Extending the Relay with Additional Command Handlers
The concierge agent defines supported commands such as `/status`, `/positions`, `/pnl`, `/why`, `/plan`, `/lessons`, `/help`, `/pause`, `/resume`, `/kill`, `/close`, and `/flatten`. The relay forwards all non-empty messages from the owner's chat; command parsing and enforcement belong to the concierge agent and its skills.

To extend behavior:
- Add new commands to the concierge prompt rather than hardcoding them in the relay.
- Keep the relay as a transport layer: authenticate, authorize, queue, and deliver.
- Avoid embedding trading logic in the relay.

**Section sources**
- [prompts/concierge.md:1-37](file://prompts/concierge.md#L1-L37)
- [relay/main.py:128-180](file://relay/main.py#L128-L180)

### Integrating Other Notification Channels
For additional channels, follow the same thin-pipe pattern:
- Authenticate and authorize the incoming notification.
- Route the normalized message to the Qoder session or another internal handler.
- Do not expose unprotected command execution.
- Maintain isolation between the owner's privileged channel and public or automated channels.

The existing standalone Telegram notification script demonstrates the principle of non-fatal notifications: it prints diagnostics instead of failing the process, which is useful for alerts that should not interrupt trading runs.

**Section sources**
- [skills/telegram-notify/SKILL.md:1-13](file://skills/telegram-notify/SKILL.md#L1-L13)
- [skills/telegram-notify/scripts/notify.py:1-37](file://skills/telegram-notify/scripts/notify.py#L1-L37)

### Protocol-Specific Examples

#### Telegram Webhook Payload Concept
A Telegram update contains:
- `message.chat.id`: Used for authorization.
- `message.text`: Forwarded as a Qoder user message.
- Optional fields such as `message.date`, `message.from`, and media attachments are not explicitly handled by the relay; only plain text is forwarded.

**Section sources**
- [relay/main.py:138-145](file://relay/main.py#L138-L145)
- [relay/main.py:156-164](file://relay/main.py#L156-L164)

#### Qoder Webhook Payload Concept
A Qoder idle webhook contains:
- `data.type`: Must be `session.status_idled`.
- `data.id`: Must match `QODER_SESSION_ID`.
- Headers: `Webhook-Id`, `Webhook-Timestamp`, `Webhook-Signature`.

**Section sources**
- [relay/main.py:205-211](file://relay/main.py#L205-L211)
- [relay/main.py:182-205](file://relay/main.py#L182-L205)

#### Mid-Turn Conflict Example
- User sends a message while the agent is still processing.
- Qoder returns `409`.
- Relay stores the message in `relay/state/pending`.
- Next idle webhook flushes the queue and clears it.

**Section sources**
- [relay/main.py:165-171](file://relay/main.py#L165-L171)
- [relay/main.py:229-241](file://relay/main.py#L229-L241)

#### Error Delivery Example
- Qoder call raises a network exception.
- Relay logs the exception.
- Relay sends a Telegram notification describing the failure.
- Telegram webhook still returns `200`.

**Section sources**
- [relay/main.py:148-155](file://relay/main.py#L148-L155)

## Conclusion
The Telegram communication layer is intentionally minimal. It authenticates both sides, isolates the owner's chat, converts Telegram updates into Qoder events, queues mid-turn messages, tracks delivery cursors, deduplicates webhook retries, and delivers plain-text agent replies back to Telegram. Operational reliability depends on correct webhook registration, secure secret management, appropriate Firestore state, and careful separation of transport logic from trading and command logic.

[No sources needed since this section summarizes without analyzing specific files]