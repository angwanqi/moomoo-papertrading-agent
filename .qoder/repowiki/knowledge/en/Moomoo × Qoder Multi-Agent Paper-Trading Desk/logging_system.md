## What system/approach is used

The repository no longer contains a central logging framework. The previous Flask relay (`relay/main.py`) that configured `logging.basicConfig(level=logging.INFO)` was deleted entirely (the `relay/` directory no longer exists). There is no third-party logger, no structured JSON formatter, and no process-wide log configuration anywhere in the remaining code.

Operational output now falls into two independent patterns:

1. **Console stdout via a local helper** — `tools/desk_serve.py` defines its own `log(msg)` function that prints `HH:MM:SS {message}` to stdout with `flush=True`. This is used for dashboard lifecycle events, HTTP request failures, and exception tracebacks; it is not a shared library (other modules do not import it).
2. **File-based decision logs** — agent decisions are written as append-only records through the `trade-journal` skill's `journal.py`, which the prompts describe as "the log" read by judges. The web dashboard consumes these files rather than a logger sink.
3. **Telegram notifications** — `skills/telegram-notify/scripts/notify.py` has no logging at all; failures are printed to stderr as `telegram send failed: <ExceptionType>` and the script exits 0 so notifications never break a trading run.

## Key files and packages

- `tools/desk_serve.py` — private read-only dashboard server; defines a module-local `log()` that writes timestamped lines to stdout.
- `skills/trade-journal/scripts/journal.py` — append-only file journal where agents record decisions (referenced by `_shared.md`).
- `skills/telegram-notify/scripts/notify.py` — one-way Telegram sender; emits failure strings to stderr but does not use `logging`.
- `web/dashboard.js` — client-side renderer that parses the structured `logs` array (`type`, `agent`, `text`, `ts`) produced by the agent runs and displayed in the dashboard.
- `prompts/_shared.md` — instructs agents to call `journal.py decision`; this is the application-level audit trail, not a logging-framework invocation.

## Architecture and conventions

- **No shared logger**: each component handles its own console output independently. `desk_serve.py`'s `log()` is not imported elsewhere; `notify.py` uses bare `print`; agent scripts write to files via `journal.py`.
- **Stdout/stderr convention**: dashboard events go to stdout with timestamps; transient Telegram/network errors go to stderr as short messages. No rotation, no file handler, no GCP logging integration.
- **Level strategy absent**: there is no `logging` level hierarchy. Severity is expressed ad hoc in message text (e.g., `sync failed, showing the last mirror: ...`, `quote {symbol} failed: ...`).
- **Structured fields live in data files, not in log messages**: the dashboard expects run records with `{type, agent, text, ts}` fields. These are produced by agent scripts writing to the journal, not by a structured logger.
- **Sensitive data redaction**: `desk_serve.py` calls `desk_sync.redact(str(ex))[:200]` before printing exceptions, limiting exposed content.

## Conventions and constraints

Observed conventions (descriptive):

1. Console diagnostics in the dashboard service go through the local `log()` helper, which prepends an ISO-like time stamp and flushes immediately.
2. Agent decisions are recorded via the `journal.py decision` CLI rather than via any logger — this is documented in `prompts/_shared.md` and consumed by the dashboard UI.
3. Telegram notification failures are non-fatal: `notify.py` catches every exception, prints a short `telegram send failed: <ExceptionType>` line to stderr, and returns exit code 0.
4. Exception tracebacks reaching the dashboard loop are redacted via `desk_sync.redact(traceback.format_exc())` before being written to the digest.
5. No environment variable or CLI flag controls a log level; the only configurable threshold would be the old `logging.INFO` from the deleted relay.

Rules enforced by the implementation:

- The `logging` stdlib is not imported anywhere in the current codebase, so there is no runtime hook point to install handlers, sinks, or formatters — output goes wherever `print` / `sys.stdout` / `sys.stderr` direct it.
- Because `basicConfig` is gone, there is no root logger to configure; any future `import logging` without explicit configuration will produce no output unless a handler is added explicitly.