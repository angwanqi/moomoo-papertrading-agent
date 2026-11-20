## Overview

The repository is a Python-based paper-trading desk composed of deterministic CLI skill scripts under `skills/`, a read-only local dashboard server under `tools/`, and subprocess-based tests. The Flask Telegram relay (`relay/`) has been removed; error handling now lives entirely in the skills, the dashboard tool, and the test harness. There is no custom error hierarchy, no sentinel-error module, and no `panic`/`recover` equivalent.

- Network failures are caught at call sites with narrow `try/except` blocks and converted into log lines or user-visible messages.
- Configuration / I/O errors are raised as native Python exceptions so callers can decide whether to fail fast or fall back.
- The Telegram notification skill deliberately swallows every exception so it can never break a trading run.
- The dashboard's `desk_serve.py` uses a top-level `try/except Exception` around its main loop, logging tracebacks via `traceback.format_exc()` while keeping the server alive.
- Tests use `subprocess.run` + `assert` (with an optional `ok=False` flag) rather than a test framework's assertion helpers.

## Key Files

| File | Role |
|---|---|
| `skills/telegram-notify/scripts/notify.py` | Best-effort Telegram notifier — exits 0 even when the API is down. |
| `skills/risk-gate/scripts/risk_gate.py` | Deterministic pre-trade risk gate; reads/writes JSON state files. |
| `tools/desk_serve.py` | Read-only local dashboard server using `http.server`; catches all loop exceptions and keeps running. |
| `tests/test_scripts.py` | End-to-end subprocess tests for the desk scripts. |

## Patterns Observed

### 1. Network-layer failures are localized with narrow `try/except` blocks

In `skills/telegram-notify/scripts/notify.py`, both the HTML-formatted first chunk and subsequent plain chunks are sent inside `try/except Exception` blocks. The module docstring states: *"Exits 0 even when Telegram is unreachable, so a notification can never break a trading run."* A formatting failure falls through to a second bare `post(...)` call that sends the message without HTML, ensuring delivery even if Telegram rejects the markup.

In `tools/desk_serve.py`, Yahoo quote fetching wraps each symbol in its own `try/except Exception as ex` and logs `f"quote {s} failed: {type(ex).__name__}"`, allowing one bad symbol to fail without poisoning the rest of the quote map.

### 2. Configuration / file-not-found is propagated, not swallowed

`risk_gate.py`'s `load_json(path, default=None)` re-raises `FileNotFoundError` when no default is supplied, letting a missing config kill the process deterministically. When a default is given, it falls back to that value. This pattern is used for both `risk_limits.json` and the persisted `risk_state.json`.

### 3. Invalid input uses explicit exit codes

`risk_gate.py` uses `sys.exit(f"regime must be one of {REGIMES}")` for invalid regime values, since it is invoked as a subprocess by tests and agents. The dashboard similarly uses `sys.exit("Node.js 22+ is needed for the dashboard...")` when the required runtime binary is absent.

### 4. No custom exception types or sentinel errors

There is no `errors/` package, no tagged error codes, and no central error enumeration. Errors are expressed as:

- Native Python exceptions (`FileNotFoundError`, `ValueError`, `TypeError`, `requests.RequestException`).
- Broad `except Exception` blocks in non-fatal paths.
- Structured log lines via `log(...)` / `print(...)`.
- Process exit codes: `sys.exit(...)` from CLI entry points.

### 5. Notification skill swallows everything intentionally

Both the old relay's `tg_send` and the standalone `notify.py` swallow transport errors. In `notify.py`, the broad `except Exception` block prints `f"telegram send failed: {type(exc).__name__}"` and returns normally. The design choice is documented in the module docstring and enforced by the catch-all handler. This is the only place in the repo where swallowing all exceptions is intentional and documented.

### 6. Dashboard keeps running despite inner failures

`desk_serve.py` wraps its entire update loop in `try/except Exception:` and logs `"rebuild failed:\n" + desk_sync.redact(traceback.format_exc())`. An outer `try/except KeyboardInterrupt` handles shutdown. The HTTP handler itself does not wrap `do_GET` because `BaseHTTPRequestHandler` already converts unhandled exceptions to 500 responses.

### 7. Tests assert failure paths explicitly

`tests/test_scripts.py` runs each skill as a subprocess and asserts either success or a specific failure shape:

- `run(script, ..., ok=True)` expects returncode 0 unless `ok=False` is passed.
- Risk-gate veto reasons are asserted as substrings in the JSON output (e.g. `"daily new-entry limit"`, `"already held"`, `"premium_per_trade"`).
- State transitions (HALT_DAY → NORMAL, KILLED → PAUSED → NORMAL) are asserted through `gate("status", ...)` calls.
- Environment variables such as `TELEGRAM_BOT_TOKEN` are explicitly popped from the test environment so the notify skill's "not set" path is exercised implicitly through other assertions.