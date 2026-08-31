# Test Plan — 02-phone-otp-auth

Tracking tests needed for each phase per the plan's acceptance criteria.

## Phase 1 — Security primitives + settings

**File:** `tests/core/test_security.py` (new)

- [ ] `test_encode_decode_access_token_round_trip` — encode claims → decode → same claims
- [ ] `test_decode_access_token_expired` — token past exp raises TokenError
- [ ] `test_decode_access_token_tampered` — tampered token raises TokenError
- [ ] `test_decode_access_token_missing_required_claims` — token without iat/exp/jti raises
- [ ] `test_hash_secret_produces_consistent_hash` — same raw + pepper = same hash
- [ ] `test_verify_secret_match` — verify_secret(raw, hash_secret(raw)) → True
- [ ] `test_verify_secret_mismatch` — verify_secret(wrong_raw, hash) → False
- [ ] `test_verify_secret_constant_time` — timing does not leak match/mismatch
- [ ] `test_generate_numeric_code_length` — code is exactly otp_code_length digits
- [ ] `test_generate_numeric_code_is_numeric` — all characters are 0-9
- [ ] `test_generate_refresh_token_url_safe` — token is URL-safe base64
- [ ] `test_generate_refresh_token_length` — token length is ~43 chars (32 bytes encoded)

**File:** `tests/test_config.py` (extend)

- [ ] `test_config_has_all_auth_fields` — jwt_secret, jwt_algorithm, auth_pepper, all OTP/token settings
- [ ] `test_config_production_validator_raises_on_insecure_jwt_secret` — APP_ENV=production + placeholder JWT_SECRET → ValueError
- [ ] `test_config_production_validator_raises_on_insecure_auth_pepper` — APP_ENV=production + placeholder auth_pepper → ValueError
- [ ] `test_config_development_validator_allows_placeholders` — APP_ENV=development + placeholders → OK
- [ ] `test_config_test_validator_allows_placeholders` — APP_ENV=test + placeholders → OK
- [ ] `test_config_staging_validator_raises_on_insecure_secrets` — APP_ENV=staging + placeholders → ValueError

---

## Phase 2 — OTP + session data model + migration

**File:** `tests/auth/test_models.py` (new)

- [ ] `test_otp_challenge_defaults` — attempts=0, consumed_at=None, code_hash not null
- [ ] `test_otp_challenge_tz_aware` — expires_at is timezone-aware UTC
- [ ] `test_auth_session_defaults` — revoked_at=None, created_at/updated_at set
- [ ] `test_auth_session_user_fk` — setting user_id creates/references users row
- [ ] `test_migration_creates_otp_challenges_table` — alembic upgrade creates table
- [ ] `test_migration_creates_auth_sessions_table` — alembic upgrade creates table
- [ ] `test_migration_otp_challenges_partial_index` — `(phone) WHERE consumed_at IS NULL` exists
- [ ] `test_migration_auth_sessions_fk_cascade` — delete user → delete sessions
- [ ] `test_migration_downgrade_drops_tables` — alembic downgrade -1 drops both

---

## Phase 3 — Stub OTP sender + abstraction

**File:** `tests/auth/test_sender.py` (new)

- [ ] `test_get_otp_sender_stub` — factory returns StubOtpSender for current envs
- [ ] `test_stub_sender_development_logs_code` — code appears in auth.otp.stub_send (dev only)
- [ ] `test_stub_sender_test_noop` — test env no-ops, code in DB debug_code
- [ ] `test_stub_sender_production_no_code_leaked` — production never emits code
- [ ] `test_stub_sender_protocol_compliance` — send(phone, code, purpose) signature works

---

## Phase 4 — Repository + service logic

**File:** `tests/auth/test_repository.py` (new)

- [ ] `test_otp_challenge_repository_create` — insert challenge, retrieve by phone
- [ ] `test_otp_challenge_repository_latest_live_for_phone` — returns non-consumed only
- [ ] `test_otp_challenge_repository_count_for_phone_since` — counts within time window
- [ ] `test_otp_challenge_repository_count_for_ip_since` — counts by IP within window
- [ ] `test_otp_challenge_repository_increment_attempts` — attempts incremented atomically
- [ ] `test_otp_challenge_repository_mark_consumed` — consumed_at set once
- [ ] `test_otp_challenge_repository_delete_expired` — only rows past expires_at removed
- [ ] `test_auth_session_repository_create` — create session, store refresh_hash
- [ ] `test_auth_session_repository_get_by_refresh_hash` — retrieve by hashed token
- [ ] `test_auth_session_repository_rotate` — new token issued, old marked used
- [ ] `test_auth_session_repository_revoke` — revoked_at set
- [ ] `test_auth_session_repository_revoke_all_for_user` — all user sessions revoked

**File:** `tests/auth/test_service.py` (new, main test file)

- [ ] `test_request_otp_happy_path` — generate code, hash, persist, call sender
- [ ] `test_request_otp_uniform_response` — 202 body identical regardless of account/cooldown
- [ ] `test_request_otp_cooldown_enforced` — second request within window suppressed
- [ ] `test_request_otp_per_phone_rate_limit` — 6th request in hour suppressed
- [ ] `test_request_otp_per_ip_rate_limit` — 21st request by IP in hour suppressed
- [ ] `test_request_otp_emits_auth_event` — auth.otp.requested logged with phone_suffix
- [ ] `test_verify_otp_happy_path` — correct code → token pair, user created/fetched
- [ ] `test_verify_otp_new_user_created_once` — phone creates exactly one User
- [ ] `test_verify_otp_wrong_code_increments_attempts` — attempts++, not marked consumed
- [ ] `test_verify_otp_max_attempts_locks_challenge` — 6th attempt rejected even with right code
- [ ] `test_verify_otp_expired_challenge_fails` — time advanced, expired challenge rejected
- [ ] `test_verify_otp_consumed_challenge_cannot_reuse` — verify twice fails
- [ ] `test_verify_otp_emits_event_on_success` — auth.otp.verified logged
- [ ] `test_verify_otp_emits_event_on_failure` — auth.otp.verify_failed logged with reason
- [ ] `test_refresh_token_rotates` — new token issued, old marked used, session updated
- [ ] `test_refresh_token_reuse_detected_revokes_session` — using old token → reuse_detected, session revoked
- [ ] `test_refresh_token_past_ttl_rejected` — token past refresh_token_ttl_seconds → 401
- [ ] `test_logout_revokes_session` — refresh no longer works after logout
- [ ] `test_no_secrets_in_logs` — code/phone/token never in any captured log (assert vs fixture)
- [ ] `test_phone_normalisation` — various formats normalized to E.164

---

## Phase 5 — Router + schemas

**File:** `tests/auth/test_router.py` (new, integration)

- [ ] `test_otp_request_happy_path` — POST /auth/otp/request → 202
- [ ] `test_otp_request_malformed_phone` — bad phone → 422 structured error
- [ ] `test_otp_request_response_uniform` — different phones/states → same body/status
- [ ] `test_otp_verify_happy_path` — POST /auth/otp/verify with right code → 200 token pair
- [ ] `test_otp_verify_wrong_code` — bad code → 400 structured error
- [ ] `test_otp_verify_malformed_code_length` — code not otp_code_length digits → 422
- [ ] `test_auth_me_with_bearer` — GET /auth/me + bearer token → 200 user data
- [ ] `test_auth_me_no_bearer` — GET /auth/me no token → 401
- [ ] `test_auth_me_expired_token` → 401
- [ ] `test_auth_me_roles_loaded` — user.roles accessible (no lazy-load error)
- [ ] `test_refresh_token_happy_path` → 200 new token pair
- [ ] `test_refresh_token_invalid` → 401
- [ ] `test_logout_happy_path` → 204
- [ ] `test_logout_refresh_token_invalid_after` — used refresh token rejected
- [ ] `test_docs_auth_routes_tagged` — /docs lists auth routes under "auth" tag

---

## Phase 6 — Auth dependencies + guard

**File:** `tests/auth/test_deps.py` (new)

- [ ] `test_get_current_user_valid_token` → user object
- [ ] `test_get_current_user_no_token` → 401
- [ ] `test_get_current_user_expired_token` → 401
- [ ] `test_get_current_user_roles_eager_loaded` — no async lazy-load error
- [ ] `test_get_optional_user_valid_token` → user
- [ ] `test_get_optional_user_no_token` → None
- [ ] `test_require_permission_has_permission` → 200
- [ ] `test_require_permission_lacks_permission` → 403
- [ ] `test_require_permission_unknown_user_code` → 403 safe fallback

---

## Phase 7 — Rate limiting + abuse controls

**File:** `tests/auth/test_ratelimit.py` (new)

- [ ] `test_in_memory_rate_limiter_allow` — under limit → allowed
- [ ] `test_in_memory_rate_limiter_deny_and_retry_after` — over limit → denied, retry_after > 0
- [ ] `test_in_memory_rate_limiter_resets_on_window_expiry` — advance time, limit resets
- [ ] `test_request_otp_resend_cooldown_applied` — second request within cooldown suppressed
- [ ] `test_request_otp_per_phone_hour_limit` — 6th request in hour suppressed
- [ ] `test_request_otp_per_ip_hour_limit` — 21st request by IP suppressed
- [ ] `test_request_otp_limits_reset_after_window` — advance time, limits reset
- [ ] `test_verify_attempt_lockout_per_challenge` — 5 attempts = locked
- [ ] `test_verify_per_phone_lockout_after_dead_challenges` — N dead challenges in row = short lockout

---

## Phase 8 — Refresh, logout, session management

**File:** `tests/auth/test_sessions.py` (new)

- [ ] `test_refresh_past_ttl_rejected` → 401
- [ ] `test_logout_prevents_refresh` — refresh token no longer works
- [ ] `test_logout_all_revokes_siblings` → all other sessions revoked
- [ ] `test_delete_expired_removes_old_rows` — only rows past expires_at removed
- [ ] `test_access_token_expires_naturally` — bearer still valid 10 min after logout (within 15 min TTL)
- [ ] `test_session_list_endpoint` (if included) — GET /auth/sessions → active sessions
- [ ] `test_session_list_user_only_sees_own` — filtering by user_id

---

## Phase 9 — Test hardening + fixtures

**File:** `tests/auth/conftest.py` (new)

- [ ] Fixture: `db_session` — transactional, rolled back per test
- [ ] Fixture: `user_factory` — create User with phone, roles, permissions
- [ ] Fixture: `role_permission_seeder` — seed test roles/permissions
- [ ] Fixture: `auth_client` — TestClient + bearer mint helper
- [ ] Fixture: `frozen_time` (time-machine) — freeze `now()` for deterministic tests
- [ ] `test_concurrent_verify_same_challenge` — race: only one succeeds
- [ ] `test_phone_normalisation_table` — various formats → E.164
- [ ] `test_token_with_unknown_sub` — JWT valid but user doesn't exist
- [ ] `test_clock_skew_at_expiry_boundary` — token expiring in 1s still valid, in -1s rejected

**Coverage target:**
- [ ] `auth/service.py` — high branch coverage (verify logic branches)
- [ ] `core/security.py` — high line + branch coverage
- [ ] Overall: `make test-cov` shows auth package well covered

---

## Notes

- Time control via `frozen_time` fixture (time-machine); no real sleeps
- DB tests use real session, not mocks (per plan)
- All rate limits tested with time advancement
- Redaction test (Phase 10) verifies no secrets in logs
