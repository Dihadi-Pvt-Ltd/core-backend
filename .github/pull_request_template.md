<!--
First PR? See CONTRIBUTING.md.
Title: use Conventional Commits, e.g. "feat(accounts): add phone-OTP login".
Keep PRs small and single-purpose. No AI attribution anywhere.
-->

## What

<!-- What does this change do, and why? One or two sentences.
     Link the issue: Closes #123 -->

## Type

- [ ] feat — new behaviour
- [ ] fix — bug fix
- [ ] refactor — no behaviour change
- [ ] docs
- [ ] chore / build / ci
- [ ] test

## Changes

<!-- Bullet the notable changes so a reviewer knows where to look. -->

-

## Database

- [ ] No schema change
- [ ] Includes an Alembic migration (`make migration m="..."`), reviewed by hand
- [ ] `make migrate` and `alembic check` run clean locally

## Checklist

- [ ] Branch is `<type>/<short-desc>`; no direct commits to `main`
- [ ] `make check` passes locally (lint + format + typecheck + test)
- [ ] Commits follow Conventional Commits
- [ ] No AI attribution in commit messages or docs
- [ ] Change stays within the module boundaries in `docs/architecture.md`
- [ ] Docs updated if behaviour or setup changed

## Notes for reviewers

<!-- Anything out of scope, follow-ups, risks, or manual test steps. -->
