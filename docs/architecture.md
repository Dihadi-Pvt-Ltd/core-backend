# Architecture — backend package layout

**Date:** 30 August 2026
**Area:** backend / project structure
**Status:** accepted

> New to the codebase? Do [`getting-started.md`](getting-started.md) first, then
> read this top-to-bottom once. The two things you must not get wrong are the
> **layer responsibilities** (which file a piece of code belongs in) and the
> **import rule** (features don't import each other's internals) — both are
> spelled out below.

## TL;DR — where does my code go?

| You are writing… | Put it in… |
| --- | --- |
| a database table / relationship | `src/backend/<feature>/models.py` |
| request/response validation | `src/backend/<feature>/schemas.py` |
| a database query | `src/backend/<feature>/repository.py` |
| business logic / a transaction | `src/backend/<feature>/service.py` |
| an HTTP endpoint | `src/backend/<feature>/router.py` (thin — calls one service fn) |
| a route guard / resource loader | `src/backend/<feature>/deps.py` |
| something two features share | `src/backend/core/` (or `src/backend/db/` if it's data infra) |

## Decision

Organise the backend **by feature module**, not by layer. Each feature is a
Python package under `src/backend/`; the layers (models, schemas, data access,
business logic, HTTP) live as **files inside** that package.

```
src/backend/<feature>/
  __init__.py
  models.py      # SQLAlchemy ORM classes only — no business logic
  schemas.py     # Pydantic request/response models
  repository.py  # all DB access for this feature (queries + persistence)
  service.py     # business logic; orchestrates repositories; owns transactions
  router.py      # thin FastAPI routes: parse -> call service -> shape response
  deps.py        # feature-scoped FastAPI dependencies (guards, resource getters)
```

Not every module needs every file — add each one when the feature first needs it.
`models.py` + `router.py` + `service.py` is a fine starting point; introduce
`repository.py` the moment a query is worth naming, `schemas.py` as soon as a
route takes or returns a body, `deps.py` when a route needs a guard or a
pre-loaded resource.

## Coming from Django

| Django | Here | Notes |
| --- | --- | --- |
| app (`accounts/`, `authz/`) | feature module (`accounts/`, `authz/`) | same idea — a bounded slice of the domain |
| `models.py` | `models.py` | SQLAlchemy `DeclarativeBase` instead of `django.db.models` |
| `Model.objects` / managers / querysets | `repository.py` | the ORM has no built-in manager layer; you write the queries |
| `serializers.py` (DRF) | `schemas.py` | Pydantic models; validation is declarative |
| `views.py` / `viewsets.py` | `router.py` | one `APIRouter` per module, kept thin |
| service layer / fat models | `service.py` | business rules and transaction boundaries live here |
| `permissions.py`, custom middleware auth | `deps.py` + `core/security.py` | FastAPI dependencies, injected per-route |
| `settings.py` | `core/config.py` | `pydantic-settings`, read from `.env`; `database_url` is picked by `APP_ENV` — see [`getting-started.md`](getting-started.md#configuration) |
| `AUTH_USER_MODEL`, `django.contrib.auth` | `accounts` + `authz` modules | rolled by hand — no batteries included |
| `urls.py` include tree | `main.py` calling `app.include_router(...)` | each module exposes `router` |
| migrations app | `migration/` (Alembic) | autogenerate + hand-review, see [`getting-started.md`](getting-started.md#6-apply-database-migrations) |

The biggest shift: Django gives you the manager/queryset, serializer, and auth
layers for free. Here each is an explicit file you own. That is more typing up
front and far less magic to trace later.

## Shared infrastructure (not a feature)

| Concern | Location |
| --- | --- |
| Settings (env-driven; `database_url` resolves by `APP_ENV`) | `backend/core/config.py` |
| Structured logging setup (`configure_logging`, `get_logger`, `bind_phone`) | `backend/core/logging.py` |
| Request-context middleware (request id + `http.access` line) | `backend/core/middleware.py` |
| Exception handlers + `AppError` base | `backend/core/errors.py` |
| Request identity / auth primitives | `backend/core/security.py` |
| Declarative `Base` + constraint naming convention | `backend/db/base.py` |
| Column mixins (`UUIDPrimaryKeyMixin`, `TimeStampMixin`, `SoftDeleteMixin`) | `backend/db/mixins.py` |
| Async engine + `get_db` session dependency | `backend/db/session.py` |
| Model registry (imports every `models.py` for Alembic) | `backend/db/__init__.py` |
| App factory (`create_app`) | `backend/main.py` |

## Logging

Full design and phase history: [`plans/01-production-logging.md`](plans/01-production-logging.md)
and [`guides/production-logging.md`](guides/production-logging.md).

**Get a logger:**

```python
from backend.core.logging import get_logger

log = get_logger(__name__)
log.info("otp.sent", phone_suffix="7788")  # event name is dotted, lowercase
```

**Standard fields on every line:** `timestamp` (ISO-8601 UTC), `level`, `logger`,
`event`, `app_env`, and `request_id` when emitted while handling a request. The
`http.access` line adds `http.method`, `http.path` (route template),
`http.status`, `http.duration_ms`, `client.ip`. `error`-level lines from the
catch-all handler carry an expanded traceback.

**Format & level** follow `APP_ENV` (`LOG_FORMAT` / `LOG_LEVEL` override):
coloured console + `DEBUG` in development, key-value on stderr + `WARNING` in
test, JSON + `INFO` in staging/production. `create_app()` calls
`configure_logging(settings)` before anything else; Uvicorn's own loggers are
re-routed through the same handler and its access log is disabled
(`make dev` / `make run` pass `--no-access-log`).

**Never log** a raw OTP/code, a full phone number (use `bind_phone()` or
`phone_suffix`), a password, any access/refresh token, an `Authorization` header
value, or a request/response body. `redact_sensitive_data` is a pipeline-level
safety net — a denylist of keys plus phone-pattern masking that recurses into
nested structures — **not** the primary control. Its test
(`tests/core/test_redaction.py`) runs in `make check` and fails the build if a
secret escapes; keep it there.

**Testing logs:** `tests/core/conftest.py` provides an autouse `_reset_logging`
fixture plus `render_logs(**settings_overrides)` (configures to a captured
`StringIO`) and `log_events(buf, event=None)` (parses JSON lines to dicts).

## Layer responsibilities

| Layer | Does | Must not |
| --- | --- | --- |
| `models.py` | Define ORM tables and relationships | Contain queries or business rules |
| `schemas.py` | Define request/response shapes and validation | Import ORM models except for `from_attributes` reads |
| `repository.py` | Build and run every `select` / `insert` / `update` for the feature; return ORM objects or rows | Contain business rules or HTTP concerns |
| `service.py` | Business logic, orchestration, `commit`/`rollback` boundaries | Call `session.execute` directly — go through `repository.py` |
| `router.py` | Parse the request, call one service function, shape the response, set status codes | Contain business logic or ORM queries |
| `deps.py` | Resolve request-scoped resources and guards for this feature | Contain business logic |

### Why the repository layer

SQLAlchemy has no manager/queryset equivalent, so without a repository the raw
`select(...)` statements leak into services and routes and get copy-pasted. One
file per feature that owns the queries keeps them named, reusable, and unit-
testable against a session, and keeps `service.py` readable as a list of steps.

Rule of thumb: if you typed `select(`, `session.get(`, `session.add(`, or
`session.execute(` outside `repository.py`, it is in the wrong file.

## Import rule

Feature modules **do not import each other's internals**. A cross-feature need is
met by:

1. calling the other feature's `service.py` function, or
2. moving the shared piece into `backend/core/` (or `backend/db/` if it is data
   infrastructure).

Sanctioned exception: `models.py` may reference another feature's ORM model or
association table for a relationship (e.g. `accounts.User` ↔ `authz` for the RBAC
join). Keep those references to model classes and `Table` objects only — no
importing another feature's service, repository, or schemas.

## Adding a feature module — checklist

Example: a `payroll` feature.

1. `mkdir src/backend/payroll && touch src/backend/payroll/__init__.py`
2. `models.py` — define the ORM classes. Compose the mixins from
   `backend.db.mixins`; inherit `backend.db.base.Base`.
3. Register the models so Alembic and the mapper see them: add
   `from backend.payroll.models import Payslip  # noqa: F401` to
   `src/backend/db/__init__.py`.
4. `repository.py` — a `PayslipRepository` class taking `AsyncSession` in
   `__init__`; one method per query you need.
5. `schemas.py` — `PayslipCreate`, `PayslipRead` (`model_config =
   ConfigDict(from_attributes=True)` on read models).
6. `service.py` — `async def` functions that take `AsyncSession`, call the
   repository, enforce rules, and `await session.commit()` on writes.
7. `deps.py` — only if a route needs a guard (`require_permission(...)`) or a
   pre-loaded resource (`get_payslip_or_404`).
8. `router.py` — `router = APIRouter(prefix="/payroll", tags=["payroll"])`;
   handlers depend on `Annotated[AsyncSession, Depends(get_db)]` and call
   `service`.
9. Mount it: `app.include_router(payroll_router)` in `backend/main.py`.
10. `uv run alembic revision --autogenerate -m "add payroll"`, review, then
    `uv run alembic upgrade head`.

## Conventions worth keeping

- **Routes are thin.** A handler that is more than parse → call service → return
  is doing too much.
- **Services own transactions.** Repositories `add` / `flush`; the service
  decides when to `commit`. Routes never commit.
- **Read models use `from_attributes=True`** so a route can `return orm_object`
  and let the `response_model` serialise it.
- **Eager-load before you leave async code.** `role.permissions` on a lazily
  loaded object raises under async SQLAlchemy — load it in the repository with
  `selectinload`.
- **`get_db` yields one session per request**; pass it down, do not create new
  sessions inside services.
