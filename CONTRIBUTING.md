# Contributing

New here? Do the one-time setup in [`docs/getting-started.md`](docs/getting-started.md)
first, then come back.

This page is the step-by-step for making a change and getting it merged.

---

## The workflow at a glance

```
pick an issue  →  branch  →  code  →  (migration if schema changed)
             →  make check  →  commit  →  open PR  →  CI green  →  review  →  merge
```

---

## 1. Pick something to work on

- Take an open issue, or open one describing what you intend to do.
- Comment on it so nobody doubles up.
- Keep the scope small — one concern per branch and per PR. If you find a second
  thing to fix, note it in a new issue.

## 2. Create a branch

Never commit to `main` directly. Branch names are `<type>/<short-desc>`:

```bash
git switch -c feat/phone-otp-login
git switch -c fix/health-env-key
git switch -c docs/getting-started-troubleshooting
```

`<type>` is the same set as commit types (see step 6).

## 3. Know where your code goes

The backend is organised **by feature**, not by layer. Each feature is a package
under `src/backend/` (`accounts/`, `authz/`, …) containing the layers as files:

| File | Holds | Never holds |
| --- | --- | --- |
| `models.py` | SQLAlchemy ORM tables | queries, business rules |
| `schemas.py` | Pydantic request/response shapes | ORM queries |
| `repository.py` | every `select` / `insert` / `update` for the feature | business rules, HTTP |
| `service.py` | business logic, transaction (`commit`) boundaries | raw `session.execute` |
| `router.py` | thin FastAPI routes: parse → call one service → shape response | business logic, queries |
| `deps.py` | request-scoped guards and resource loaders | business logic |

Start a feature with just `models.py` + `router.py` + `service.py`; add the others
when the feature first needs them.

**Import rule:** feature modules do not import each other's internals. A
cross-feature need is met by calling the other feature's `service.py`, or by
moving the shared piece into `backend/core/`. Full detail and the one sanctioned
exception (model-to-model relationships) are in
[`docs/architecture.md`](docs/architecture.md).

### Adding a whole new feature module

There is a 10-step checklist ("Adding a feature module") in
[`docs/architecture.md`](docs/architecture.md#adding-a-feature-module--checklist).
Follow it.

## 4. Make the change

- Match the style of the code around you.
- Add or update tests under `tests/`, mirroring the `backend/` path
  (`src/backend/accounts/service.py` → `tests/accounts/test_service.py`).
- Update docs if you changed behaviour, setup, or a public shape.

## 5. Database changes go through Alembic

If you added, removed, or changed anything in a `models.py`:

```bash
# 1. make sure Postgres is up and current
make up
make migrate

# 2. autogenerate a migration from your model changes
make migration m="add jobs table"

# 3. OPEN the generated file in migration/versions/ and read it
#    autogenerate is a draft — fix column types, add data backfills, check the
#    downgrade() is correct

# 4. apply it and confirm models and migrations now agree
make migrate
uv run alembic check          # must say: No new upgrade operations detected
```

Commit the migration file **in the same PR** as the model change. CI applies
migrations against a fresh Postgres and runs `alembic check`, so drift fails the
build.

## 6. Run the gate

```bash
make check
```

Lint + format + typecheck + tests, exactly what CI runs. `make format` auto-fixes
formatting and import order. Everything must pass before you push.

## 7. Commit

[Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <summary>
```

- **type:** `feat`, `fix`, `refactor`, `perf`, `docs`, `test`, `build`, `ci`, `chore`
- **scope:** the module — `accounts`, `authz`, `db`, `core`, `api`, `alembic`, …
- **summary:** imperative mood, lower case, no trailing period
  ("add phone-OTP login", not "Added login.")

Examples:

```
feat(accounts): add phone-OTP login endpoint
fix(db): make get_db close the session on error
docs(getting-started): add port-conflict troubleshooting
test(authz): cover permission resolution across roles
```

Rules:

- One logical change per commit. Split unrelated changes into separate commits.
- Each commit should leave the tree in a working state.
- **No AI attribution** anywhere — not in commit messages, PR descriptions, code
  comments, or docs. No "Co-authored-by" / "Generated with" trailers.

## 8. Open a pull request

- Push your branch and open a PR against `main`.
- Fill in the PR template (it loads automatically). Tick the checklist honestly.
- Link the issue: put `Closes #123` in the description.
- Keep the PR focused; a reviewer should be able to read it in one sitting.

## 9. Get it green and merged

- CI must pass (the `quality` and `migrations` jobs).
- Address review comments with new commits; do not force-push over a review in
  progress unless asked.
- Before merge, rebase on `main` and squash fixup commits so history stays linear
  and each commit is meaningful.

---

## Quick reference

| Task | Command |
| --- | --- |
| New branch | `git switch -c feat/my-thing` |
| Run everything CI runs | `make check` |
| Auto-fix formatting | `make format` |
| New migration | `make migration m="..."` then review, then `make migrate` |
| Verify no schema drift | `uv run alembic check` |
| Run one test file | `uv run pytest tests/accounts/test_service.py` |
