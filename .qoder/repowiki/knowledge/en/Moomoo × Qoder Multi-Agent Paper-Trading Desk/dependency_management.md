## Approach

This repository is a Python-based multi-agent paper-trading system. Dependencies are declared in only two places:

1. **Root `setup.py`** — orchestrates creation of agents, skills, environments, and deployments on Qoder Cloud Agents; it also pins the single pip package installed into the agent runtime.
2. **Skill scripts under `skills/*/scripts/`** — each skill is a self-contained zip uploaded to Qoder and must run with only stdlib modules (no per-skill `requirements.txt`).

There is no `pyproject.toml`, `Pipfile`, `poetry.lock`, `go.mod`, or `package.json`. No vendored third-party source code. The former Flask relay (`relay/`) was deleted entirely and no longer exists.

## Key Files

- `setup.py` — root orchestrator and the sole declaration of cloud-environment pip dependencies.
- `skills/telegram-notify/scripts/notify.py` — rewritten to use only stdlib (`urllib.request`, `html`, `json`, `os`, `sys`, `io`).
- `.gitignore` — present at repo root.

## Architecture and Conventions

### Root environment pinning (`setup.py`)

The `ENVIRONMENT_CONFIG` object declares the only pip package provisioned into every agent's runtime:

```python
"packages": {"pip": ["tzdata"]}
```

This is the sole third-party dependency manifest for the deployed agents. Adding more packages requires editing this list.

Network policy is equally explicit: networking is `limited`, MCP servers are allowed, package managers are allowed, but only `api.telegram.org` is whitelisted as an `allowed_host`.

### Skill contracts

Skills are zipped by `setup.py` (excluding `.pyc` files) and uploaded as custom skills. Their scripts are expected to import only Python stdlib modules; there is no per-skill dependency file. Current skills confirm this:

- `risk-gate/scripts/risk_gate.py` — filesystem-based risk gating against `config/risk_limits.json`.
- `trade-journal/scripts/journal.py` — append-only journal writer.
- `market-calendar/scripts/session.py` — market-session awareness.
- `telegram-notify/scripts/notify.py` — one-way Telegram notification using `urllib.request` (previously used the external `requests` library).

### Security boundary for Moomoo tools

`SIM_ORDER_TOOLS` exposes only `sim_trade_input_order`, `sim_trade_modify_order`, `sim_trade_cancel_order`. `BLOCKED_TOOLS` explicitly denies live-account and crypto writes (`trading_order_place`, `crypto_account_create_order`, etc.) from every agent including the trader. This is enforced through Qoder toolset permission policies, not through Python imports.

### What is NOT present

- No `relay/` directory (deleted along with its `requirements.txt`, `Dockerfile`, `main.py`, `README.md`, `test_relay.py`).
- No lockfiles (`requirements.txt` lock, `Pipfile.lock`, `poetry.lock`, `package-lock.json`).
- No private PyPI registry configuration (`PYPI_URL`, `PIP_INDEX_URL`, `--index-url`, `pip.conf`).
- No vendored third-party source code.
- No dependency update tooling (Dependabot, Renovate, `pip-audit`, `safety`) found in the repository tree.
- No `pyproject.toml` metadata for the project itself.

## Constraints

- The only explicitly versioned third-party library in the repository is `tzdata`, pinned via the Qoder API's `environment.config.packages.pip` list in `setup.py`.
- All skill scripts must run without additional pip installs — they are limited to Python stdlib plus whatever is added to that single `packages.pip` list.
- Outbound network access from agents is restricted to `api.telegram.org`; any new outbound dependency would require updating the `allowed_hosts` list in `ENVIRONMENT_CONFIG`.
- Secrets (`QODER_PAT`, `MOOMOO_MCP_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) are read exclusively from environment variables and are never committed.