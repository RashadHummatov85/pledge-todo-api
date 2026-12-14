# Changelog

All notable changes to this project are written here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Each version has a git tag `vX.Y.Z`.

## [Unreleased]

### Added
- Screenshots of the web client in the README (`docs/screenshots/`).

## [1.0.2] - 2026-12-14

### Fixed
- Web client: the phone frame changed width between screens (288–392 px) because its
  width depended on its content. The frame now has a fixed 390 px column on wide screens.

## [1.0.1] - 2026-12-14

### Fixed
- Mixed line endings: some files were committed with CRLF. Added `.gitattributes` so all
  text files are stored with LF, and `scripts/export_openapi.py` now always writes LF, so the
  spec is byte-identical on Windows and Linux.

## [1.0.0] - 2026-12-14

### Added
- Security notes (`docs/security-notes.md`): risks of the service and the measures against them.
- Service level objectives with reasons (`docs/slo.md`).
- Dependency scan record and policy (`docs/dependency-scan.md`).
- Full README: install, configure, run, test, container, and how to get and use an API key.

### Changed
- The API is now stable. Breaking changes from here on need a new `/v2` prefix.

## [0.2.0] - 2026-12-14

### Added
- `Dockerfile`: slim Python image, runs as a non-root user, reads all settings from environment
  variables, stores the database on a `/data` volume, has a `HEALTHCHECK`.
- `.dockerignore` and `docker-compose.yml` (`docker compose up --build`).
- CI job that builds the image, starts the container and calls `/v1/health`.

## [0.1.0] - 2026-12-14

### Added
- `POST /v1/users`: registration that returns a personal API key once (stored only as an HMAC hash).
- `X-API-Key` authentication. Users can see and change only their own tasks (others get `404`).
- Tasks under `/v1/tasks`: create, list, get, update, delete.
- Task states `todo`, `doing`, `done`, `dropped` with enforced transitions (`409 invalid_transition`);
  `completed_at` is set on `done` and cleared on reopen.
- Due dates with an `overdue` flag; list filters `state`, `due_before`, `due_after`, `overdue`;
  pagination with `limit` and `offset`.
- One error body (`ErrorResponse`) for every error, with meaningful status codes.
- `GET /v1/health` with a database check (`503` when the database is unreachable).
- Rate limiting per API key and per IP for registration (`429` + `Retry-After`).
- Request timeout (`504`), catch-all error handling, structured JSON logs, `X-Request-ID`.
- Security headers and a strict Content-Security-Policy for the web client.
- Web client at `/`: "all days" grid, new pledge form, key screen.
- OpenAPI spec in `docs/openapi.yaml`, checked against the running service by a test.

### Initial setup (on `main`, before pull requests were required)
- Project layout, configuration from environment variables, CI pipeline (lint, tests with
  coverage, dependency scan, Docker build), pull request template and workflow notes.
