#!/usr/bin/env python3
"""Mirror the cloud desk to data/: memory-store files, run logs and deployment status.

  python3 tools/desk_sync.py            incremental (finished runs are fetched once)
  python3 tools/desk_sync.py --full     refetch every run log

Read-only against Qoder. Needs QODER_PAT (read from .env) and ids.json.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
BASE = os.environ.get("QODER_BASE_URL", "https://api.qoder.com/api/v1/cloud")
SECRET_KEYS = ("QODER_PAT", "TELEGRAM_BOT_TOKEN", "MOOMOO_MCP_TOKEN")
ACTIVE = ("running", "rescheduling", "pending", "starting")


def load_env():
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.replace("export ", "").strip(), v.strip().strip("'\""))


def redact(text):
    for k in SECRET_KEYS:
        v = os.environ.get(k)
        if v:
            text = text.replace(v, "<redacted>")
    return re.sub(r"\b\d{6,}:[\w-]{30,}", "<redacted>", text)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def main():
    import requests
    load_env()
    pat = os.environ.get("QODER_PAT")
    if not pat:
        sys.exit("QODER_PAT is not set (put it in .env).")
    ids = json.load(open(os.path.join(ROOT, "ids.json")))
    http = requests.Session()
    http.headers["Authorization"] = f"Bearer {pat}"

    def get(path, **params):
        r = http.get(BASE + path, params=params, timeout=60)
        r.raise_for_status()
        return r.json()

    def pages(path, **params):
        page = None
        while True:
            j = get(path, **dict(params, **({"page": page} if page else {})))
            yield from j.get("data", [])
            page = j.get("next_page")
            if not page:
                return

    # 1. Desk state: every file in the memory store.
    store = ids["memory_store"]
    index_path = os.path.join(DATA, "desk_index.json")
    index = json.load(open(index_path)) if os.path.exists(index_path) else {}
    files = fetched = 0
    after = None
    while True:
        j = get(f"/memory_stores/{store}/memories", limit=100, **({"after_id": after} if after else {}))
        for m in j["data"]:
            files += 1
            local = os.path.join(DATA, m["path"])
            if index.get(m["path"]) == m["content_sha256"] and os.path.exists(local):
                continue
            content = get(f"/memory_stores/{store}/memories/{m['id']}").get("content") or ""
            write(local, content)
            index[m["path"]] = m["content_sha256"]
            fetched += 1
        if not j.get("has_more") or not j["data"]:
            break
        after = j["last_id"]
    write(index_path, json.dumps(index, indent=2))

    # 2. Run logs: one file per session, with its events.
    agent_names = {v: k.split(":", 1)[1] for k, v in ids.items() if k.startswith("agent:")}
    sdir = os.path.join(DATA, "sessions")
    sessions = new = 0
    for s in pages("/sessions", limit=50):
        if (s.get("agent") or {}).get("id") not in agent_names:
            continue
        sessions += 1
        path = os.path.join(sdir, s["id"] + ".json")
        if "--full" not in sys.argv and os.path.exists(path):
            old = json.load(open(path))["session"]
            if old.get("updated_at") == s.get("updated_at") and old.get("status") not in ACTIVE:
                continue
        agent = s.get("agent") or {}
        slim = {k: v for k, v in s.items() if k not in ("agent", "environment_variables")}
        slim["agent"] = {"id": agent.get("id"), "name": agent.get("name"), "version": agent.get("version"),
                         "model": (agent.get("model") or {}).get("id")}
        events = list(pages(f"/sessions/{s['id']}/events", limit=100))
        for e in events:
            e["thread_agent"] = agent.get("name")
        # Scouts, the Advisor and a delegated trader run in child threads with their own event logs.
        seen = {e["id"] for e in events}
        for t in [e for e in events if e["type"] == "session.thread_created" and e.get("session_thread_id")]:
            for e in pages(f"/sessions/{s['id']}/threads/{t['session_thread_id']}/events", limit=100):
                if e["id"] not in seen:
                    seen.add(e["id"])
                    events.append(dict(e, thread_agent=t.get("agent_name")))
        events.sort(key=lambda e: e.get("processed_at") or e.get("created_at") or "")
        write(path, redact(json.dumps({"session": slim, "events": events})))
        new += 1

    # 3. Schedules.
    deps = []
    for k, v in ids.items():
        if k.startswith("deployment:"):
            d = get(f"/deployments/{v}")
            deps.append({"name": d["name"], "id": v, "status": d["status"],
                         "agent": agent_names.get(d["agent"]["id"], d["agent"]["id"]),
                         "agent_version": d["agent"].get("version"),
                         "cron": d["schedule"].get("expression"), "timezone": d["schedule"].get("timezone"),
                         "upcoming": d["schedule"].get("upcoming_runs_at", [])[:3]})
    write(os.path.join(DATA, "deployments.json"), json.dumps(deps, indent=2))
    print(f"synced: {files} desk files ({fetched} changed), {sessions} runs ({new} fetched), {len(deps)} schedules")


if __name__ == "__main__":
    main()
