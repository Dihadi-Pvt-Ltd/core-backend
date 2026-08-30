# Plan — authentication rollout, sequenced

**Date:** 30 August 2026
**Area:** backend / auth + observability
**Status:** proposed
**Owns:** the ordering and shared assumptions of
[`01-production-logging.md`](01-production-logging.md) and
[`02-phone-otp-auth.md`](02-phone-otp-auth.md).

> This document contains **no code**. It is the roadmap that the two detailed
> phase plans hang off. Read this first, then the plan for whichever piece you
> are picking up.

---

## Goal

Ship phone-number + OTP authentication for the FastAPI backend — the same
identity model the Django core uses (phone is the primitive, no passwords) —
**and** stand up production-grade logging first, so that:

1. every authentication event (OTP issued, verified, rejected, rate-limited,
   token minted, session revoked) is observable from the moment the feature
   exists, and
2. the machinery that keeps **phone numbers and OTP codes out of the logs**
   exists *before* the code that handles them.

The OTP delivery channel is **stubbed** for this work. No SMS/WhatsApp provider
is integrated. A `StubOtpSender` records the code through the logging pipeline
(dev) or to a table (test), behind an interface that a real sender drops into
later without touching the auth flow.

---

## Why logging goes first

| If auth ships first | If logging ships first |
| --- | --- |
| The first real logs we write about auth are unstructured `print`/default `logging` lines, retrofitted later. | Auth code emits structured events against a stable logger API from its first commit. |
| PII redaction is added *after* phone numbers and codes have already been logged somewhere — in dev consoles, in CI output, in a teammate's scrollback. | Redaction processors and the "never log a code" rule are enforced and tested before the auth module is created. |
| Request-correlation IDs get bolted on, so early auth failures can't be traced across the request. | Every auth request already carries a request ID and structured context. |
| Two large, entangled PRs. | Logging lands in small PRs with no auth surface area; auth builds on a finished foundation. |

Logging is also the smaller, lower-risk body of work and touches no
security-sensitive surface. It is the natural thing to land first.

---

## Sequence at a glance

```
┌─ Plan 01: production logging ─────────────────────────────┐
│ P0 decisions → P1 core config + app factory              │
│ P2 request context middleware → P3 access-log unification │
│ P4 redaction + PII policy → P5 exception handling         │
│ P6 env config + level control → P7 tests + docs          │
└──────────────────────────────────────────────────────────┘
                          │  (redaction + logger API frozen)
                          ▼
┌─ Plan 02: phone + OTP auth ──────────────────────────────┐
│ P0 decisions → P1 security primitives + settings         │
│ P2 OTP data model + migration → P3 stub sender           │
│ P4 repository + service → P5 router + schemas            │
│ P6 auth deps (get_current_user / require_permission)     │
│ P7 rate limiting + abuse controls → P8 refresh + logout  │
│ P9 tests → P10 docs + auth event logging                 │
└──────────────────────────────────────────────────────────┘
```

The hard dependency is narrow: **Plan 02 may not start Phase 4 (service logic)
until Plan 01 Phase 4 (redaction) is merged**, because that is the first point
where a phone number could reach a log call. Phases 01/P5–P7 and 02/P0–P3 can
overlap if two people are working in parallel.

---

## Shared assumptions

These hold for both plans. If one changes, both plans are revisited.

- **Runtime.** Python 3.14, FastAPI (async), Uvicorn, SQLAlchemy 2.x async +
  Alembic, PostgreSQL 17. `uv` for dependency management.
- **Config.** All new settings are added to `backend/core/config.py`
  (`pydantic-settings`), documented in `.env.example`, and resolved per
  `APP_ENV` (`development` | `staging` | `production` | `test`).
- **App wiring.** `backend/main.py` currently assigns `app = FastAPI(...)` at
  import time. Plan 01 Phase 1 introduces the `create_app()` factory that
  `docs/architecture.md` already refers to; both plans wire their setup through
  it. This is the one structural change to existing code that logging requires,
  and it is deliberately made early.
- **Module layout.** Auth is a new feature module `backend/auth/` following the
  layer-per-file convention in `docs/architecture.md`. Cross-cutting primitives
  (token codec, hashing) live in `backend/core/security.py`. Logging setup lives
  in `backend/core/logging.py`.
- **Transport.** Logs go to **stdout** only (12-factor). Aggregation, shipping,
  and retention are the deployment platform's job and are out of scope here.
- **No new infra service is required to ship.** OTP challenge state and
  rate-limit counters use PostgreSQL initially, behind interfaces that a Redis
  implementation can replace when Redis lands (it is already on the roadmap in
  `README.md`).

---

## New dependencies introduced (across both plans)

Listed here so the total footprint is visible up front. Each is justified in its
plan. **Nothing is added by this document** — the plans add them in the phase
that first needs them.

| Package | Plan / phase | Purpose | Considered instead |
| --- | --- | --- | --- |
| `structlog` | 01 / P1 | structured event logging, processor pipeline, dev vs JSON rendering | stdlib `logging` + `python-json-logger` (kept as fallback option) |
| `asgi-correlation-id` | 01 / P2 | request-ID context var + middleware | hand-rolled `contextvars` middleware (~40 lines; fallback if we want zero deps) |
| `pyjwt` | 02 / P1 | sign/verify access tokens | `python-jose` (heavier, CVE history); `authlib` (larger surface) |
| `argon2-cffi` | 02 / P1 | hash OTP codes and refresh-token secrets at rest | `bcrypt` (fine too); stdlib `hashlib.sha256` + pepper (rejected: no tunable cost) |
| `time-machine` | 02 / P9 (dev) | freeze time in expiry/cooldown tests | `freezegun` (slower); manual clock injection (used anyway for unit tests) |
| `redis` | later | back rate-limit + OTP store at scale | out of scope; interfaces are written to accept it |

---

## Explicitly out of scope

- Real SMS / WhatsApp / Telegram OTP delivery. The sender interface is built;
  no provider is wired.
- Log aggregation, dashboards, alerting, tracing/OpenTelemetry spans, metrics.
  Logging is structured so these are additive later.
- Web/mobile client changes. This is backend-only.
- Social / email / password login. Phone + OTP only.
- Admin/staff auth, impersonation, API keys, service-to-service auth.
- Migrating existing users from the Django core.
- Redis provisioning.

---

## Definition of done for the whole rollout

- [ ] Structured JSON logs in `staging`/`production`, readable console logs in
      `development`, every line carrying a request ID.
- [ ] A test proves an OTP code and a full phone number never appear in emitted
      log output.
- [ ] `POST /auth/otp/request` + `POST /auth/otp/verify` complete a login and
      return a usable access token; unknown phones get a get-or-create user.
- [ ] A protected example route rejects anonymous requests and accepts a valid
      bearer token, with `require_permission` tying into the existing `authz`
      model.
- [ ] Resend cooldown, per-phone and per-IP request caps, and verify-attempt
      lockout are enforced and tested.
- [ ] Refresh + logout (session revocation) work.
- [ ] `docs/getting-started.md`, `docs/architecture.md`, and `.env.example` are
      updated; `make check` and both CI jobs are green.
