## What system/approach is used

The repository contains logging code only in the Telegram ↔ Qoder Cloud Agents relay (`relay/main.py`). It uses Python's standard-library `logging` module — no third-party logger (e.g. structlog, loguru, google-cloud-logging) and no structured JSON formatter.

At module import time the process-wide configuration is set once:

```python
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("relay")
```

The named logger instance `log` is then used for all output; no other file in the repo imports or configures `logging`.

## Key files and packages

- `relay/main.py` — sole place where logging is initialized and invoked.
- `prompts/_shared.md` — instructs agent scripts to emit decisions via `journal.py decision`; this is an application-level audit log, not a logging-framework call.

## Architecture and conventions

- **Single root logger**: `basicConfig` configures the root logger at `INFO`. The module-scoped `log = logging.getLogger("relay")` gives a single named logger used throughout the Flask app.
- **Levels observed**:
  - `log.error(...)` — external API failures (Telegram `sendMessage`, Qoder HTTP errors).
  - `log.warning(...)` — non-fatal upstream failures (Qoder send returning non-200).
  - `log.exception(...)` — unexpected exceptions inside request handlers ("Qoder unreachable", "Failed handling idle webhook"), which automatically include the traceback.
- **Message format**: positional `%s` interpolation with message text followed by status codes and truncated response bodies (`r.text[:300]`). No structured fields, no JSON payloads.
- **No custom handler / sink**: because `basicConfig` is called without arguments, output goes to stderr via the default `StreamHandler`. There is no rotation, no file sink, no GCP logging integration, and no log level flag.
- **Level selection is hard-coded**: the threshold is `logging.INFO` at startup; there is no environment variable or CLI option to adjust it.

## Conventions and constraints

Observed conventions (descriptive):

1. All logging in the relay goes through the module-level `log` instance, never directly via `logging.info/warn/error/exception`.
2. Errors that can be recovered from (bad HTTP responses) use `log.error` or `log.warning`; unhandled exceptions caught inside request handlers use `log.exception` so stack traces are emitted.
3. Sensitive data is never logged: request bodies are passed as raw bytes to signature verification, and error messages truncate third-party responses to 300 characters.
4. Agent-side decisions are expected to be recorded via the `journal.py` skill script rather than the Python logger (see `prompts/_shared.md`: "Log every decision with `journal.py decision`. Judges read this log.").

Rules enforced by the implementation:

- Because `basicConfig` is invoked exactly once at module load, any attempt to configure logging again will be ignored (Python stdlib behavior). This means the INFO threshold is effectively immutable at runtime.
- The `relay` logger name is the only one configured; child loggers created elsewhere would inherit the root INFO threshold but have no handlers unless they propagate up to the root.