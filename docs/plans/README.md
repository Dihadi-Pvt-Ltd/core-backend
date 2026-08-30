# Plans

Sequenced, phase-by-phase implementation plans for larger pieces of work. Each
plan is a living document: it is written before the code, reviewed as an ADR
would be, and updated as phases land.

| Plan | Read it for | Status |
| --- | --- | --- |
| [`auth-rollout-overview.md`](auth-rollout-overview.md) | Why logging ships before auth, and how the two plans below fit together. | proposed |
| [`01-production-logging.md`](01-production-logging.md) | Standing up production-grade structured logging, request context, and PII redaction. | in progress |
| [`02-phone-otp-auth.md`](02-phone-otp-auth.md) | Phone + OTP authentication, built on a stubbed OTP sender, with tokens, guards, and abuse controls. | proposed |

## How to read a plan

- **Phases are ordered and shippable.** Each phase is a mergeable PR that leaves
  `main` green. You can stop after any phase and the system still works.
- **Every phase has acceptance criteria and a test strategy.** "Done" means the
  criteria are met and the tests exist — not that the code compiles.
- **Decisions are recorded inline.** Where a plan picks one option over another,
  the rationale and the rejected alternatives are written down so the choice can
  be revisited with context.

## Conventions

- Date format: `D Month YYYY`.
- Status: `proposed` → `accepted` → `in progress` → `done` (or `superseded`).
- When a phase lands, tick it in the plan and link the PR. When a plan is fully
  delivered, set its status to `done` and leave it in place as the historical
  record.
- No code in this directory — plans describe work, they do not do it.
