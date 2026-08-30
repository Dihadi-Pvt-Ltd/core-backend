# Plan 01 — production-grade logging

**Date:** 30 August 2026
**Area:** backend / observability
**Status:** in progress
**Precedes:** [`02-phone-otp-auth.md`](02-phone-otp-auth.md)
**Context:** [`auth-rollout-overview.md`](auth-rollout-overview.md)

> No code in this document. It describes what to build, in what order, and how to
> know each phase is done.

---

## 1. Objective

A logging setup that is safe and useful in production:

- **Structured.** Every log line is a JSON object in `staging`/`production` with
  stable field names; developer-friendly coloured console output in
  `development`; near-silent and capturable in `test`.
- **Correlated.** Every line emitted while handling a request carries a
  `request_id`. Downstream, once auth exists, lines also carry `user_id`.
- **Safe.** OTP codes, full phone numbers, tokens, and auth headers are
  redacted by the pipeline, not by the discipline of each `log.info` call.
- **Complete.** Uvicorn's own logs (startup, access, errors) flow through the
  same pipeline and format — no second, differently-shaped log stream.
- **Cheap.** Logging never blocks the event loop meaningfully and never raises
  into request handling.
- **Controllable.** Level and format are driven by settings per environment, not
  hard-coded.

### Non-goals

Log shipping/aggregation, retention, dashboards, alerting, metrics, distributed
tracing / OpenTelemetry. Output is stdout; the platform takes it from there. The
structure chosen here is what makes those additive later.

---

## 2. Key decisions

### 2.1 Library — `structlog` over stdlib-only

**Decision:** use `structlog` on top of the stdlib `logging` backend.

- `structlog` gives a processor pipeline — the natural place to inject
  `request_id`, redact PII, add timestamps, and switch renderer by environment.
- Routing it *through* stdlib `logging` (via `structlog.stdlib` +
  `ProcessorFormatter`) means Uvicorn / SQLAlchemy / Alembic loggers share the
  same final formatting and handler. One stream, one shape.
- Bound loggers (`log = log.bind(phone_suffix="7788")`) keep call sites clean.

**Rejected:** stdlib `logging` + `python-json-logger` only. Works, but
per-request context means `logging.Filter` gymnastics with `contextvars`, and
redaction ends up as fragile string scrubbing in a `Formatter`. Kept documented
as the fallback if we later want to drop the dependency.

### 2.2 Request ID — `asgi-correlation-id`

**Decision:** use `asgi-correlation-id` for the request-ID context var + ASGI
middleware; generate a UUID4 per request; echo it back on the response.

**Inbound `X-Request-ID` is not trusted.** There is no gateway or load balancer
in front of the app today, so a caller-supplied `X-Request-ID` could be
attacker-controlled and used to poison log searches or forge correlation. The
middleware is configured with a validator that rejects all inbound values
(`CorrelationIdMiddleware(validator=lambda _: False)`), forcing a fresh UUID4
every time. Revisit this the moment a trusted proxy is put in front — at that
point accepting the upstream ID lets a request be traced across the boundary.

**Rejected / fallback:** a ~40-line hand-rolled `contextvars` + `BaseHTTPMiddleware`
implementation. Trivial to switch to; the dependency just saves the boilerplate
and the header-handling edge cases.

### 2.3 Output & format matrix

| `APP_ENV` | Renderer | Level (default) | Notes |
| --- | --- | --- | --- |
| `development` | `structlog.dev.ConsoleRenderer` (colour) | `DEBUG` | human-readable; codes shown **only** as an explicit dev affordance in Plan 02, never by the logger |
| `test` | key-value to stderr, `WARNING` | `WARNING` | quiet by default; tests opt in via `caplog` / a fixture |
| `staging` | JSON | `INFO` | |
| `production` | JSON | `INFO` | `DEBUG` togglable via `LOG_LEVEL` for incident debugging |

Timestamps: ISO-8601 UTC (`structlog.processors.TimeStamper(fmt="iso", utc=True)`).

### 2.4 Standard fields on every line

`timestamp`, `level`, `logger`, `event`, `request_id` (when in a request),
`app_env`. Request-scoped middleware adds `http.method`, `http.path`,
`http.status`, `http.duration_ms`, `client.ip` on the access line. Auth code
(Plan 02) adds `user_id` and `phone_suffix` where relevant.

### 2.5 Redaction is pipeline-enforced

A `redact_processor` runs late in the chain and:

- drops or masks keys named in a denylist: `code`, `otp`, `otp_code`,
  `password`, `token`, `access_token`, `refresh_token`, `authorization`,
  `secret`, `pepper`.
- masks anything that looks like a phone number (E.164-ish `+?\d{10,15}`) to a
  suffix form (`•••••7788`) wherever it appears in a value.
- is covered by a dedicated test (Phase 4) that fails the build if a code or full
  phone escapes.

The rule for engineers, documented in Phase 7: **never put a raw code, token, or
full phone in an event or its kwargs.** The processor is the safety net, not the
primary control.

### 2.6 `create_app()` factory

Logging must be configured exactly once, before the first log line, and before
Uvicorn attaches its own handlers. `backend/main.py` moves from a module-level
`app = FastAPI(...)` to a `create_app()` factory (already referenced in
`docs/architecture.md`) that:

1. calls `configure_logging(settings)` first,
2. constructs `FastAPI(...)`,
3. installs middleware (correlation ID, request/access logging),
4. installs exception handlers,
5. includes routers,
6. returns the app.

A module-level `app = create_app()` stays for `uvicorn backend.main:app`. This is
the only change to existing behaviour in this plan and it is intentionally made
in Phase 1.

---

## 3. Target shape

```
src/backend/core/
  logging.py     # configure_logging(settings); processor chain; get_logger()
  middleware.py  # RequestContextMiddleware (timing + access log + user_id bind)
  errors.py      # exception handlers -> structured error logs + clean responses
src/backend/main.py   # create_app() factory wiring the above
```

`backend/core/config.py` gains: `log_level`, `log_format` (`auto` | `json` |
`console`), `log_request_body` (default `False`), `service_name`.

`.env.example` gains the same keys, commented with defaults.

---

## 4. Phases

Each phase is one PR, leaves `main` green, and is independently revertible.

### Phase 0 — Decisions recorded · ~0.5 day

**Do:** land this document (or an ADR distilled from §2) as `accepted`. Confirm
the two dependencies (`structlog`, `asgi-correlation-id`) with the team. Decide
whether inbound `X-Request-ID` is trusted (yes if there is always a gateway in
front; otherwise generate our own and ignore inbound).

**Acceptance:**
- [ ] §2 decisions have a sign-off (PR review approval is enough).
- [ ] Dependency additions agreed.

**Tests:** none (docs only).

---

### Phase 1 — Core logging config + `create_app()` · ~1.5 days

**Do:**
- Add `structlog` to `pyproject.toml` (`uv add structlog`).
- `backend/core/logging.py`: `configure_logging(settings)` building the
  processor chain — merge context vars → add log level → add logger name → ISO
  UTC timestamp → (renderer by `settings`). Route through `structlog.stdlib`
  so stdlib loggers share the formatter. Expose `get_logger(name)`.
- Idempotency guard so repeated calls (tests, `--reload`) don't stack handlers.
- `backend/main.py`: introduce `create_app()`; call `configure_logging` first;
  keep `app = create_app()` at module scope.
- Emit one structured `app.startup` line with `app_env`, `service_name`,
  version.

**Acceptance:**
- [ ] `make dev` prints a coloured, structured startup line.
- [ ] `APP_ENV=production make run` prints JSON.
- [ ] `/health` still returns `{"status":"ok","env":...}` (existing test passes
      unchanged).
- [ ] Calling `configure_logging` twice does not duplicate output.

**Tests:** `tests/core/test_logging.py` — configure with a captured stream,
assert (a) JSON parses and has `timestamp`/`level`/`event` when format is
`json`, (b) console renderer used when `development`, (c) idempotency.

---

### Phase 2 — Request context middleware · ~1 day

**Do:**
- Add `asgi-correlation-id`; install its middleware in `create_app()`.
- Add a context-var merge processor so `request_id` lands on every in-request
  line automatically.
- `backend/core/middleware.py`: `RequestContextMiddleware` that times the
  request and emits **one** `http.access` line on completion with
  `http.method`, `http.path` (route template, not raw path with IDs),
  `http.status`, `http.duration_ms`, `client.ip`. Never logs the body.
- Echo `X-Request-ID` on every response.

**Acceptance:**
- [ ] Two concurrent requests get distinct `request_id`s; no bleed (test with
      an `asyncio.gather` of a slow and a fast route).
- [ ] Response carries `X-Request-ID`.
- [ ] Exactly one access line per request; a handler that logs mid-request
      produces lines sharing that request's ID.

**Tests:** `tests/core/test_request_context.py` using `httpx.ASGITransport` /
`TestClient` + a log-capture fixture.

---

### Phase 3 — Uvicorn / access-log unification · ~0.5 day

**Do:**
- Provide a logging dict-config (or `structlog` `ProcessorFormatter` handler
  wiring) that Uvicorn uses: `uvicorn`, `uvicorn.error` → our handler;
  `uvicorn.access` → **disabled** (our middleware owns the access line).
- Silence / raise levels on noisy third parties (`sqlalchemy.engine` at
  `WARNING` unless `LOG_LEVEL=DEBUG`).
- Document running under Uvicorn with `--no-access-log` and/or
  `--log-config`, and how a future Gunicorn/Uvicorn-worker setup inherits it.

**Acceptance:**
- [ ] Uvicorn startup/error lines come out in the same format as app lines.
- [ ] No duplicate access logging (Uvicorn's default access line is gone).
- [ ] SQLAlchemy engine chatter is not at `INFO` in production.

**Tests:** a small test asserting `uvicorn.access` logger is disabled after
`configure_logging`, and that the `uvicorn.error` logger has our handler.

---

### Phase 4 — Redaction + PII policy · ~1 day · **gates Plan 02 / P4**

**Do:**
- `redact_processor` in the chain (see §2.5): key denylist + phone-pattern
  masking on values (recurse into dicts/lists).
- A `bind_phone(logger, phone)` helper that binds only `phone_suffix` (last 4),
  so auth code has a blessed way to reference a phone.
- Short "Logging & PII" section drafted for `docs/architecture.md` (lands with
  Plan 02 / P10 alongside the auth docs, or here — reviewer's call).

**Acceptance:**
- [ ] Given an event with `code="123456"`, `phone="+919876543210"`,
      `authorization="Bearer x"`, the rendered line contains none of those
      values and shows `•••••3210`-style masking.
- [ ] Nested structures (`{"user": {"phone": ...}}`) are also masked.
- [ ] The test is wired into `make check` so a regression fails CI.

**Tests:** `tests/core/test_redaction.py` — table of inputs → assert
forbidden substrings absent from output; property-style check that a random
6-digit string bound as `code` never survives.

---

### Phase 5 — Exception handling · ~1 day

**Do:**
- `backend/core/errors.py`: handlers for (a) `RequestValidationError` →
  `422` + `warning` log, (b) a project `AppError` base (define it here for both
  plans) → mapped status + `warning`/`info`, (c) catch-all `Exception` →
  `500` + `error` log **with traceback**, response body carries only
  `request_id` and a generic message.
- Ensure the catch-all logs before returning and never leaks internals in the
  body.
- Register handlers in `create_app()`.

**Acceptance:**
- [ ] An unhandled error in a route yields a `500` whose body is
      `{"detail": "...", "request_id": "..."}` and a single `error` log line
      with `exc_info`.
- [ ] A raised `AppError("...", status=409)` yields `409` and a `warning` line,
      no traceback.
- [ ] Validation errors log at `warning`, not `error`.

**Tests:** `tests/core/test_errors.py` with throwaway routes mounted on a test
app.

---

### Phase 6 — Env-driven config + level control · ~0.5 day

**Do:**
- Wire `log_level`, `log_format`, `service_name`, `log_request_body` from
  `backend/core/config.py` into `configure_logging`.
- `log_format="auto"` resolves to `console` for `development`, `json`
  otherwise.
- `LOG_LEVEL` env override honoured at process start (no hot reload needed).
- Update `.env.example`.

**Acceptance:**
- [ ] `LOG_LEVEL=DEBUG APP_ENV=production make run` emits JSON at `DEBUG`.
- [ ] `LOG_FORMAT=console APP_ENV=production` forces console rendering.
- [ ] Defaults match the §2.3 matrix.

**Tests:** extend `tests/core/test_logging.py` with a parametrised
env-matrix case; extend `tests/test_config.py` for the new fields' defaults.

---

### Phase 7 — Docs, CI, developer guidance · ~0.5 day

**Do:**
- `docs/architecture.md`: add `core/logging.py`, `core/middleware.py`,
  `core/errors.py` to the "Shared infrastructure" table; add a short
  "Logging" subsection — how to get a logger, the standard fields, the
  **never-log** list, how to test with the capture fixture.
- `docs/getting-started.md`: one line on what the logs look like and the
  `LOG_LEVEL` / `LOG_FORMAT` knobs.
- Add a `tests/conftest.py` (or `tests/core/conftest.py`) `caplog`-style
  fixture that captures structured events as dicts for assertions.
- Confirm CI needs no changes (stdout only); note that the redaction test is
  part of `make check`.

**Acceptance:**
- [ ] A new contributor can find "how do I log something" in `architecture.md`
      in under a minute.
- [ ] `make check` runs the logging + redaction + errors tests.
- [ ] `docs/README.md` / `docs/plans/README.md` updated if statuses changed.

**Tests:** the shared fixture is itself exercised by the Phase 2/4/5 tests.

---

## 5. Rollout / rollback

- Each phase is a revertible PR. Reverting Phase 1 also reverts the
  `create_app()` change — acceptable while auth work has not started; once Plan
  02 depends on the factory, prefer fixing forward.
- No data migrations, no infra changes, no config required to deploy (defaults
  are safe). Setting `LOG_LEVEL` / `LOG_FORMAT` in the deploy environment is
  optional polish.

## 6. Risks

| Risk | Mitigation |
| --- | --- |
| Double-logging access lines (Uvicorn + middleware) | Phase 3 explicitly disables `uvicorn.access`; test asserts it. |
| Redaction misses a field name a dev invents later | Value-level phone/JWT pattern masking as a second layer; denylist is easy to extend; test is in `make check`. |
| `structlog` + stdlib wiring is fiddly | Isolated in `core/logging.py` with tests; fallback (stdlib + `python-json-logger`) documented in §2.1. |
| Perf: JSON rendering on hot path | Rendering is cheap vs. I/O; stdout is line-buffered; revisit with an async handler only if profiling shows a problem. |
| `contextvars` not propagating into `run_in_threadpool` | Covered by the concurrency test in Phase 2; `structlog.contextvars` handles async correctly. |

## 7. Estimate

~6–7 working days total, landing as 8 PRs (P0–P7). P0–P1 unblock everything;
P5–P7 can run in parallel with early Plan 02 phases.
