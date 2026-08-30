# Dihadi Backend

## Overview

Dihadi digitizes India's daily-wage workforce — a two-sided marketplace that connects
blue-collar day-wage workers with hirers such as builders, contractors, and homeowners.
Phone number is the identity primitive (OTP auth, no passwords), workers are reached
primarily through conversational channels like WhatsApp and Telegram, and hirers use the
web and mobile apps.

This repository is the ground-up rewrite of Dihadi's backend on FastAPI. It replaces the
Django / DRF backend in the sibling repo `dihadi-core`, which stays the source of truth
until this rewrite reaches parity.

## Long-term goal

Port the full backend surface from `dihadi-core` onto an async FastAPI foundation with
first-class typing and migrations:

- Accounts, profiles, and phone-OTP authentication
- Jobs, dispatch, and H3-based geo-matching of workers to jobs
- Bookings, payments, skills taxonomy, and locality wage benchmarks
- Worker skill assessments
- The WhatsApp / Telegram conversational agent stack and its chat log

## Stack

- Python 3.12+
- FastAPI
- SQLAlchemy 2.x (async) + Alembic
- PostgreSQL
- Redis — queues and streams (planned)
- Docker Compose

## Architecture direction

Monorepo. It currently runs as a single Docker container to keep resource usage low. It is
designed to be split into separate, independently deployable layers later, so module
boundaries are kept clean from the start.

## Repository conventions

- Feature branches only (`<type>/<short-desc>`); no direct commits to `main`
- Conventional Commits
- No AI attribution in commit messages or documentation
- Schema changes go through Alembic migrations
- Follow the repository structure and rules

## Agentic coding tools

Agentic coding tools are allowed only in a controlled setup. Agents must follow the
repository rules and structure, keep changes tightly scoped, and share a plan before any
non-trivial work.

## Documentation

See [`docs/`](docs/README.md). Start with [`docs/guides/setup.md`](docs/guides/setup.md)
to stand up the backend locally. `docs/guides/` and `docs/lessons/` are git-ignored —
`lessons/` is a symlink into the shared Obsidian vault.

## Status

Greenfield — scaffolding in progress. `dihadi-core` remains authoritative until this
backend reaches feature parity.
