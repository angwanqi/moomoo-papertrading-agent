## Overview

This repository is a Python-based paper-trading desk composed of a Flask relay service (`relay/`) and several CLI skill scripts under `skills/`. There is no custom error hierarchy, no sentinel-error module, and no `panic`/`recover` equivalent. Error handling is local and pragmatic:

- Network failures are caught at call sites and converted into logs or user-visible messages.
- Configuration / I/O errors are raised as native Python exceptions so callers can decide whether to fail fast or fall back.
- The Telegram notification skill deliberately swallows every exception so it can never break a trading run.
- The Flask relay uses `abort()` for invalid requests and returns explicit HTTP codes instead of raising unhandled exceptions from routes.
- Tests use `subprocess.run` + `assert` (with an optional `ok=False` flag) rather than a test framework's assertion helpers.

## Key Files

| File | Role |
|---|---|
| `relay/main.py` | Flask webhook relay; handles Telegram → Qoder forwarding and idempotent idle-webhook processing via Firestore. |
| `relay/test_relay.py` | Unit tests that mock `requests` and fabricate a fake `google.api_core.exceptions.AlreadyExists`. |
| `skills/risk-gate/scripts/risk_gate.py` | Deterministic pre-trade risk gate; reads/writes JSON state files. |
| `skills/telegram-notify/scripts/notify.py` | Best-effort Telegram notifier — exits 0 even when the API is down. |
| `tests/test_scripts.py` | End-to-end subprocess tests for the desk scripts. |

## Patterns Observed

### 1. Network-layer failures are localized with `try/except` blocks

In `relay/main.py`, every outbound HTTP call has its own narrow handler:

- `tg_typing()` catches `requests.RequestException` silently (the typing indicator must not fail the route).
- `telegram_webhook()` catches `requests.RequestException` around `qoder_send_user_message`, logs it, sends a user-facing "Relay error" message, and still returns `200` to Telegram (so they do not retry).
- `verify_qoder_signature()` catches `(ValueError, TypeError)` around `int()` and `base64.b64decode(..., validate=True)` and returns `False` instead of propagating.
- `qoder_agent_messages_after()` calls `r.raise_for_status()` on the response before parsing, letting non-2xx responses surface as HTTP errors up to the Flask layer.

The same pattern appears in `skills/telegram-notify/scripts/notify.py`, where the entire `urllib.request.urlopen` call is wrapped in `except Exception` with the docstring explicitly stating: *"never fail the run because of a notification."*

### 2. Configuration / file-not-found is propagated, not swallowed

`risk_gate.py`'s `load_json(path, default=None)` re-raises `FileNotFoundError` when no default is supplied, letting a missing config kill the process deterministically. When a default is given, it falls back to that value. This is used for both `risk_limits.json` and the persisted `risk_state.json`.

### 3. Duplicate-idempotency via a domain-specific exception

The `/qoder` idle-webhook endpoint uses Google Cloud Firestore's `AlreadyExists` exception as a deduplication signal:

```python
seen.create({"at": firestore.SERVER_TIMESTAMP})
except AlreadyExists:
    return "", 200   # already handled — Qoder will retry; we drop
```

If any other exception occurs while processing, the seen-document is deleted so the next retry succeeds, then logged via `log.exception("Failed handling idle webhook")` and returned as HTTP 500.

### 4. Invalid input uses Flask `abort()`

- Missing or wrong Telegram secret → `abort(403)`.
- Missing or invalid Qoder signature → `abort(401)`.
- These bypass normal route try/except blocks and go straight to Flask's default error handler.

### 5. No custom exception types or sentinel errors

There is no `errors/` package, no `raise ValueError(...)` with tagged codes, and no central error enumeration. Errors are expressed as:

- Native Python exceptions (`FileNotFoundError`, `ValueError`, `TypeError`, `requests.RequestException`, `google.api_core.exceptions.AlreadyExists`).
- Structured log messages via `logging.log.error` / `log.exception`.
- Human-readable strings sent back through Telegram (e.g. `f"Relay error: could not reach Qoder ({type(exc).__name__})."`).
- Process exit codes: `sys.exit(f"regime must be one of {REGIMES}")` in `risk_gate.py`.

### 6. Skill scripts treat notifications as fire-and-forget

Both the relay's `tg_send` and the standalone `notify.py` swallow transport errors. The intent is documented in the notify script's module docstring and enforced by the broad `except Exception` block. The design choice is that notification delivery is best-effort and must never interrupt the core trading pipeline.

### 7. Tests assert failure paths explicitly

`tests/test_scripts.py` runs each skill as a subprocess and asserts either success or a specific failure shape:

- `run(script, ..., ok=False)` expects a non-zero return code and asserts the stderr is empty only when `ok=True`.
- The risk gate audit path is verified by asserting `bad.returncode == 2` and checking the `breaches` list in stdout.
- `relay/test_relay.py` mocks `requests.Response.raise_for_status` and raises a fabricated `AlreadyExists` to exercise the idempotency branch.

## Conventions and Constraints

- **No global error class:** All errors are represented by standard-library or third-party exceptions plus log lines and HTTP status codes.
- **Webhook handlers always respond to the sender:** Both `/telegram` and `/qoder` return an HTTP response (200, 401, 403, 500) even when internal processing fails, so upstream services (Telegram, Qoder) do not keep retrying indefinitely.
- **Notifications are non-fatal:** Any exception inside `notify.py` is caught and logged to stdout; the process still exits 0. This is the only place in the repo where a broad `except Exception` is intentional and documented.
- **Idempotency relies on `AlreadyExists`:** The Firestore `create()` call doubles as a lock; duplicate webhooks are dropped without processing. A generic exception deletes the lock so retries are allowed.
- **CLI argument validation exits immediately:** `risk_gate.py` uses `sys.exit(...)` for invalid regime values rather than raising an exception, since it is invoked as a subprocess by tests and agents.
- **No `try/finally` resource cleanup beyond atomic file writes:** State persistence uses a write-to-tmp + `os.replace` pattern (in `save_state`) to avoid partial writes, but there is no general-purpose transaction wrapper.