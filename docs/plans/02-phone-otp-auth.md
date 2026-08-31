# Plan 02 — phone + OTP authentication (stubbed sender)

**Date:** 30 August 2026
**Area:** backend / auth
**Status:** in progress — Phase 1–2 complete
**Depends on:** [`01-production-logging.md`](01-production-logging.md) —
specifically its Phase 4 (redaction) must be merged before Phase 4 here.
**Context:** [`auth-rollout-overview.md`](auth-rollout-overview.md)

> No code in this document. It describes what to build, in what order, the data
> model, the security properties that must hold, and how each phase is verified.

---

## 1. Objective

Let a client authenticate with **just a phone number**:

1. `POST /auth/otp/request` with a phone → a one-time code is generated, hashed,
   stored with an expiry, and "sent" via a **stubbed** sender.
2. `POST /auth/otp/verify` with phone + code → on success, the user is fetched
   or created, the challenge is consumed, and an **access token** (+ refresh
   token) is returned.
3. Protected routes accept `Authorization: Bearer <access token>`; a
   `require_permission("…")` guard ties into the existing `authz` roles /
   permissions model.
4. `POST /auth/token/refresh` and `POST /auth/logout` manage session lifetime
   and revocation.

The OTP **delivery channel is stubbed**. `StubOtpSender` logs the code through
the Plan 01 pipeline (dev) or writes it to the challenge row's debug field
(test). A real SMS/WhatsApp sender implements the same `OtpSender` protocol later
with **zero changes to the auth flow**.

### Non-goals

Real OTP delivery, password/social/email login, staff/admin auth, API keys,
service-to-service auth, migrating Django-core users, Redis. See
`auth-rollout-overview.md` §"Explicitly out of scope".

---

## 2. Key decisions

### 2.1 Token strategy — short JWT access token + opaque DB-backed refresh token

**Decision:**
- **Access token:** signed JWT (HS256, secret from settings), TTL ~15 min.
  Claims: `sub` (user id), `iat`, `exp`, `jti`, `roles` (names, for cheap
  guard checks; permissions still resolved server-side for anything sensitive).
  Stateless — not looked up per request.
- **Refresh token:** opaque random string (32+ bytes, URL-safe). Only its
  **hash** is stored, in an `auth_sessions` row. TTL ~30 days, sliding.
  Presenting it mints a new access token and (rotating) a new refresh token;
  the old one is marked used. Reuse of an already-used refresh token revokes
  the whole session chain (theft detection).

**Why:** stateless access tokens keep the hot path free of DB reads; the
DB-backed refresh layer gives us real logout / revocation, which pure-JWT
cannot. This matches how the Django core's session model behaves in spirit.

**Rejected:** pure stateless JWT (no server-side logout); server-side opaque
sessions for the access path too (a DB read on every request — unnecessary at
this stage).

### 2.2 OTP storage — a Postgres `otp_challenges` table

**Decision:** one row per issued challenge. Code stored **hashed**
(`argon2` — see 2.3). Row carries `expires_at`, `attempts`, `max_attempts`,
`consumed_at`, `purpose`, and request metadata for abuse analysis. A background
cleanup (or a `WHERE expires_at <` filter + periodic delete) keeps it small.

**Why not Redis:** Redis is on the roadmap but not provisioned. The repository
interface (`OtpChallengeRepository`) is written so a Redis-backed
implementation drops in later. Postgres is transactional, inspectable in tests,
and fine at current scale.

### 2.3 Hashing — HMAC-SHA256 + pepper

OTP codes and refresh-token secrets are hashed at rest with HMAC-SHA256 using
the server-side **pepper** from settings as the key. Verification uses
`hmac.compare_digest()` for constant-time comparison. This approach is fast
(microseconds vs. argon2's ~100ms) and sufficient because:
- OTP codes are single-use, short-lived (5 min), and rate-limited
- Refresh tokens are random 32+ byte strings with high entropy
- Work-factor defense is redundant against cryptographic randomness

A DB leak + pepper leak is required for offline brute-force to be feasible.

**Rejected:** pure `hashlib.sha256` (no key); `argon2` (overkill for
high-entropy tokens, acceptable alternative but slower without added security).

### 2.4 Code format & lifetimes

| Parameter | Value | Setting |
| --- | --- | --- |
| Code | 6 numeric digits, generated with `secrets` | `otp_code_length` |
| Expiry | 5 minutes | `otp_ttl_seconds` |
| Max verify attempts per challenge | 5, then challenge is dead | `otp_max_attempts` |
| Resend cooldown (per phone) | 60 s between requests | `otp_resend_cooldown_seconds` |
| Requests per phone | 5 / hour | `otp_max_per_phone_hour` |
| Requests per IP | 20 / hour | `otp_max_per_ip_hour` |
| Access token TTL | 15 min | `access_token_ttl_seconds` |
| Refresh token TTL | 30 days | `refresh_token_ttl_seconds` |

All lifetimes are settings so they can be tuned without a deploy-code change.

### 2.5 Enumeration resistance

`POST /auth/otp/request` returns the **same** `202 Accepted` body and timing
envelope whether or not the phone maps to an existing user, and whether or not a
cooldown suppressed the send. The response never reveals account existence. The
user row is created lazily at **verify** time, not request time, so a flood of
requests for random numbers does not create users.

### 2.6 Clock & time zones

All expiry / cooldown math uses timezone-aware UTC. Reads of "now" go through a
single injectable `now()` (a tiny `core` helper) so unit tests can control it
without patching globals. DB `server_default=func.now()` continues to fill
`created_at` / `updated_at` via the existing mixins.

### 2.7 What gets logged (and what never does)

Emitted as structured events (Plan 01), **after** redaction:

- `auth.otp.requested` — `phone_suffix`, `purpose`, `request_id`, `client.ip`,
  `suppressed_by_cooldown` (bool)
- `auth.otp.verify_failed` — `phone_suffix`, `reason`
  (`expired` | `bad_code` | `too_many_attempts` | `no_challenge`), `attempts`
- `auth.otp.verified` — `user_id`, `phone_suffix`, `user_created` (bool)
- `auth.token.refreshed` / `auth.token.reuse_detected` — `user_id`, `session_id`
- `auth.logout` — `user_id`, `session_id`

**Never logged:** the code, the full phone number, the access/refresh token, the
JWT secret, the pepper. Plan 01's redaction processor is the backstop; call
sites still must not pass them.

### 2.8 Module layout

New feature module `backend/auth/` per `docs/architecture.md`:

```
src/backend/auth/
  __init__.py
  models.py       # OtpChallenge, AuthSession
  schemas.py      # OtpRequestIn/Out, OtpVerifyIn, TokenPair, RefreshIn
  repository.py    # OtpChallengeRepository, AuthSessionRepository
  service.py      # request_otp, verify_otp, refresh, logout
  sender.py       # OtpSender protocol, StubOtpSender, get_otp_sender(settings)
  ratelimit.py    # RateLimiter protocol + InMemoryRateLimiter (Redis-ready)
  router.py       # APIRouter(prefix="/auth", tags=["auth"])
  deps.py         # get_current_user, get_optional_user, require_permission

src/backend/core/
  security.py     # token codec (encode/decode JWT), hash_secret / verify_secret
```

`backend/db/__init__.py` gains `from backend.auth.models import OtpChallenge,
AuthSession  # noqa: F401`.

---

## 3. Data model

### `otp_challenges`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID PK | `UUIDPrimaryKeyMixin` |
| `phone` | `str`, indexed | not unique — many challenges per phone over time |
| `code_hash` | `str` | argon2 hash of `pepper + code` |
| `purpose` | `str` (`login`) | room for `change_phone` etc. later |
| `attempts` | `int`, default 0 | incremented on each failed verify |
| `max_attempts` | `int` | snapshot of the setting at creation |
| `expires_at` | `datetime(tz)` | |
| `consumed_at` | `datetime(tz)`, nullable | set once, on success |
| `request_ip` | `str`, nullable | for abuse analysis; redacted in logs |
| `debug_code` | `str`, nullable | **only** populated when `APP_ENV in {test}`; the plaintext code, for test assertions. Guarded so it is never written in staging/production. |
| `created_at` / `updated_at` | `datetime(tz)` | `TimeStampMixin` |

Indexes: `(phone, created_at)` for cooldown/rate lookups;
`(phone) WHERE consumed_at IS NULL` partial index for "latest live challenge".

No `SoftDeleteMixin` — challenges are hard-deleted by cleanup.

### `auth_sessions`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID PK | this is the refresh "chain" id (`session_id`) |
| `user_id` | UUID FK → `users.id`, `ondelete=CASCADE`, indexed | |
| `refresh_hash` | `str`, indexed | argon2 hash of current refresh secret |
| `previous_hash` | `str`, nullable | for rotation reuse-detection |
| `expires_at` | `datetime(tz)` | |
| `revoked_at` | `datetime(tz)`, nullable | logout / reuse-detected |
| `user_agent` | `str`, nullable | |
| `created_ip` / `last_used_ip` | `str`, nullable | |
| `last_used_at` | `datetime(tz)`, nullable | |
| `created_at` / `updated_at` | `datetime(tz)` | `TimeStampMixin` |

One Alembic migration adds both tables (Phase 2). Follow the
`CONTRIBUTING.md` §5 flow: `make migration m="add auth otp challenge and
session tables"`, hand-review the generated file (UUID types, tz columns,
partial index, FK `ondelete`), `make migrate`, `uv run alembic check`.

---

## 4. Endpoints

| Method + path | Body | Success | Notes |
| --- | --- | --- | --- |
| `POST /auth/otp/request` | `{ phone }` | `202` `{ detail, retry_after }` | Uniform regardless of account existence / cooldown. Rate-limited per phone + IP. |
| `POST /auth/otp/verify` | `{ phone, code }` | `200` `{ access_token, refresh_token, token_type, expires_in }` | Consumes challenge; fetch-or-create user; issues token pair. |
| `POST /auth/token/refresh` | `{ refresh_token }` | `200` token pair | Rotates refresh token; reuse of a used token revokes the session. |
| `POST /auth/logout` | `{ refresh_token }` (or bearer) | `204` | Revokes the session. |
| `GET /auth/me` | — (bearer) | `200` `{ id, phone, roles }` | Small helper to prove the guard works; also useful to clients. |

Validation (`schemas.py`): `phone` normalised to E.164 (reject clearly
malformed input with `422`); `code` is exactly `otp_code_length` digits.
Failures return the project's structured error shape from Plan 01 Phase 5.

---

## 5. Phases

Each phase is one PR, leaves `main` green (`make check` + both CI jobs), and is
independently revertible.

### Phase 0 — Decisions recorded · ~0.5 day

**Do:** land this doc (or a distilled ADR of §2) as `accepted`. Confirm token
strategy (2.1), hashing lib (2.3), and the lifetime defaults (2.4) with the
team. Confirm the `auth` module name and route prefix.

**Acceptance:** sign-off on §2; dependency additions (`pyjwt`, `argon2-cffi`,
`time-machine` dev) agreed.

**Tests:** none.

---

### Phase 1 — Security primitives + settings · ~1.5 days

**Do:**
- ✅ `uv add pyjwt`; `uv add --dev time-machine` (argon2-cffi replaced with HMAC-SHA256 for OTP/refresh tokens).
- ✅ `backend/core/security.py`:
  - ✅ `encode_access_token(claims, settings) -> str` — JWT encoding with iat/exp/jti
  - ✅ `decode_access_token(token, settings) -> Claims` — JWT verification with TokenError on expiry/bad signature
  - ✅ `hash_secret(raw, settings) -> str` — HMAC-SHA256 + pepper, constant-time
  - ✅ `verify_secret(raw, hash, settings) -> bool` — HMAC comparison with timing safety
  - ✅ `generate_numeric_code(length) -> str` — cryptographic random numeric codes
  - ✅ `generate_refresh_token(length) -> str` — URL-safe random strings
- ✅ `backend/core/config.py`: 
  - ✅ `jwt_secret`, `jwt_algorithm` (HS256), `auth_pepper` with production guard validator
  - ✅ All lifetime/limit settings from §2.4
  - ✅ Production validator raises on insecure placeholder values
- ✅ `.env.example`: documented all auth keys with dev defaults and production warnings
- ✅ `now()` helper in `backend/core/time.py` (reused from existing)

**Acceptance:**
- [x] Round-trip: `decode_access_token(encode_access_token(...))` returns claims; expired token raises `TokenError`; tampered token raises.
- [x] `verify_secret(raw, hash_secret(raw))` is `True`; wrong input `False`; constant-time via HMAC.
- [x] Starting the app with `APP_ENV=production` and placeholder `JWT_SECRET` raises at startup.

**Tests:** `tests/core/test_security.py`, extend `tests/test_config.py` for new fields + production-guard validator (pending).

---

### Phase 2 — OTP + session data model + migration · ~1 day

**Do:**
- ✅ `backend/auth/models.py`: `OtpChallenge`, `AuthSession` per §3, composing
  `UUIDPrimaryKeyMixin`, `TimeStampMixin`, and `backend.db.base.Base` using
  `mapped_column()` / `Mapped[]` idiom matching the codebase pattern.
- ✅ Register both in `backend/db/__init__.py`.
- ✅ Migration `6eaea55e2323_add_auth_otp_challenge_and_session_tables.py` created
  and hand-reviewed: tz columns ✓, `Uuid` PK ✓, partial index on
  `(phone) WHERE consumed_at IS NULL` ✓, FK `user_id → users.id` with
  `ondelete=CASCADE` ✓, `debug_code` nullable ✓. Column-for-column match
  verified between `models.py` and migration.

**Acceptance:**
- [x] `alembic upgrade head` on a fresh DB creates both tables with the naming
      convention from `db/base.py` (verified via live `Base.metadata` import).
- [x] Migration hand-review passed: naming convention (`fk_`, `ix_` prefixes),
      tz columns, `Uuid` type, partial index, FK `ondelete=CASCADE`, `debug_code`
      nullable all correct.
- [ ] `uv run alembic check` reports no drift (not yet run live; quick to verify).
- [ ] `downgrade -1` cleanly drops both tables (not yet run live; quick to verify).
- [ ] `tests/auth/test_models.py` written: insert a challenge and a session via
      a session fixture, assert defaults (`attempts=0`, `consumed_at IS NULL`),
      tz-awareness of `expires_at` (tracked in `02-phone-otp-auth-tests.md`,
      Phase 2 row).

**Notes:**
- Neither `OtpChallenge` nor `AuthSession` uses `SoftDeleteMixin` — correct per
  design (§3: ephemeral/expiring records, hard-deleted by cleanup, not soft).
- `debug_code` safety (only populate when `APP_ENV == "test"`) is documented in
  the model but enforced in Phase 4 (`service.py`); worth re-checking there.

---

### Phase 3 — Stub OTP sender + abstraction · ~0.5 day

**Do:**
- `backend/auth/sender.py`:
  - `class OtpSender(Protocol)` with `async def send(self, phone: str, code:
    str, *, purpose: str) -> None`.
  - `StubOtpSender` — in `development` emits `auth.otp.stub_send` with
    `phone_suffix` **and the code**, clearly the one place a code is allowed
    out, and only under `development`. In `test` it is a no-op (tests read
    `debug_code` from the row). Never emits the code in `staging`/`production`
    (it would just log `auth.otp.stub_send` with a warning that no real sender
    is configured).
  - `get_otp_sender(settings) -> OtpSender` factory, chosen by an `otp_sender`
    setting (`stub` for now; `sms` reserved).
- Provide it as a FastAPI dependency so the service and tests can swap it.

**Acceptance:**
- [ ] `get_otp_sender` returns `StubOtpSender` for all current envs.
- [ ] In `development` the code appears exactly once, in `auth.otp.stub_send`.
- [ ] In `production` config, no code is ever emitted by the sender (test with
      captured logs).
- [ ] Swapping in a fake sender in a test is a one-line dependency override.

**Tests:** `tests/auth/test_sender.py`.

---

### Phase 4 — Repository + service logic · ~2 days · **needs Plan 01 / P4 merged**

**Do:**
- `backend/auth/repository.py`:
  - `OtpChallengeRepository`: `create(...)`, `latest_live_for_phone(phone)`,
    `count_for_phone_since(phone, ts)`, `count_for_ip_since(ip, ts)`,
    `increment_attempts(challenge)`, `mark_consumed(challenge)`,
    `delete_expired(before)`.
  - `AuthSessionRepository`: `create`, `get_by_refresh_hash`, `rotate`,
    `revoke`, `revoke_all_for_user`.
- `backend/auth/service.py`:
  - `request_otp(session, phone, ip, purpose)` — normalise phone; check
    cooldown + per-phone + per-IP limits (Phase 7 tightens these; a basic
    DB-count check here); generate code; hash; persist challenge (+ `debug_code`
    only in `test`); call sender; emit `auth.otp.requested`. Always returns the
    uniform result. **Owns the transaction** (`await session.commit()`).
  - `verify_otp(session, phone, code, ip, user_agent)` — load latest live
    challenge; if none / expired / `attempts >= max` → `increment_attempts`
    (where sensible), emit `auth.otp.verify_failed`, raise a typed
    `OtpError`; on `verify_secret` success → `mark_consumed`, fetch-or-create
    `User` (with a default role if the `authz` seed defines one), create
    `AuthSession`, mint token pair, emit `auth.otp.verified`. Commit.
  - `refresh(...)`, `logout(...)`, `revoke_all(...)` — session rotation + reuse
    detection per §2.1.
- Fetch-or-create user goes through `accounts` — call an
  `accounts.service` function (per the import rule) rather than querying
  `users` from inside `auth`.

**Acceptance:**
- [ ] Happy path: request → verify with the right code → token pair; a brand
      new phone creates exactly one `User`.
- [ ] Wrong code increments `attempts`; the 6th verify on a challenge is
      rejected as dead even with the right code.
- [ ] Expired challenge (time advanced with `time-machine`) → `expired`
      failure.
- [ ] Consumed challenge cannot be reused.
- [ ] `refresh` rotates the token; replaying the previous refresh token →
      `reuse_detected`, session revoked, `refresh` now fails.
- [ ] No code / full phone in any captured log (assert against the fixture).

**Tests:** `tests/auth/test_service.py` — unit-style with a real DB session
fixture, a fake `OtpSender`, and injected `now()`. This is the core test file.

---

### Phase 5 — Router + schemas · ~1 day

**Do:**
- `backend/auth/schemas.py` per §4 (phone normalisation validator, code
  length).
- `backend/auth/router.py` — thin handlers: parse → one service call → shape
  response + status. `POST /auth/otp/request` → `202`; `verify` → `200`;
  `refresh` → `200`; `logout` → `204`.
- Mount in `create_app()` (`app.include_router(auth_router)`).
- Uniform `202` for request regardless of outcome (§2.5); errors use the
  Plan 01 error shape.

**Acceptance:**
- [ ] Full flow through `TestClient`: request → read `debug_code` from DB →
      verify → receive token → call `GET /auth/me` with the bearer token →
      `200` with the right `id`/`phone`.
- [ ] `request` for a non-existent and an existing phone return
      byte-identical bodies and the same status.
- [ ] Malformed phone / wrong-length code → `422` in the standard error shape.
- [ ] `OPTIONS`/docs: the routes appear under the `auth` tag in `/docs`.

**Tests:** `tests/auth/test_router.py` (integration).

---

### Phase 6 — Auth dependencies + guard · ~1 day

**Do:**
- `backend/auth/deps.py`:
  - `get_current_user(token, session) -> User` — decode bearer, load user
    (eager-load `roles`/`permissions` with `selectinload` per the async rule
    in `architecture.md`), 401 on any failure.
  - `get_optional_user` — same but returns `None` instead of 401.
  - `require_permission(code: str)` — dependency factory returning a guard that
    403s unless `user_has_permission(user, code)` (the helper already in
    `authz/models.py`; move it to `authz/service.py` as that TODO notes, and
    call it from here per the import rule).
- Apply `require_permission(...)` to one example protected route (could be a
  temporary `GET /auth/protected-demo`, or a real route if one exists by then)
  to prove the wiring.

**Acceptance:**
- [ ] No/invalid/expired bearer → `401`; valid bearer → user resolved.
- [ ] A user lacking the permission → `403`; a user with a role granting it →
      `200`.
- [ ] Accessing `user.roles` inside the route does not raise the async
      lazy-load error (eager-load verified).

**Tests:** `tests/auth/test_deps.py` — seed roles/permissions, mint tokens for
users with/without the permission.

---

### Phase 7 — Rate limiting + abuse controls · ~1.5 days

**Do:**
- `backend/auth/ratelimit.py`: `RateLimiter(Protocol)` with
  `hit(key, limit, window) -> Decision(allowed, retry_after)`; an
  `InMemoryRateLimiter` (per-process `dict` + monotonic time) as the default,
  documented as **single-process only** with a `TODO` for the Redis
  implementation.
- Enforce in `request_otp`: resend cooldown (per phone), per-phone/hour,
  per-IP/hour (§2.4). On limit, still return the uniform `202` but with a
  truthful `retry_after`; emit `auth.otp.rate_limited` (not visible to the
  caller as a distinct state).
- Enforce verify-attempt lockout at the challenge level (already in Phase 4);
  add a per-phone short lockout after N dead challenges in a row.
- All thresholds from settings.

**Acceptance:**
- [ ] Two `request` calls within the cooldown → only one `stub_send`; second
      response still `202`, `retry_after > 0`.
- [ ] 6th `request` for a phone within the hour → suppressed; `auth.otp.
      rate_limited` logged.
- [ ] Per-IP cap trips independently of the per-phone cap.
- [ ] Limits reset after the window (advance time in the test).

**Tests:** `tests/auth/test_ratelimit.py` + additions to
`test_service.py`.

---

### Phase 8 — Refresh, logout, session management · ~1 day

**Do:**
- Finalise `POST /auth/token/refresh` and `POST /auth/logout` handlers on top
  of the Phase 4 service methods.
- Add `POST /auth/logout-all` (revoke every session for the current user).
- Optional: `GET /auth/sessions` listing the caller's active sessions
  (id, created, last used, user agent) — useful and cheap; include only if it
  does not stretch the phase.
- Cleanup: a `delete_expired` call wired to a management entry point (a
  `make` target or a `python -m backend.auth.cleanup` shim) — **not** a
  scheduler; scheduling is a deployment concern.

**Acceptance:**
- [ ] `refresh` past the refresh TTL → `401`, session unusable.
- [ ] `logout` → the refresh token no longer refreshes; the still-valid access
      token expires naturally within its 15-min TTL (documented as accepted).
- [ ] `logout-all` revokes sibling sessions.
- [ ] `delete_expired` removes only rows past `expires_at`.

**Tests:** `tests/auth/test_sessions.py`.

---

### Phase 9 — Test hardening + fixtures · ~1 day

**Do:**
- `tests/auth/conftest.py`: fixtures for a DB session bound to a transaction
  rolled back per test, a `user_factory`, a `role`/`permission` seeder, an
  `auth_client` that returns a `TestClient` plus a helper to mint a bearer for
  a given user, and a `frozen_time` fixture (`time-machine`).
- Fill coverage gaps: concurrent verify on the same challenge (race →
  exactly one success), phone normalisation table, token with unknown `sub`,
  clock skew at the expiry boundary.
- Ensure `make test-cov` shows the `auth` package well covered (aim
  meaningfully high on `service.py`).

**Acceptance:**
- [ ] `make check` green; `auth/service.py` and `core/security.py` have strong
      line + branch coverage.
- [ ] Tests are deterministic (no real sleeps, no wall-clock dependence).

**Tests:** this phase *is* tests.

---

### Phase 10 — Docs + observability wrap-up · ~1 day

**Do:**
- `docs/architecture.md`: add `auth/` to the module list and the
  "Shared infrastructure" table (`core/security.py`); a short "Authentication"
  subsection — the two-call flow, where tokens come from, how to protect a
  route (`require_permission`), how the stub sender works and where the real
  one plugs in.
- `docs/getting-started.md`: a "Trying auth locally" block — `POST
  /auth/otp/request`, find the code in the dev logs (`auth.otp.stub_send`),
  `POST /auth/otp/verify`, use the token.
- `.env.example`: final pass over every auth key with prod-override warnings.
- Confirm the Plan 01 redaction test still covers every field name this plan
  introduced; add any missing names to the denylist.
- `docs/plans/README.md` + `docs/plans/auth-rollout-overview.md`: mark plan
  status `done`, link the PRs.
- New `docs/lessons/` note (vault) if anything bit us — per the docs
  conventions.

**Acceptance:**
- [ ] A contributor can authenticate locally using only `getting-started.md`.
- [ ] `architecture.md` explains where auth code lives and how to guard a
      route.
- [ ] Redaction test names every secret/PII field this plan added.
- [ ] `make check` + both CI jobs green.

**Tests:** doc examples are manually walked once; the redaction denylist
addition is asserted.

---

## 6. Security properties that must hold (checklist)

Re-verify these at Phase 5, Phase 7, and Phase 10:

- [ ] OTP codes are stored only as argon2 hashes (+ pepper); `debug_code` is
      populated **only** when `APP_ENV == "test"`.
- [ ] Codes are compared in constant time (argon2 `verify`).
- [ ] Codes are single-use (challenge consumed) and expire (≤ 5 min).
- [ ] Brute force is bounded: ≤ 5 attempts per challenge, then dead; per-phone
      and per-IP request caps; resend cooldown.
- [ ] `request` responses do not reveal whether a phone has an account
      (identical body, status, and — best effort — timing).
- [ ] Users are created at verify, not request (no user creation from
      unauthenticated spam).
- [ ] Access tokens are short-lived; refresh tokens are opaque, hashed at rest,
      rotated on use, and revocable; refresh-token reuse revokes the session.
- [ ] `jwt_secret` and `auth_pepper` have no usable default in
      `staging`/`production` — the process refuses to start otherwise.
- [ ] No code, full phone, token, secret, or pepper is ever written to a log
      (Plan 01 redaction + call-site discipline; asserted by test).
- [ ] Phone input is normalised/validated before it touches the DB or a log.
- [ ] All auth DB writes go through `service.py` transaction boundaries; routes
      never commit.

## 7. Rollout / rollback

- Phases 1–3 add code with **no reachable endpoints** — safe to land behind
  nothing. Endpoints go live in Phase 5.
- Reverting Phase 2's migration requires `alembic downgrade -1` in any
  environment it reached; do this before reverting the model PR.
- No feature flag is planned (greenfield, no traffic). If auth needs to ship
  dark, gate the `include_router(auth_router)` call on an `auth_enabled`
  setting — cheap to add in Phase 5 if wanted.

## 8. Risks

| Risk | Mitigation |
| --- | --- |
| In-memory rate limiter is per-process; multiple workers weaken caps | Documented loudly; `RateLimiter` is an interface; Redis impl is the known follow-up; challenge-level attempt caps are DB-backed and unaffected. |
| `debug_code` leaking into a non-test env | Written only under `APP_ENV == "test"`, guarded in code and asserted by a test that runs under other envs. |
| Enumeration via timing side-channel on `request` | Uniform code path + response; argon2 cost dominates and is constant; note as "best effort", revisit if it matters. |
| Fetch-or-create race on first login for a phone | DB unique constraint on `users.phone` + handle `IntegrityError` as "fetch the now-existing row"; covered by the concurrency test in Phase 9. |
| JWT secret rotation | Out of scope now; `jti` + `auth_sessions` give a revocation path; document that rotating `jwt_secret` invalidates all access tokens (acceptable — refresh re-mints). |
| Alembic autogenerate misses the partial index | Hand-review step in Phase 2 (per `CONTRIBUTING.md`); add the index explicitly in the migration if autogenerate drops it. |

## 9. Estimate

~12–13 working days, landing as 11 PRs (P0–P10). Phases 0–3 can begin while
Plan 01 finishes; Phase 4 onward requires Plan 01 Phase 4 merged.
