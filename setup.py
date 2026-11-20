#!/usr/bin/env python3
"""Create the trading desk on Qoder Cloud Agents through the public API.

  python3 setup.py --dry-run     print every request, call nothing
  python3 setup.py               create anything not yet recorded in ids.json
  python3 setup.py --update      also push current prompts/tools to existing agents and
                                 repoint the deployments at the new agent versions

Environment variables:
  QODER_PAT            personal access token (required unless --dry-run)
  MOOMOO_MCP_URL       URL of the competition's Moomoo MCP server
  MOOMOO_MCP_TOKEN     optional bearer token for it (stored in a Qoder vault)
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   optional, for Telegram notifications
  MODEL_LEAD           default "ultimate"   (desk-lead, advisor, reviewer)
  MODEL_WORKER         default "auto"       (scouts, trader)

To reuse an existing vault, put {"vault": "vault_..."} in ids.json before the first run.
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
DESK_HOME = "/mnt/memory/trading-desk-state/desk"
TZ = "America/New_York"


# Paper order tools: the trader only.
SIM_ORDER_TOOLS = ["sim_trade_input_order", "sim_trade_modify_order", "sim_trade_cancel_order"]
# Live-account, crypto and settings writes: hidden from every agent, the trader included.
BLOCKED_TOOLS = ["trading_order_place", "trading_order_confirm", "trading_order_replace",
                 "trading_order_cancel", "crypto_account_create_order", "crypto_account_modify_order",
                 "crypto_account_cancel_order", "quote_modify_user_security"]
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
        deny = {"type": "always_deny"}
        tools.append({
            "type": "mcp_toolset", "mcp_server_name": "moomoo", "permission_policy": allow,
            "configs": [{"name": t, "enabled": False, "permission_policy": deny} for t in BLOCKED_TOOLS]
                     + [{"name": t, "enabled": may_trade, "permission_policy": allow if may_trade else deny}
                        for t in SIM_ORDER_TOOLS]})
    return tools


#            name               model          built-in tools                               skills                                                          trades
AGENTS = [
    ("catalyst-scout", MODEL_WORKER, ["Bash", "Read", "Write", "WebSearch", "WebFetch"],
     ["trade-journal"], False),
    ("momentum-scout", MODEL_WORKER, ["Bash", "Read", "Write"],
     ["trade-journal"], False),
    ("options-scout", MODEL_WORKER, ["Bash", "Read", "Write", "WebSearch"],
     ["risk-gate", "trade-journal"], False),
    ("trader", MODEL_WORKER, ["Bash", "Read", "Write"],
     ["risk-gate", "trade-journal", "market-calendar", "telegram-notify"], True),
    ("desk-lead", MODEL_LEAD, ["Bash", "Read", "Write", "WebSearch"],
     ["trade-journal", "market-calendar", "telegram-notify"], False),
    ("reviewer", MODEL_LEAD, ["Bash", "Read", "Write", "DeliverArtifacts"],
     ["risk-gate", "trade-journal", "market-calendar", "telegram-notify"], False),
]
ENVIRONMENT_CONFIG = {
    "type": "cloud", "packages": {"pip": ["tzdata"]},
    "networking": {"type": "limited", "allow_mcp_servers": True,
                   "allow_package_managers": True, "allowed_hosts": ["api.telegram.org"]}}
DESCRIPTIONS = {
    "catalyst-scout": "Finds gap-and-hold setups on fresh catalysts. Read-only.",
    "momentum-scout": "Finds trend breakouts and pullback reclaims in liquid technology names. Read-only.",
    "options-scout": "Finds bought call and put ideas on liquid technology names. Read-only.",
    "trader": "Executes risk-gate-approved orders and manages open positions.",
    "desk-lead": "Coordinator: regime, delegation to scouts, advisor challenge, order selection.",
    "reviewer": "End-of-day reconciliation, metrics, lessons, dashboard and report. Read-only.",
}
#               key                       agent        cron (New York time)   message
DEPLOYMENTS = [
    ("desk-morning", "desk-lead", "50 9 * * 1-5", "Run the morning desk."),
    ("desk-midday", "trader", "0 13 * * 1-5", "MIDDAY"),
    ("desk-preclose", "trader", "40 15 * * 1-5", "PRECLOSE"),
    ("desk-review", "reviewer", "10 16 * * 1-5", "Run the end-of-day review."),
    ("desk-halfday-preclose", "trader", "40 12 27 11 *", "PRECLOSE"),
    ("desk-halfday-review", "reviewer", "10 13 27 11 *", "Run the end-of-day review."),
    ("desk-watch", "trader", "15,45 10-14 * * 1-5", "MIDDAY"),
    ("desk-watch-late", "trader", "15 15 * * 1-5", "MIDDAY"),
    ("desk-scan", "desk-lead", "30 11,13,14 * * 1-5", "Run the morning desk."),
    ("desk-scan-ant", "desk-lead", "2,12,22 15 20 11 *", "ANT_CHECK"),
    ("desk-ant-check", "desk-lead", "2,12,22,32,42,52 11-14 20 11 *", "ANT_CHECK"),
    ("desk-ant-check-half", "desk-lead", "2,12,22,32,42,52 10 20 11 *", "ANT_CHECK"),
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
            {"type": "agent", "id": ids["agent:options-scout"], "version": "latest"},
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
                             "Mounted at /mnt/memory/trading-desk-state; files live under desk/."}]


def main():
    if not DRY and not PAT:
        sys.exit("Set QODER_PAT, or use --dry-run.")
    if not MCP_URL:
        print("WARNING: MOOMOO_MCP_URL is not set. Agents will be created without broker access.")

    if "environment" not in ids:
        remember("environment", call("POST", "/environments", {
            "name": "trading-desk", "config": ENVIRONMENT_CONFIG})["id"])
    elif UPDATE:
        call("POST", f"/environments/{ids['environment']}", {"config": ENVIRONMENT_CONFIG})
        print("updated environment")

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
    env_string = ";".join(f"{k}={v}" for k, v in env.items())
    for key, agent, cron, message in DEPLOYMENTS:
        if f"deployment:{key}" in ids:
            if UPDATE:
                # Deployments pin an agent version, so repoint them at the one just pushed.
                aid = ids[f"agent:{agent}"]
                version = call("GET", f"/agents/{aid}")["version"]
                call("POST", f"/deployments/{ids[f'deployment:{key}']}", {
                    "agent": {"id": aid, "type": "agent", "version": version},
                    "environment_variables": env_string, "resources": resources()})
                print(f"updated {key} -> {agent} v{version}")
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

    print("\nDone." if not DRY else "\nDry run complete: nothing was created.")
    if not DRY:
        print(json.dumps(ids, indent=2))


if __name__ == "__main__":
    main()
