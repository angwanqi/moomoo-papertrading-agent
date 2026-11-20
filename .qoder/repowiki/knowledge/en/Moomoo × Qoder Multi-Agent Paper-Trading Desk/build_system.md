## What system/approach is used

This repository has no Makefile, no CI pipeline, and no versioned release process. Build and deployment consist of a single Python script — `setup.py` — that calls the Qoder Cloud Agents API to create an environment, memory store, skill packages, vault credentials, six agents, and cron-scheduled deployments. The previous Flask-based Telegram relay (`relay/`) was completely removed; Telegram messaging is now delivered directly by the `telegram-notify` skill using `urllib`, so there is no Dockerfile or container image in this repository.

There is no automated CI/CD, no lint or test harness invoked by the build, no cross-compilation, and no artifact registry. Testing is limited to standalone pytest files under `tests/test_scripts.py` plus a Mocha-style acceptance test for the local dashboard under `tests/test_dashboard.mjs`.

## Key files and packages

- `setup.py` — sole orchestrator: provisions Qoder Cloud resources, zips skills, persists IDs in `ids.json`.
- `config/risk_limits.json` — static risk parameters consumed at runtime by the `risk-gate` skill.
- `prompts/*.md` — role prompts packaged into agent system definitions via `prompt()`; concierge replaced by `options-scout.md`.
- `skills/*/scripts/*.py` — deterministic skill scripts (market-calendar, risk-gate, telegram-notify, trade-journal) zip-packed by `setup.py`.
- `functions/*` — Google Cloud Functions entry points for the desk service (separate from the provisioning script).
- `tools/dashboard.mjs`, `web/index.html`, `web/dashboard.js`, `web/dashboard.css` — private read-only web dashboard deployed alongside the desk.
- `.Paper Trading Desk.qoder.site` — Qoder site metadata for the project.

## Architecture and conventions

### Agent provisioning (`setup.py`)

- **Dry-run first**: without `QODER_PAT`, every HTTP request is printed instead of executed; the module docstring instructs users to start with `python3 setup.py --dry-run`.
- **Idempotent provisioning**: `ids.json` caches created-resource IDs across runs; existing resources are skipped unless `--update` is passed.
- **Skill packaging**: each skill under `skills/<name>/` is recursively zip-packed (excluding `.pyc` files) and uploaded as a custom skill via `/skills`. The four current skills are `risk-gate`, `trade-journal`, `market-calendar`, and `telegram-notify`.
- **MCP toolset scoping**: when `MOOMOO_MCP_URL` is set, skills receive a filtered MCP toolset where live-account, crypto, and settings-write functions are explicitly blocked via `BLOCKED_TOOLS`, while paper-order functions (`SIM_ORDER_TOOLS`) are enabled only for agents marked `may_trade=True` (currently only the `trader`).
- **Agent model roles**: `MODEL_LEAD` defaults to `ultimate`; `MODEL_WORKER` defaults to `auto`. Six agents are defined in `AGENTS`: catalyst-scout, momentum-scout, options-scout (replacing concierge), trader, desk-lead, reviewer.
- **Multiagent coordination**: the `desk-lead` agent is configured as a coordinator pointing at the other five agents at `version: "latest"`.
- **Scheduled deployments**: `DEPLOYMENTS` defines cron expressions in New York timezone (`TZ = "America/New_York"`) covering morning desk, midday, pre-close, end-of-day review, half-day variants, watch windows, and multiple ANT-check schedules.
- **Deployment repointing on `--update`**: after pushing updated agent versions, each existing deployment is re-submitted with its newly fetched agent version, keeping the schedule intact.
- **Environment injection**: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are forwarded into agent environments only when present locally; `DESK_HOME=/mnt/memory/trading-desk-state/desk` and `START_EQUITY=100000` are always injected.
- **Vault secrets**: if `MOOMOO_MCP_TOKEN` is set, it is stored in a Qoder vault as a static bearer credential keyed to the MCP server URL.
- **Environment configuration**: cloud environment enables `limited` networking with `allow_mcp_servers=True`, `allow_package_managers=True`, and `allowed_hosts=["api.telegram.org"]`; pip package `tzdata` is installed inside the cloud environment.

### No relay containerization

The `relay/Dockerfile`, `relay/main.py`, `relay/requirements.txt`, and `relay/test_relay.py` have been deleted. Telegram notifications are now sent directly by the `telegram-notify` skill's `scripts/notify.py` using `urllib.request` (no external requests library), with multi-line messages split into HTML-formatted title+body chunks capped at 4000 characters per message.

## Conventions and constraints

- **No Makefile, no CI, no package index**: there is no `Makefile`, no `.github/workflows`, no `pyproject.toml` metadata, no wheel/sdist publishing, and no Docker registry push. Deployment is manual via `python3 setup.py [--dry-run|--update]`.
- **Secrets are environment-driven**: `QODER_PAT`, `MOOMOO_MCP_URL`, `MOOMOO_MCP_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `MODEL_LEAD`, `MODEL_WORKER`, `QODER_BASE_URL` — all configured through environment variables, never hardcoded.
- **State persistence on disk**: `ids.json` is the local state store for provisioned resource IDs; it is read/written directly by `remember()`.
- **Pinned dependency policy**: the old `relay/requirements.txt` pinned exact versions; the new approach pins behavior at the skill level (e.g., `urllib` in telegram-notify, `tzdata` installed in the cloud environment). No root-level dependency manifest exists.
- **Python 3 target**: shebangs and cloud environment use `#!/usr/bin/env python3` consistently.
- **Timezone convention**: all cron schedules use New York time (`America/New_York`).
- **Risk policy as data**: `config/risk_limits.json` and `skills/risk-gate/risk_limits.json` hold declarative risk limits consumed at runtime rather than via config management.
- **Live trading protection**: the builder hardcodes `BLOCKED_TOOLS` to exclude `trading_order_place`, `trading_order_confirm`, `trading_order_replace`, `trading_order_cancel`, `crypto_account_create_order`, `crypto_account_modify_order`, `crypto_account_cancel_order`, and `quote_modify_user_security` from all agents' MCP toolsets; only `sim_trade_*` order tools are conditionally allowed for `may_trade=True` agents.