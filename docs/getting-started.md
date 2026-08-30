# Getting started

This guide takes you from a fresh clone to a running API and a green test suite.
No prior knowledge of FastAPI, SQLAlchemy, or Alembic is assumed. Follow the steps
in order.

If a command fails, jump to [Troubleshooting](#troubleshooting) at the bottom.

---

## 1. Install the two prerequisites

You only need two things on your machine. Everything else (Python 3.14 itself, all
libraries, Postgres) is handled for you.

### uv — the Python package manager

`uv` creates the virtualenv, installs dependencies, and can download the exact
Python version this project pins (3.14).

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# check it worked
uv --version
```

Other install methods: <https://docs.astral.sh/uv/getting-started/installation/>

### Docker — to run PostgreSQL locally

Install **Docker Desktop** (macOS/Windows) or **Docker Engine** (Linux) and make
sure it is running:

```bash
docker info      # should print server details, not an error
```

We only run the database in Docker. The API itself runs directly on your machine
so you get fast reloads and easy debugging.

---

## 2. Get the code

```bash
git clone <repo-url> dihadi-corev2
cd dihadi-corev2
```

All commands below are run from this directory.

---

## 3. Install dependencies

```bash
make install
```

This runs `uv sync --all-extras --dev`, which:

- downloads Python 3.14 if you do not have it,
- creates a virtualenv at `.venv/`,
- installs the app dependencies **and** the dev tools (ruff, mypy, pytest).

You do not need to "activate" the virtualenv. Every project command goes through
`uv run ...` (the Makefile does this for you), which uses `.venv` automatically.

---

## 4. Create your `.env`

```bash
make env
```

This copies `.env.example` to `.env` (and does nothing if `.env` already exists).
`.env` is git-ignored — it is yours to edit and never gets committed.

The defaults work out of the box with the Docker database from step 5. See
[Configuration](#configuration) for what each variable does.

---

## 5. Start PostgreSQL

```bash
make up
```

This starts a `postgres:17` container defined in `docker-compose.dev.yml`. On the
first run it also creates a second database for the test suite (`dihadi_test`).

Check it is ready:

```bash
make ps          # STATUS should say "healthy"
```

Data persists across `make down` in a Docker volume. To wipe it and start clean:

```bash
docker compose -f docker-compose.dev.yml down -v
```

---

## 6. Apply database migrations

```bash
make migrate
```

This runs `alembic upgrade head`, which creates the tables (`users`, `roles`,
`permissions`, and the join tables) from the migration files in
`migration/versions/`.

Confirm:

```bash
make db-current  # prints the current revision, ending in "(head)"
```

---

## 7. Run the API

```bash
make dev
```

The server starts on <http://localhost:8000> and reloads when you edit a file.

- Health check: <http://localhost:8000/health>
- Interactive API docs (Swagger UI): <http://localhost:8000/docs>

Stop it with `Ctrl+C`.

Logs are coloured, human-readable lines in development and one-line JSON in
staging/production. Every request logs a single `http.access` line with a
`request_id` that also appears on any line your handler logs. Turn the volume up
for a session with `LOG_LEVEL=DEBUG make dev`, or force JSON locally with
`LOG_FORMAT=json make dev`. Details: [`architecture.md`](architecture.md#logging).

---

## 8. Run the checks

Before you push anything, run the same gate CI runs:

```bash
make check
```

This runs, in order:

| Step | Command | What it checks |
| --- | --- | --- |
| Lint | `ruff check .` | unused imports, bug patterns, simplifications |
| Format | `ruff format --check .` | code formatting (whitespace, line wrapping) |
| Types | `mypy src/backend` | type errors, undefined names |
| Tests | `pytest` | the test suite under `tests/` |

To auto-fix formatting and import order:

```bash
make format
```

You are now set up. Read [`CONTRIBUTING.md`](../CONTRIBUTING.md) for how to make a
change, then [`architecture.md`](architecture.md) for where code goes.

---

## Configuration

All configuration is read from `.env` by `src/backend/core/config.py`
(via `pydantic-settings`). The defaults match the Docker database.

| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_ENV` | `development` | One of `development`, `staging`, `production`, `test`. Selects which database URL is used (see below). |
| `APP_DEBUG` | `true` | Debug flag for local development. |
| `LOG_LEVEL` | per `APP_ENV` | `DEBUG` in development, `WARNING` in test, `INFO` otherwise. Set to override. |
| `LOG_FORMAT` | `auto` | `auto` \| `json` \| `console`. `auto` = console in development, JSON elsewhere. |
| `SERVICE_NAME` | `dihadi-backend` | Identifies the service on the `app.startup` line. |
| `LOG_REQUEST_BODY` | `false` | Local debugging only — never `true` outside development. |
| `DB_USER` | `dihadi_username` | Postgres user. |
| `DB_PASSWORD` | `dihadi_password` | Postgres password. |
| `DB_HOST` | `127.0.0.1` | Postgres host. |
| `DB_PORT` | `5432` | Postgres port. Change here **and** it flows to Docker: `DB_PORT=5433 make up`. |
| `DB_NAME` | `dihadi_dev` | Main database name. |
| `TEST_DB_NAME` | `dihadi_test` | Database the test suite uses. |

### How the database URL is chosen

`settings.database_url` is resolved fresh each time, in this order:

1. **`DATABASE_URL_OVERRIDE`** — if set, it is used, whatever `APP_ENV` is.
2. **`<APP_ENV>_DATABASE_URL`** — e.g. with `APP_ENV=staging`, a
   `STAGING_DATABASE_URL` is used if present. Also `DEVELOPMENT_DATABASE_URL`,
   `PRODUCTION_DATABASE_URL`.
3. **Assembled from the parts** —
   `postgresql+psycopg://DB_USER:DB_PASSWORD@DB_HOST:DB_PORT/<name>`, where
   `<name>` is `TEST_DB_NAME` when `APP_ENV=test`, otherwise `DB_NAME`.

For local work you never touch 1 or 2 — the assembled URL from the `DB_*` parts is
what you get. Staging and production set their own full `*_DATABASE_URL`.

Alembic and the app both call `settings.database_url`, so migrations always target
the same database the app would use for the current `APP_ENV`.

---

## Project layout

```
src/backend/
  main.py            # create_app() factory + /health
  core/config.py     # settings, read from .env
  core/logging.py    # structlog setup, get_logger(), redaction
  core/middleware.py # request-id + http.access line
  core/errors.py     # exception handlers + AppError
  db/                # shared DB infrastructure
    base.py          # SQLAlchemy declarative Base + constraint naming
    mixins.py        # UUID pk, timestamps, soft-delete column mixins
    session.py       # async engine + get_db() request dependency
    __init__.py      # imports every model so Alembic + the ORM see them
  accounts/          # feature module: users
    models.py
  authz/             # feature module: roles & permissions (RBAC)
    models.py
migration/           # Alembic — env.py, script template, versions/
tests/               # pytest suite, mirrors the backend/ path
```

Each feature lives in its own package under `src/backend/`. The full rules — what
each file is for, how modules may and may not import each other — are in
[`architecture.md`](architecture.md).

---

## Common `make` targets

Run `make` (no arguments) for the full list. The ones you will use most:

| Command | Does |
| --- | --- |
| `make dev` | Run the API with autoreload |
| `make check` | Lint + format-check + typecheck + tests (the CI gate) |
| `make format` | Auto-fix formatting and import order |
| `make test` | Run the test suite only |
| `make up` / `make down` | Start / stop the Docker Postgres |
| `make migrate` | Apply pending migrations |
| `make migration m="add jobs table"` | Autogenerate a new migration from model changes |
| `make db-current` | Show the current DB revision |
| `make db-reset` | Drop everything and re-apply from zero (dev only) |
| `make clean` | Remove caches and build artifacts |

---

## Troubleshooting

### `make: command not found`

Install `make` (`xcode-select --install` on macOS; `sudo apt install make` on
Debian/Ubuntu). Or read the Makefile and run the underlying `uv run ...` command
directly.

### `uv: command not found` after installing

The installer adds `uv` to `~/.local/bin`. Restart your shell, or add that
directory to your `PATH`.

### `make up` fails: port 5432 already in use

Another Postgres is already using the port. Run on a different one:

```bash
DB_PORT=5433 make up
```

then set `DB_PORT=5433` in your `.env` so the app connects to the same place.

### `make migrate` fails: connection refused

Postgres is not up yet. Run `make up`, then `make ps` and wait until STATUS shows
`healthy`, then retry.

### The test suite can't connect / `dihadi_test` does not exist

The test database is created only on the container's **first** start. If you added
it later, recreate the volume:

```bash
docker compose -f docker-compose.dev.yml down -v
make up
```

### `ruff` / `mypy` clean on the command line but my editor still shows errors

Point your editor at the project virtualenv (`.venv/bin/python`) and add `src/` to
its analysis path. The repo ships `.vscode/settings.json` and a `[tool.pyright]`
block in `pyproject.toml` for this; reload the editor window after the venv is
created.

### `alembic check` says there are pending operations

Your models and the migration files disagree. Generate a migration for the
difference:

```bash
make migration m="describe your change"
```

review the generated file in `migration/versions/`, then `make migrate`.
