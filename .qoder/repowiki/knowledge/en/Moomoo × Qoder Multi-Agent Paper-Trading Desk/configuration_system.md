## Approach

The project has no centralized configuration framework (no `.env` loader, no Pydantic `BaseSettings`, no YAML/TOML config). Instead it uses a **two-layer, environment-driven approach**:

1. **Deployment/runtime secrets and service wiring** are read directly from the process environment via `os.environ.get`. There is no schema validation or default for required keys — missing env vars raise `KeyError` at import/launch time.
2. **Trading policy data** lives in plain JSON files (`config/risk_limits.json` and an identical copy under `skills/risk-gate/risk_limits.json`) loaded on demand by the risk gate CLI.

There is no configuration schema, validation layer, hot-reload, or secret manager integration beyond Qoder's `/vaults` API used by `setup.py` to store the Moomoo MCP bearer token.

## Key Files

- `setup.py` — Qoder Cloud Agents deployment script; reads platform/model/MCP settings from env and persists agent/skill IDs into `ids.json`.
- `config/risk_limits.json` — Global risk policy (equity, position sizing, drawdown, instrument filters).
- `skills/risk-gate/risk_limits.json` — Bundled copy of the same policy consumed by the risk gate skill.
- `skills/risk-gate/scripts/risk_gate.py` — Loads `RISK_LIMITS` env var pointing to a JSON policy file (defaults to sibling `risk_limits.json`).
- `skills/trade-journal/scripts/journal.py` — Reads `DESK_HOME` and `START_EQUITY` from env.
- `skills/telegram-notify/scripts/notify.py` — Reads `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` from env; one-way notifier using `urllib.request`.
- `skills/market-calendar/scripts/session.py` — Uses argparse only; no env usage.
- `tests/test_scripts.py` — Overrides `DESK_HOME` via `os.environ.update(...)` to point scripts at a temp directory.

## Architecture & Conventions

### Environment variables

| Variable | Used By | Default | Notes |
|---|---|---|---|
| `QODER_BASE_URL` | `setup.py` | `https://api.qoder.com/api/v1/cloud` | Optional override of Qoder Cloud API base URL. |
| `QODER_PAT` | `setup.py` | empty string | Required unless `--dry-run`; `sys.exit("Set QODER_PAT, or use --dry-run.")`. |
| `MODEL_LEAD`, `MODEL_WORKER` | `setup.py` | `ultimate`, `auto` | Selects models per agent role. |
| `MOOMOO_MCP_URL`, `MOOMOO_MCP_TOKEN`, `MOOMOO_TOOLS`, `MOOMOO_ORDER_TOOLS` | `setup.py` | empty / unset | Controls whether Moomoo broker tools are wired and which ones are allowed. |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | `setup.py`, `skills/telegram-notify/scripts/notify.py` | none | Optional here: setup injects them into agent env when present; notify exits 0 with a warning if absent. |
| `DESK_HOME` | skill scripts | `/mnt/memory/trading-desk-state/desk` | Shared persistent workspace mounted into agents' runtime env by `setup.py`. |
| `START_EQUITY` | `skills/trade-journal/scripts/journal.py` | `"100000"` | Also echoed back from `setup.py` env vars. |
| `RISK_LIMITS` | `skills/risk-gate/scripts/risk_gate.py` | sibling `risk_limits.json` | Allows overriding the policy file path. |

### JSON policy files

The risk limits JSON defines hard trading constraints: starting equity, per-trade % risk, max positions, sector caps, minimum price/volume thresholds, stop-loss bands, reward-to-risk ratio, daily loss halt, drawdown reduction/kill levels, instrument permissions (`allow_short`, `allow_options`, `allow_leveraged_etfs`), options-specific underlyings/premium/position/delta/spread limits, and date-based calendar overlays (`no_new_entries`, `gross_factor`). The same file exists in two places — root `config/` and `skills/risk-gate/` — so the skill ships its own copy as a bundled asset while the repo root also carries a reference copy.

### Deployment-time configuration

`setup.py` is the single entry point that translates env + command-line flags into Qoder Cloud resources:
- Creates an environment resource with pip package `tzdata` and restricted networking allowing `api.telegram.org` plus MCP servers.
- Creates a memory store for durable desk state.
- Zips each `skills/<name>/` directory and uploads it as a custom skill.
- Optionally creates a Qoder `/vaults` credential entry for `MOOMOO_MCP_TOKEN`.
- Iterates the `AGENTS` list to create six agents (catalyst-scout, momentum-scout, **options-scout**, trader, desk-lead, reviewer) with their toolsets and skills.
- Persists every created ID into `ids.json` (a local deployment manifest), guarded by `DRY` mode.
- With `--update`, re-applies environment config and repoints deployments at updated agent versions.

Moomoo order tools are now pinned to the `SIM_*` functions (`sim_trade_input_order`, `sim_trade_modify_order`, `sim_trade_cancel_order`) while live crypto and account-write tools (`trading_order_place`, `crypto_account_create_order`, `quote_modify_user_security`, etc.) are explicitly denied for every agent, including the trader.

### Skill CLI convention

All skill scripts (`risk_gate.py`, `journal.py`, `session.py`) use `argparse` with `RawDescriptionHelpFormatter` for their CLI options. They share a common pattern: resolve `DESK_HOME` from env, derive file paths relative to the script's location, then parse args. There is no shared config-loading module — each script duplicates this logic.

The Telegram notification skill was rewritten to use `urllib.request` instead of `requests`, splits multi-line messages into HTML-formatted title+body chunks, and enforces a 4000-character limit per message. It never fails the caller — unreadable tokens or network errors print a warning and return exit code 0.

## Conventions & Constraints

- **Secrets are process-env only.** The setup script and skill scripts never read `.env` files, config directories, or secret managers. Missing required env vars fail loudly at import/launch time.
- **Optional env vars use `os.environ.get(key, default)`; required ones use `os.environ[key]`.** This distinction is consistent across all modules.
- **Risk policy is declarative JSON**, not code. Changes to risk limits require editing the JSON file(s); there is no schema validation or migration system in place.
- **`ids.json` is the deployment state store.** It is written by `setup.py` after each successful Qoder API call and read back on subsequent runs to avoid recreating resources. In `--dry-run` mode it is not persisted.
- **Skill scripts are self-contained CLIs**, not imported libraries. They access filesystem and env directly rather than going through a config abstraction.
- **No configuration validation** is performed anywhere in the codebase — neither env values nor JSON policy fields are validated against types or ranges before use.
- **The `test_scripts.py` fixture demonstrates the expected contract**: tests must set `DESK_HOME` to a writable temp directory before invoking skill scripts, confirming that `DESK_HOME` is the stable hook for test isolation.