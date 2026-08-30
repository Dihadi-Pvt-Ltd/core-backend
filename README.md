# Dihadi Backend

## What this is

Dihadi digitizes India's daily-wage workforce — a two-sided marketplace connecting
blue-collar day-wage workers with hirers such as builders, contractors, and homeowners.
Phone number is the identity primitive (OTP auth, no passwords). Workers are reached
mostly through WhatsApp and Telegram; hirers use the web and mobile apps.

This repo is the ground-up rewrite of Dihadi's backend on **FastAPI**. It replaces the
Django / DRF backend in the sibling repo `dihadi-core`, which stays the source of truth
until this rewrite reaches parity.

**Status:** greenfield — scaffolding in progress.

## Stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.14 |
| Web framework | FastAPI (async) |
| ORM + migrations | SQLAlchemy 2.x (async) + Alembic |
| Database | PostgreSQL 17 |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| Local services | Docker Compose (Postgres only) |
| Queues / streams | Redis (planned) |

## Quickstart

You need [**uv**](https://docs.astral.sh/uv/getting-started/installation/) and
**Docker** installed. Then:

```bash
make install     # create the virtualenv and install dependencies
make env         # create .env from .env.example
make up          # start Postgres in Docker
make migrate     # apply database migrations
make dev         # run the API with autoreload
```

Open <http://localhost:8000/health> and <http://localhost:8000/docs>.

Run `make` with no arguments to see every available command.

Full walkthrough with troubleshooting: [`docs/getting-started.md`](docs/getting-started.md).

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before your first change. In short:

- Branch off `main` as `<type>/<short-desc>`; never commit to `main` directly.
- Follow [Conventional Commits](https://www.conventionalcommits.org/). **No AI
  attribution** in commits, PRs, or docs.
- Keep the feature-module boundaries in [`docs/architecture.md`](docs/architecture.md).
- Schema changes go through an Alembic migration.
- `make check` must pass locally; CI must be green before merge.

## Documentation

| Doc | Read it for |
| --- | --- |
| [`docs/getting-started.md`](docs/getting-started.md) | Standing the backend up locally, step by step. |
| [`docs/architecture.md`](docs/architecture.md) | How the code is organised and where new code goes. |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | The change → review → merge workflow. |
| [`docs/README.md`](docs/README.md) | Index of all docs, including local-only notes. |

`docs/guides/` and `docs/lessons/` are git-ignored (local drafts and a symlink into
the shared Obsidian vault) — you will not have them after a fresh clone, and that is
fine.
