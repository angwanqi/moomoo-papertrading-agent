## Approach

This repository is a Python-based multi-agent system. Dependencies are managed in two distinct scopes:

1. **Root-level orchestration script** (`setup.py`) — used to provision agents, skills, and environments on Qoder Cloud Agents via its public API.
2. **Telegram relay service** (`relay/`) — a Flask/Gunicorn web service with its own pinned dependency list.

There is no `pyproject.toml`, `Pipfile`, `poetry.lock`, or `go.mod`/`package.json`. No vendored third-party packages (no `vendor/`, `third_party/`, etc.).

## Key Files

- `setup.py` — the root entry point that also declares one runtime package for the cloud environment.
- `relay/requirements.txt` — the only explicit pip requirement file in the repo.
- `.gitignore` — present at the repo root; no `.venv/` or `__pycache__/` entries visible in the snapshot.

## Conventions Observed

### Root `setup.py`

- Uses only stdlib modules (`io`, `json`, `os`, `sys`, `zipfile`). Third-party usage is lazy-imported inside functions: `requests` is imported only when making HTTP calls to the Qoder API.
- Declares exactly one cloud-environment package via the Qoder API call:
  ```python
  "packages": {"pip": ["tzdata"]}
  ```
  This pins `tzdata` as the only pip package installed into the agent runtime environment.
- Skills under `skills/*/scripts/*.py` are zipped and uploaded as custom skills; they do not carry their own dependency manifests. Any additional skill dependencies would need to be added to the same `packages.pip` list above.
- Secrets (QODER_PAT, MOOMOO_MCP_TOKEN, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) are read from environment variables; none are committed.

### Relay service (`relay/requirements.txt`)

- All four dependencies are **pinned to exact versions**:
  - `flask==3.0.3`
  - `gunicorn==22.0.0`
  - `requests==2.32.3`
  - `google-cloud-firestore==2.19.0`
- No `constraints.txt`, `requirements-dev.txt`, or lockfile alongside it.
- The Dockerfile (`relay/Dockerfile`) builds the service container using this requirements file.

### What is NOT present

- No package-lock, poetry lock, Pipfile.lock, or equivalent lockfile.
- No private PyPI registry configuration (no `PYPI_URL`, `PIP_INDEX_URL`, `--index-url`, or `pip.conf`).
- No vendoring of third-party source code.
- No dependency update tooling (e.g., Dependabot, Renovate, `pip-audit`, `safety`) found in the repository tree.
- No `pyproject.toml` metadata for the project itself.

## Constraints

- The only explicitly versioned third-party libraries in the repository are the four entries in `relay/requirements.txt`; all use exact-pinned `==` constraints.
- The agent runtime environment accepts only `tzdata` through the Qoder API's `packages.pip` declaration in `setup.py`; adding more packages requires editing that line.
- Skill scripts (`skills/*/scripts/*.py`) have no per-skill dependency declarations — any extra imports must be satisfied by either being stdlib or by extending the root `packages.pip` list.