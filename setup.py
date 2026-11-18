#!/usr/bin/env python3
"""Create the trading desk on Qoder Cloud Agents through the public API.

  python3 setup.py --dry-run     print every request, call nothing
  python3 setup.py               create anything not yet recorded in ids.json
  python3 setup.py --update      also push current prompts/tools to existing agents

Environment variables:
  QODER_PAT            personal access token (required unless --dry-run)
  MOOMOO_MCP_URL       URL of the competition's Moomoo MCP server
  MOOMOO_MCP_TOKEN     optional bearer token for it (stored in a Qoder vault)
  MOOMOO_TOOLS         optional comma list of ALL Moomoo MCP tool names (from PREFLIGHT)
  MOOMOO_ORDER_TOOLS   optional comma list of the order-changing ones (place/modify/cancel)
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   optional, for notifications
  MODEL_LEAD           default "ultimate"   (desk-lead, advisor, reviewer)
  MODEL_WORKER         default "auto"       (scouts, trader, concierge)

Written from Qoder's public API docs. It has not been run against a live account:
use --dry-run first and read the payloads.
"""
import io
import json
import os
import sys
import zipfile

BASE = os.environ.get("QODER_BASE_URL", "https://api.qoder.com/api/v1/cloud")
ROOT = os.path.dirname(os.path.abspath(__file__))
IDS_PATH = os.path.join(ROOT, "ids.json")
DRY = "--dry-run" in sys.argv
UPDATE = "--update" in sys.argv
PAT = os.environ.get("QODER_PAT", "")
MODEL_LEAD = os.environ.get("MODEL_LEAD", "ultimate")
MODEL_WORKER = os.environ.get("MODEL_WORKER", "auto")
MCP_URL = os.environ.get("MOOMOO_MCP_URL", "")
DESK_HOME = "/data/.qoder/awareness/desk"
TZ = "America/New_York"


def split(name):
    return [t.strip() for t in os.environ.get(name, "").split(",") if t.strip()]


MOOMOO_TOOLS, ORDER_TOOLS = split("MOOMOO_TOOLS"), split("MOOMOO_ORDER_TOOLS")
ids = json.load(open(IDS_PATH)) if os.path.exists(IDS_PATH) and not DRY else {}
_fake = [0]


def call(method, path, payload=None, files=None):
    url = BASE + path
    if DRY:
        _fake[0] += 1
        shown = payload if files is None else {"multipart": list(files)}
        print(f"\n{method} {url}\n{json.dumps(shown, indent=2)[:6000]}")
        return {"id": f"dry_{_fake[0]}", "version": 1, "latest_version": "1"}
    import requests
    headers = {"Authorization": f"Bearer {PAT}"}
    r = requests.request(method, url, headers=headers, json=payload if files is None else None,
                         files=files, timeout=120)
    if not r.ok:
        sys.exit(f"{method} {path} failed: HTTP {r.status_code}\n{r.text[:2000]}")
    return r.json()


def remember(key, value):
    ids[key] = value
    if not DRY:
        with open(IDS_PATH, "w") as f:
            json.dump(ids, f, indent=2)


def prompt(name):
    shared = open(os.path.join(ROOT, "prompts", "_shared.md")).read()
    return open(os.path.join(ROOT, "prompts", f"{name}.md")).read() + "\n\n" + shared


def toolset(builtin, may_trade):
    allow = {"type": "always_allow"}
    tools = [{"type": "agent_toolset_20260401", "enabled_tools": builtin,
              "configs": [{"name": t, "permission_policy": allow} for t in builtin]}]
    if MCP_URL:
        mcp = {"type": "mcp_toolset", "mcp_server_name": "moomoo"}
        if MOOMOO_TOOLS:
            mcp["configs"] = [
                {"name": t, "permission_policy":
                    allow if (t not in ORDER_TOOLS or may_trade) else {"type": "always_deny"}}
                for t in MOOMOO_TOOLS]
        tools.append(mcp)
    return tools


#            name               model          built-in tools                               skills                                                          trades
AGENTS = [
    ("catalyst-scout", MODEL_WORKER, ["Bash", "Read", "Write", "WebSearch", "WebFetch"],
     ["trade-journal"], False),
    ("momentum-scout", MODEL_WORKER, ["Bash", "Read", "Write"],
     ["trade-journal"], False),
    ("trader", MODEL_WORKER, ["Bash", "Read", "Write"],
     ["risk-gate", "trade-journal", "market-calendar", "telegram-notify"], True),
    ("desk-lead", MODEL_LEAD, ["Bash", "Read", "Write", "WebSearch"],
     ["trade-journal", "market-calendar", "telegram-notify"], False),
    ("reviewer", MODEL_LEAD, ["Bash", "Read", "Write", "DeliverArtifacts"],
     ["risk-gate", "trade-journal", "market-calendar", "telegram-notify"], False),
    ("concierge", MODEL_WORKER, ["Bash", "Read", "Write"],
     ["risk-gate", "trade-journal", "market-calendar", "telegram-notify"], True),
]
DESCRIPTIONS = {
    "catalyst-scout": "Finds gap-and-hold setups on fresh catalysts. Read-only.",
    "momentum-scout": "Finds trend breakouts in the strongest sectors. Read-only.",
    "trader": "Executes risk-gate-approved orders and manages open positions.",
    "desk-lead": "Coordinator: regime, delegation to scouts, advisor challenge, order selection.",
    "reviewer": "End-of-day reconciliation, metrics, lessons, dashboard and report. Read-only.",
    "concierge": "Owner's Telegram contact: status questions and pause/resume/flatten controls.",
}
#               key                       agent        cron (New York time)   message
DEPLOYMENTS = [
    ("desk-morning", "desk-lead", "50 9 * * 1-5", "Run the morning desk."),
    ("desk-midday", "trader", "0 13 * * 1-5", "MIDDAY"),
    ("desk-preclose", "trader", "40 15 * * 1-5", "PRECLOSE"),
    ("desk-review", "reviewer", "10 16 * * 1-5", "Run the end-of-day review."),
    ("desk-halfday-preclose", "trader", "40 12 27 11 *", "PRECLOSE"),
    ("desk-halfday-review", "reviewer", "10 13 27 11 *", "Run the end-of-day review."),
]


def agent_payload(name, model, builtin, skills, may_trade):
    body = {
        "name": name, "description": DESCRIPTIONS[name], "model": model, "system": prompt(name),
        "tools": toolset(builtin, may_trade),
        "skills": [{"type": "custom", "skill_id": ids[f"skill:{s}"]} for s in skills],
        "metadata": {"project": "moomoo-qoder-challenge"},
    }
    if MCP_URL:
        body["mcp_servers"] = [{"type": "url", "name": "moomoo", "url": MCP_URL}]
    if name == "desk-lead":
        body["multiagent"] = {"type": "coordinator", "agents": [
            {"type": "agent", "id": ids["agent:catalyst-scout"], "version": "latest"},
            {"type": "agent", "id": ids["agent:momentum-scout"], "version": "latest"},
            {"type": "agent", "id": ids["agent:trader"], "version": "latest"},
            {"type": "advisor", "model": MODEL_LEAD},
        ]}
    return body


def env_vars():
    env = {"DESK_HOME": DESK_HOME, "START_EQUITY": "100000"}
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def resources():
    return [{"type": "memory_store", "memory_store_id": ids["memory_store"], "access": "read_write",
             "instructions": "Durable desk state: risk state, positions, journal, lessons. "
                             "Files live under the desk/ path."}]


def main():
    if not DRY and not PAT:
        sys.exit("Set QODER_PAT, or use --dry-run.")
    if not MCP_URL:
        print("WARNING: MOOMOO_MCP_URL is not set. Agents will be created without broker access.")

    if "environment" not in ids:
        remember("environment", call("POST", "/environments", {
            "name": "trading-desk", "config": {"type": "cloud", "packages": {"pip": ["tzdata"]}}})["id"])

    if "memory_store" not in ids:
        remember("memory_store", call("POST", "/memory_stores", {
            "name": "trading-desk-state",
            "description": "Risk state, position plans, journal, reviews and lessons for the trading desk."})["id"])

    for skill in ("risk-gate", "trade-journal", "market-calendar", "telegram-notify"):
        if f"skill:{skill}" in ids:
            continue
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            base = os.path.join(ROOT, "skills", skill)
            for folder, _, names in os.walk(base):
                for n in names:
                    if n.endswith(".pyc"):
                        continue
                    full = os.path.join(folder, n)
                    z.write(full, os.path.join(skill, os.path.relpath(full, base)))
        files = {"files": (f"{skill}.zip", buf.getvalue(), "application/zip")}
        remember(f"skill:{skill}", call("POST", "/skills", files=files)["id"])

    if MCP_URL and os.environ.get("MOOMOO_MCP_TOKEN") and "vault" not in ids:
        vault = call("POST", "/vaults", {"display_name": "Moomoo paper trading MCP", "metadata": {}})["id"]
        call("POST", f"/vaults/{vault}/credentials", {"auth": {
            "type": "static_bearer", "mcp_server_url": MCP_URL,
            "token": "<redacted>" if DRY else os.environ["MOOMOO_MCP_TOKEN"]}})
        remember("vault", vault)
    vault_ids = [ids["vault"]] if "vault" in ids else []

    for spec in AGENTS:
        key = f"agent:{spec[0]}"
        body = agent_payload(*spec)
        if key not in ids:
            remember(key, call("POST", "/agents", body)["id"])
        elif UPDATE:
            current = call("GET", f"/agents/{ids[key]}")
            body["version"] = current["version"]
            call("POST", f"/agents/{ids[key]}", body)
            print(f"updated {spec[0]}")

    env = env_vars()
    for key, agent, cron, message in DEPLOYMENTS:
        if f"deployment:{key}" in ids:
            continue
        shown_env = {k: ("<redacted>" if DRY and "TOKEN" in k else v) for k, v in env.items()}
        remember(f"deployment:{key}", call("POST", "/deployments", {
            "name": key, "description": f"{agent}: {message}",
            "agent": ids[f"agent:{agent}"], "environment_id": ids["environment"],
            "schedule": {"type": "cron", "expression": cron, "timezone": TZ},
            "initial_events": [{"type": "user.message", "content": [{"type": "text", "text": message}]}],
            "resources": resources(), "vault_ids": vault_ids,
            "metadata": {"project": "moomoo-qoder-challenge"},
            "environment_variables": ";".join(f"{k}={v}" for k, v in shown_env.items()),
        })["id"])

    if "session:concierge" not in ids:
        shown_env = {k: ("<redacted>" if DRY and "TOKEN" in k else v) for k, v in env.items()}
        remember("session:concierge", call("POST", "/sessions", {
            "agent": {"id": ids["agent:concierge"], "type": "agent"},
            "environment_id": ids["environment"], "title": "Desk concierge (Telegram)",
            "resources": resources(), "vault_ids": vault_ids, "environment_variables": shown_env})["id"])

    print("\nDone." if not DRY else "\nDry run complete: nothing was created.")
    if not DRY:
        print(json.dumps(ids, indent=2))
        print("\nConcierge session id for the Telegram relay:", ids["session:concierge"])


if __name__ == "__main__":
    main()
