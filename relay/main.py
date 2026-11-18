"""Telegram <-> Qoder Cloud Agents relay for Google Cloud Run.

Inbound:  Telegram webhook -> POST /telegram -> user.message on the concierge session
Outbound: Qoder webhook (session.status_idled) -> POST /qoder -> new agent.message
          events are fetched and sent to your Telegram chat.

The relay is a thin pipe. It makes no trading decisions and holds no strategy logic.
"""

import base64
import hashlib
import hmac
import logging
import os
import time

import requests
from flask import Flask, abort, request
from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("relay")

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_WEBHOOK_SECRET = os.environ["TELEGRAM_WEBHOOK_SECRET"]
TELEGRAM_CHAT_ID = str(os.environ["TELEGRAM_CHAT_ID"])
QODER_ACCESS_TOKEN = os.environ["QODER_ACCESS_TOKEN"]
QODER_SESSION_ID = os.environ["QODER_SESSION_ID"]
QODER_WEBHOOK_SECRET = os.environ["QODER_WEBHOOK_SECRET"]
QODER_BASE_URL = os.environ.get("QODER_BASE_URL", "https://api.qoder.com/api/v1/cloud")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
TELEGRAM_MAX_CHARS = 4096
HTTP_TIMEOUT = 20

app = Flask(__name__)
_db = None


def db():
    global _db
    if _db is None:
        _db = firestore.Client()
    return _db


def state_ref():
    return db().collection("relay").document("state")


# ---------------------------------------------------------------- Telegram

def tg_send(text):
    """Send plain text to the allowed chat, split to Telegram's length limit."""
    for i in range(0, len(text), TELEGRAM_MAX_CHARS):
        r = requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text[i:i + TELEGRAM_MAX_CHARS]},
            timeout=HTTP_TIMEOUT,
        )
        if not r.ok:
            log.error("Telegram sendMessage failed: %s %s", r.status_code, r.text[:300])


def tg_typing():
    try:
        requests.post(
            f"{TELEGRAM_API}/sendChatAction",
            json={"chat_id": TELEGRAM_CHAT_ID, "action": "typing"},
            timeout=5,
        )
    except requests.RequestException:
        pass


# ------------------------------------------------------------------- Qoder

def qoder_headers():
    return {
        "Authorization": f"Bearer {QODER_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }


def qoder_send_user_message(text):
    """Post a user.message. Returns (status_code, event_id or None)."""
    r = requests.post(
        f"{QODER_BASE_URL}/sessions/{QODER_SESSION_ID}/events",
        headers=qoder_headers(),
        json={"events": [{"type": "user.message",
                          "content": [{"type": "text", "text": text}]}]},
        timeout=HTTP_TIMEOUT,
    )
    if r.status_code == 200:
        data = r.json().get("data") or []
        return 200, (data[-1]["id"] if data else None)
    log.warning("Qoder send failed: %s %s", r.status_code, r.text[:300])
    return r.status_code, None


def qoder_agent_messages_after(cursor):
    """Return (texts, last_event_id) for agent.message events after the cursor."""
    texts, last_id, after = [], cursor, cursor
    for _ in range(20):  # hard stop: 20 pages x 100 events
        r = requests.get(
            f"{QODER_BASE_URL}/sessions/{QODER_SESSION_ID}/events",
            headers=qoder_headers(),
            params={"after_id": after, "limit": 100, "order": "asc"},
            timeout=HTTP_TIMEOUT,
        )
        r.raise_for_status()
        body = r.json()
        for ev in body.get("data") or []:
            last_id = ev["id"]
            if ev.get("type") != "agent.message":
                continue
            text = "".join(
                b.get("text", "") for b in ev.get("content") or [] if b.get("type") == "text"
            ).strip()
            if text:
                texts.append(text)
        if not body.get("has_more") or not body.get("last_id"):
            break
        after = body["last_id"]
    return texts, last_id


def verify_qoder_signature(secret, webhook_id, timestamp, signature_header, raw_body,
                           tolerance=300):
    """Signature check as documented by Qoder (Standard Webhooks scheme)."""
    if not (secret and webhook_id and timestamp and signature_header):
        return False
    if not secret.startswith("whsec_"):
        return False
    try:
        ts = int(timestamp)
        key = base64.b64decode(secret[len("whsec_"):], validate=True)
    except (ValueError, TypeError):
        return False
    if abs(int(time.time()) - ts) > tolerance:
        return False
    signed = webhook_id.encode() + b"." + timestamp.encode() + b"." + raw_body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    candidates = [p[3:] for p in signature_header.split() if p.startswith("v1,")]
    return any(hmac.compare_digest(expected, c) for c in candidates)


# ------------------------------------------------------------------ Routes

@app.get("/")
def health():
    return "ok"


@app.post("/telegram")
def telegram_webhook():
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(supplied, TELEGRAM_WEBHOOK_SECRET):
        abort(403)

    update = request.get_json(silent=True) or {}
    msg = update.get("message") or {}
    chat_id = str((msg.get("chat") or {}).get("id", ""))
    text = (msg.get("text") or "").strip()

    # Anything not from the owner's chat is dropped silently.
    # Always answer 200 so Telegram does not retry.
    if chat_id != TELEGRAM_CHAT_ID or not text:
        return "", 200

    try:
        status, event_id = qoder_send_user_message(text)
    except requests.RequestException as exc:
        log.exception("Qoder unreachable")
        tg_send(f"Relay error: could not reach Qoder ({type(exc).__name__}).")
        return "", 200

    if status == 200:
        state = state_ref().get().to_dict() or {}
        # Keep an existing cursor: replies to earlier messages may still be unread.
        if event_id and not state.get("cursor"):
            state_ref().set({"cursor": event_id}, merge=True)
        tg_typing()
    elif status == 409:
        # Session is mid-turn. Queue the message; it is sent when the agent goes idle.
        state_ref().set({"pending": firestore.ArrayUnion([text])}, merge=True)
        tg_send("Agent is busy. Your message is queued and will be sent when it is free.")
    else:
        tg_send(f"Relay error: Qoder returned HTTP {status}.")
    return "", 200


@app.post("/qoder")
def qoder_webhook():
    raw = request.get_data()
    webhook_id = request.headers.get("Webhook-Id", "")
    if not verify_qoder_signature(
        QODER_WEBHOOK_SECRET,
        webhook_id,
        request.headers.get("Webhook-Timestamp", ""),
        request.headers.get("Webhook-Signature", ""),
        raw,
    ):
        abort(401)

    payload = request.get_json(silent=True) or {}
    data = payload.get("data") or {}
    if data.get("type") != "session.status_idled" or data.get("id") != QODER_SESSION_ID:
        return "", 200  # other sessions (the trading runs) are ignored

    # At-least-once delivery: skip webhook ids already handled.
    seen = db().collection("relay_seen").document(webhook_id)
    try:
        seen.create({"at": firestore.SERVER_TIMESTAMP})
    except AlreadyExists:
        return "", 200

    try:
        state = state_ref().get().to_dict() or {}
        cursor = state.get("cursor")
        if cursor:
            texts, last_id = qoder_agent_messages_after(cursor)
            for t in texts:
                tg_send(t)
            if last_id and last_id != cursor:
                state_ref().set({"cursor": last_id}, merge=True)

        pending = state.get("pending") or []
        if pending:
            status, event_id = qoder_send_user_message("\n\n".join(pending))
            if status == 200:
                state_ref().set({"pending": firestore.DELETE_FIELD}, merge=True)
                tg_typing()
    except Exception:
        # Release the id so Qoder's retry can run the work again.
        seen.delete()
        log.exception("Failed handling idle webhook")
        return "", 500
    return "", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
