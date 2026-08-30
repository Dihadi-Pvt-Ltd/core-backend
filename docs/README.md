# Documentation

## Start here (in this order)

1. [`getting-started.md`](getting-started.md) — clone to running API, step by step.
2. [`../CONTRIBUTING.md`](../CONTRIBUTING.md) — how to make a change and get it merged.
3. [`architecture.md`](architecture.md) — how the backend is organised and where new
   code goes.

## What lives where

| Path | Tracked? | What it is |
| --- | --- | --- |
| `docs/getting-started.md` | yes | One-time local setup + configuration + troubleshooting. |
| `docs/architecture.md` | yes | Feature-module layout, layer responsibilities, the import rule, and a checklist for adding a module. |
| `docs/plans/` | yes | Sequenced, phase-by-phase implementation plans for larger pieces of work (written before the code). Start at [`plans/README.md`](plans/README.md). |
| `docs/*.md` (other) | yes | Canonical, repo-specific docs and ADRs. |
| `docs/guides/` | no (git-ignored) | Local working drafts and scratch notes. Not authoritative — you will not have these after a fresh clone. |
| `docs/lessons/` | no (git-ignored) | Symlink into the shared **Obsidian vault** — cross-repo postmortems and "what went wrong" notes. |

If a `docs/guides/...` or `docs/lessons/...` link is dead for you, that is expected —
those directories are intentionally not in version control.

## Conventions for docs

- Keep tracked docs short, current, and task-oriented. Move long narrative into the
  vault (`docs/lessons/`).
- Date format: `D Month YYYY` (e.g. `30 August 2026`).
- One lesson per file; lead with **Date**, **Area**, **Status**.
- Update the relevant doc in the same PR as the behaviour or setup change.
