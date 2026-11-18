"""Offline tests: Firestore, Telegram and Qoder are replaced with fakes."""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import types

SECRET_RAW = b"0123456789abcdef0123456789abcdef"
os.environ.update(
    TELEGRAM_BOT_TOKEN="123:abc",
    TELEGRAM_WEBHOOK_SECRET="tg-secret",
    TELEGRAM_CHAT_ID="111",
    QODER_ACCESS_TOKEN="pat",
    QODER_SESSION_ID="sess_concierge",
    QODER_WEBHOOK_SECRET="whsec_" + base64.b64encode(SECRET_RAW).decode(),
)


# --- fake google.cloud.firestore so the tests need no GCP libraries or network
class AlreadyExists(Exception):
    pass


STORE = {}
DELETE = object()


class ArrayUnion:
    def __init__(self, values):
        self.values = values


class Snap:
    def __init__(self, data):
        self._d = data

    def to_dict(self):
        return dict(self._d) if self._d is not None else None


class Doc:
    def __init__(self, path):
        self.path = path

    def get(self):
        return Snap(STORE.get(self.path))

    def set(self, data, merge=False):
        cur = dict(STORE.get(self.path) or {}) if merge else {}
        for k, v in data.items():
            if v is DELETE:
                cur.pop(k, None)
            elif isinstance(v, ArrayUnion):
                cur[k] = list(cur.get(k, [])) + [x for x in v.values if x not in cur.get(k, [])]
            else:
                cur[k] = v
        STORE[self.path] = cur

    def create(self, data):
        if self.path in STORE:
            raise AlreadyExists()
        STORE[self.path] = data

    def delete(self):
        STORE.pop(self.path, None)


class Coll:
    def __init__(self, name):
        self.name = name

    def document(self, doc_id):
        return Doc(f"{self.name}/{doc_id}")


class Client:
    def collection(self, name):
        return Coll(name)


fs = types.ModuleType("google.cloud.firestore")
fs.Client, fs.ArrayUnion, fs.DELETE_FIELD, fs.SERVER_TIMESTAMP = Client, ArrayUnion, DELETE, "ts"
exc = types.ModuleType("google.api_core.exceptions")
exc.AlreadyExists = AlreadyExists
for name, mod in {
    "google": types.ModuleType("google"),
    "google.cloud": types.ModuleType("google.cloud"),
    "google.cloud.firestore": fs,
    "google.api_core": types.ModuleType("google.api_core"),
    "google.api_core.exceptions": exc,
}.items():
    sys.modules[name] = mod
sys.modules["google.cloud"].firestore = fs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main  # noqa: E402


# --- fake HTTP
class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._b = status, body or {}
        self.ok = 200 <= status < 300
        self.text = json.dumps(self._b)

    def json(self):
        return self._b

    def raise_for_status(self):
        assert self.ok


SENT_TG, SENT_QODER = [], []
QODER_STATUS = [200]
EVENTS = []


def fake_post(url, json=None, **kw):
    if "sendMessage" in url:
        SENT_TG.append(json["text"])
        return Resp()
    if "sendChatAction" in url:
        return Resp()
    if url.endswith("/sessions/sess_concierge/events"):
        if QODER_STATUS[0] != 200:
            return Resp(QODER_STATUS[0])
        SENT_QODER.append(json["events"][0]["content"][0]["text"])
        return Resp(200, {"data": [{"id": f"evt_user{len(SENT_QODER)}", "type": "user.message"}]})
    raise AssertionError(url)


def fake_get(url, params=None, **kw):
    ids = [e["id"] for e in EVENTS]
    start = ids.index(params["after_id"]) + 1 if params["after_id"] in ids else 0
    page = EVENTS[start:start + 2]  # tiny page size to exercise pagination
    return Resp(200, {"data": page, "last_id": page[-1]["id"] if page else None,
                      "has_more": start + 2 < len(EVENTS)})


main.requests.post, main.requests.get = fake_post, fake_get
client = main.app.test_client()


def tg(text, chat=111, secret="tg-secret"):
    return client.post("/telegram", json={"message": {"chat": {"id": chat}, "text": text}},
                       headers={"X-Telegram-Bot-Api-Secret-Token": secret})


def qoder(event_type, session, wid, ts=None, tamper=False):
    body = json.dumps({"type": "event", "id": wid,
                       "data": {"type": event_type, "id": session}}).encode()
    ts = str(ts or int(time.time()))
    sig = base64.b64encode(
        hmac.new(SECRET_RAW, wid.encode() + b"." + ts.encode() + b"." + body,
                 hashlib.sha256).digest()).decode()
    if tamper:
        body = body.replace(b"sess_", b"sesx_")
    return client.post("/qoder", data=body, headers={
        "Webhook-Id": wid, "Webhook-Timestamp": ts, "Webhook-Signature": f"v1,{sig}",
        "Content-Type": "application/json"})


def test_all():
    # Telegram: wrong secret rejected, stranger ignored
    assert tg("hi", secret="nope").status_code == 403
    assert tg("hi", chat=999).status_code == 200 and SENT_QODER == []

    # Owner message is forwarded and the cursor is set
    assert tg("/status").status_code == 200
    assert SENT_QODER == ["/status"]
    assert STORE["relay/state"]["cursor"] == "evt_user1"

    # Qoder: bad signature, stale timestamp, other session
    assert qoder("session.status_idled", "sess_concierge", "whe_x", tamper=True).status_code == 401
    assert qoder("session.status_idled", "sess_concierge", "whe_y",
                 ts=int(time.time()) - 1000).status_code == 401
    assert qoder("session.status_idled", "sess_trading", "whe_z").status_code == 200
    assert SENT_TG == []

    # Idle on the concierge session: agent messages are forwarded across pages
    EVENTS.extend([
        {"id": "evt_user1", "type": "user.message", "content": [{"type": "text", "text": "/status"}]},
        {"id": "evt_a1", "type": "agent.message", "content": [{"type": "text", "text": "Equity 100k"}]},
        {"id": "evt_tool", "type": "agent.tool_use", "content": []},
        {"id": "evt_a2", "type": "agent.message", "content": [{"type": "text", "text": "3 positions"}]},
    ])
    assert qoder("session.status_idled", "sess_concierge", "whe_1").status_code == 200
    assert SENT_TG == ["Equity 100k", "3 positions"]
    assert STORE["relay/state"]["cursor"] == "evt_a2"

    # Retry of the same delivery does nothing
    assert qoder("session.status_idled", "sess_concierge", "whe_1").status_code == 200
    assert SENT_TG == ["Equity 100k", "3 positions"]

    # Busy session: message is queued, then flushed on the next idle
    QODER_STATUS[0] = 409
    tg("/why NVDA")
    assert STORE["relay/state"]["pending"] == ["/why NVDA"] and "queued" in SENT_TG[-1]
    QODER_STATUS[0] = 200
    assert qoder("session.status_idled", "sess_concierge", "whe_2").status_code == 200
    assert SENT_QODER[-1] == "/why NVDA" and "pending" not in STORE["relay/state"]

    # Long replies are split to Telegram's limit
    SENT_TG.clear()
    main.tg_send("x" * 9000)
    assert [len(s) for s in SENT_TG] == [4096, 4096, 808]
    print("all tests passed")


if __name__ == "__main__":
    test_all()
