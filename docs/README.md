# Documentation

How docs are organised in this repo.

| Path | Tracked? | What it is |
| --- | --- | --- |
| `docs/*.md` | yes | Canonical, repo-specific docs (this index, architecture notes, ADRs). |
| `docs/architecture.md` | yes | Backend package layout — feature-module structure, layer responsibilities, import rule. |
| `docs/guides/` | no (git-ignored) | Local working drafts and scratch setup guides. Not authoritative. |
| `docs/lessons/` | no (git-ignored) | Symlink into the shared **Obsidian vault** — postmortems and "what went wrong" notes pooled across all Dihadi repos. |

## Guides

- `docs/guides/setup.md` — step-wise bring-up of the FastAPI + SQLAlchemy + Alembic
  backend (migration dir named `migration/`, `src/backend/` package layout, Docker
  Postgres via `docker-compose.dev.yml`, Makefile workflow).

## Lessons

`docs/lessons/` is (or will be) a symlink to the team Obsidian vault so lessons are
written once and readable from every repo. Until the symlink is wired up, the files
live directly in `docs/lessons/` and are still git-ignored.

- `uv-project-bootstrap.md` — why `uv sync` failed with
  `Expected a Python module at: src/dihadi_corev2/__init__.py`, and the
  `[tool.uv.build-backend]` fix.
- `cross-module-orm-forward-refs.md` — `F821 Undefined name 'User'` / mypy
  `Name "User" is not defined` in `authz/models.py`, and the
  `from __future__ import annotations` + `TYPE_CHECKING` fix for cross-module
  relationships.
- `lint-and-format-config.md` — why `ruff check` passed while the editor still
  flagged everything (no `[tool.ruff]` config), and the ruff + mypy config that
  makes CLI and editor agree.
- `sqlalchemy-orm-guide.md` — in-depth reference: modelling, relationship types,
  `select()` querying, loading strategies, cascades, async specifics.

## Conventions

- Date format: `D Month YYYY` (e.g. `30 August 2026`).
- One lesson per file; lead with **Date**, **Area**, **Status**.
- Keep committed docs short and current; move long-lived narrative into the vault.
