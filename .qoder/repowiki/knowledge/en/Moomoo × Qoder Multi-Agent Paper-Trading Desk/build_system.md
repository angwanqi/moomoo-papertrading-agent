## What system/approach is used

This repository has no Makefile, no CI pipeline, and no versioned release process. Build and deployment are split into two very different concerns:

1. **Agent provisioning** — `setup.py` is the project's primary build/deploy script. It calls the Qoder Cloud API (`https://api.qoder.com/api/v1/cloud`) to create an environment, a memory store, four skill packages (zip archives of `skills/<name>/`), vault credentials, six agents, and five scheduled deployments.
2. **Container image for the Telegram relay** — `relay/Dockerfile` builds a Python 3.12-slim image that installs Flask, Gunicorn, requests, and google-cloud-firestore from `relay/requirements.txt`, then runs the Gunicorn server bound to `$PORT`.

There is no automated CI/CD, no lint or test harness invoked by the build, no cross-compilation, and no artifact registry. The only "testing" entry point is a standalone pytest file under `tests/test_scripts.py`.

## Key files and packages

- `setup.py` — Qoder Cloud agent/skill/environment orchestrator; reads `prompts/*.md`, zips `skills/*`, persists created resource IDs in `ids.json`.
- `relay/Dockerfile` — Gunicorn container for the Telegram↔Qoder relay service.
- `relay/requirements.txt` — pinned relay dependencies (Flask 3.0.3, gunicorn 22.0.0, requests 2.32.3, google-cloud-firestore 2.19.0).
- `config/risk_limits.json` — static risk parameters consumed at runtime by the `risk-gate` skill.
- `prompts/_shared.md` plus one prompt per agent role — packaged as agent system prompts via `setup.py`'s `prompt()` helper.

## Architecture and conventions

### Agent provisioning (`setup.py`)

- **Dry-run first**: running without `QODER_PAT` prints HTTP payloads instead of calling the API; the module docstring instructs users to start with `python3 setup.py --dry-run`.
- **Idempotent provisioning**: `ids.json` caches created-resource IDs across runs; existing resources are skipped unless `--update` is passed.
- **Skill packaging**: each skill under `skills/<name>/` is recursively zip-packed (excluding `.pyc` files) and uploaded as a custom skill via `/skills`.
- **MCP toolset scoping**: when `MOOMOO_MCP_URL` is set, skills receive a filtered MCP toolset where order-changing tools (`place`/`modify`/`cancel`) are denied unless the agent is marked `may_trade=True`.
- **Agent model roles**: `MODEL_LEAD` defaults to `ultimate`; `MODEL_WORKER` defaults to `auto`. Six agents are defined in a single `AGENTS` list with tuples of `(name, model, builtins, skills, may_trade)`.
- **Scheduled deployments**: `DEPLOYMENTS` defines cron expressions in New York timezone (`TZ = "America/New_York"`) for morning desk, midday, pre-close, end-of-day review, and half-day variants.
- **Environment injection**: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are forwarded into agent environments only when present locally.
- **Vault secrets**: if `MOOMOO_MCP_TOKEN` is set, it is stored in a Qoder vault as a static bearer credential.

### Relay containerization (`relay/Dockerfile`)

- Base image: `python:3.12-slim`.
- Environment variable `PYTHONUNBUFFERED=1` enables unbuffered Python output (important for streamed webhook responses).
- Dependency install uses `pip install --no-cache-dir -r requirements.txt` during image build.
- Runtime command: `gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 60 main:app` — single worker, 8 threads, 60s request timeout.
- Port is externalized via `$PORT`, matching Google Cloud Run expectations.

## Conventions and constraints

- **No Makefile, no CI, no package index**: there is no `Makefile`, no `.github/workflows`, no `pyproject.toml` metadata, no wheel/sdist publishing, and no Docker registry push. The project is deployed manually by running `setup.py` and pushing the relay image to a container registry externally.
- **Secrets are environment-driven**: `QODER_PAT`, `MOOMOO_MCP_URL`, `MOOMOO_MCP_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `MODEL_LEAD`, `MODEL_WORKER`, `MOOMOO_TOOLS`, `MOOMOO_ORDER_TOOLS`, `QODER_BASE_URL` — all configured through environment variables, never hardcoded.
- **State persistence on disk**: `ids.json` is the local state store for provisioned resource IDs; it is read/written directly by `remember()`.
- **Pinned dependencies**: `relay/requirements.txt` pins exact versions; `setup.py` does not declare package dependencies but adds `tzdata` as a pip package inside the Qoder cloud environment.
- **Python 3.12 target**: the Dockerfile and shebangs target Python 3.12 consistently.
- **Timezone convention**: all cron schedules use New York time (`America/New_York`).
- **Risk policy as data**: `config/risk_limits.json` and `skills/risk-gate/risk_limits.json` hold declarative risk limits consumed at runtime rather than via config management.