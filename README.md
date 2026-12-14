# Pledge: a to-do list API built around commitments

A small REST service for managing tasks for several users (topic 4, *To-Do List API*).
Each user registers, gets a personal API key, and can see and change **only their own** tasks.
Tasks have **states** (`todo → doing → done`, or honestly `dropped`) and optional **due dates**.
A small web client at `/` shows the days you kept your pledges as a green grid.

| | |
|---|---|
| **Group number** | Individual project (no partner); study group M666I4 |
| **Members** | Rashad Hummatov |
| **Course** | Modern Software Engineering, Azerbaijan Technical University |
| **Programme / study group** | Engineering Mathematics and Artificial Intelligence / M666I4 |
| **Version** | 1.0.2 |
| **Stack** | Python 3.12, FastAPI, SQLite, pytest, ruff, pip-audit, Docker, GitHub Actions |

## Screenshots

The web client at `/` uses only the public API with the user's key.

![Home: the "all days" grid of kept pledges and the open tasks](docs/screenshots/home.png)

| New pledge | Confirmation | Phone |
|---|---|---|
| <img src="docs/screenshots/new-pledge.png" alt="New pledge form with title, due date chips and notes" width="100%"> | <img src="docs/screenshots/pledged.png" alt="Confirmation: I commit to no phone before 9 tomorrow" width="100%"> | <img src="docs/screenshots/mobile.png" alt="Home screen on a phone" width="220"> |

Demo data made with `scripts/seed_demo.py`. The API itself is documented at `/docs` (Swagger UI).

## Endpoints

All endpoints use the `/v1` prefix. The full contract is in [`docs/openapi.yaml`](docs/openapi.yaml)
and is also served live at `/docs` (Swagger UI) and `/v1/openapi.json`.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/v1/health` | – | Liveness + database check |
| `POST` | `/v1/users` | – | Register, returns your API key **once** |
| `GET` | `/v1/users/me` | key | Who owns this key |
| `GET` | `/v1/tasks` | key | List your tasks (`state`, `due_before`, `due_after`, `overdue`, `limit`, `offset`) |
| `POST` | `/v1/tasks` | key | Create a task |
| `GET` | `/v1/tasks/{id}` | key | Get one task |
| `PATCH` | `/v1/tasks/{id}` | key | Edit fields or change state |
| `DELETE` | `/v1/tasks/{id}` | key | Delete a task |

**State rules:** `todo → doing | done | dropped`, `doing → todo | done | dropped`,
`done → todo`, `dropped → todo`. Anything else returns `409 invalid_transition`.
A due date can't be more than one day in the past, which leaves room for time zones.

**Errors** always look like this, with a matching HTTP status:

```json
{
  "error": {
    "status": 422,
    "code": "validation_failed",
    "message": "The request is not valid.",
    "request_id": "4f1c…",
    "details": [{ "field": "body.title", "message": "String should have at least 1 character" }]
  }
}
```

Codes used: `unauthenticated` (401), `task_not_found` / `not_found` (404), `method_not_allowed` (405),
`invalid_transition` (409), `validation_failed` (422), `rate_limited` (429),
`internal_error` (500), `timeout` (504).

## Project layout

```
src/pledge/        source code (FastAPI app, web client in static/)
tests/             automated tests (pytest)
docs/              openapi.yaml, security-notes.md, slo.md, CHANGELOG.md, dependency-scan.md
scripts/           export_openapi.py, seed_demo.py
.github/workflows/ CI pipeline
Dockerfile, docker-compose.yml, .env.example
```

## Configuration

All configuration comes from environment variables. Nothing secret is stored in the code or the repo.

| Variable | Default | Meaning |
|---|---|---|
| `PLEDGE_KEY_PEPPER` | **required** | Secret (≥ 16 chars) used to hash API keys. The service refuses to start without it. |
| `PLEDGE_PORT` | `8000` | HTTP port (used by the container) |
| `PLEDGE_DB_PATH` | `./data/pledge.db` (`/data/pledge.db` in Docker) | SQLite file location |
| `PLEDGE_RATE_LIMIT_PER_MINUTE` | `120` | Requests per minute per API key / IP |
| `PLEDGE_REGISTER_LIMIT_PER_HOUR` | `10` | Registrations per hour per IP |
| `PLEDGE_REQUEST_TIMEOUT_SECONDS` | `5` | Requests running longer get `504` |
| `PLEDGE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

Generate a pepper:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## Run with Docker (recommended)

One command, with a random pepper generated on the spot:

```bash
docker build -t pledge . && docker run --rm -p 8000:8000 -e PLEDGE_KEY_PEPPER="$(openssl rand -hex 32)" -v pledge-data:/data pledge
```

Or with Compose, after `cp .env.example .env` and setting a real `PLEDGE_KEY_PEPPER` in `.env`:

```bash
docker compose up --build
```

Open <http://localhost:8000> for the web client, or <http://localhost:8000/docs> for the API docs.
Keep the same pepper between restarts, or existing keys stop working.

## Install and run locally (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

export PLEDGE_KEY_PEPPER="$(python -c 'import secrets; print(secrets.token_hex(32))')"
# Windows PowerShell: $env:PLEDGE_KEY_PEPPER = python -c "import secrets; print(secrets.token_hex(32))"
export PYTHONPATH=src                                  # Windows PowerShell: $env:PYTHONPATH="src"
uvicorn --factory pledge.main:create_app_from_env --port 8000 --no-access-log
```

## Test

```bash
pytest --cov                # tests + coverage report
ruff check . && ruff format --check .
pip-audit -r requirements.txt
```

The pipeline (`.github/workflows/ci.yml`) runs on every push and pull request:
**lint**, **tests with coverage** (fails below 90 %), **dependency scan**, then a **Docker build
and smoke test**. Any failing step fails the pipeline.

If you change an endpoint, regenerate the spec, because a test checks that the file matches the service:

```bash
python scripts/export_openapi.py
```

## Getting and using credentials

1. Register (no key needed):

   ```bash
   curl -s -X POST http://localhost:8000/v1/users \
        -H "Content-Type: application/json" -d '{"name": "Aysel"}'
   ```

   The response contains `"api_key": "plg_…"`. **It is shown only once**: the server keeps only a hash.
   (In the web client: enter a name, then copy the key from the screen.)

2. Send it in the `X-API-Key` header:

   ```bash
   KEY=plg_...
   curl -s -X POST http://localhost:8000/v1/tasks -H "X-API-Key: $KEY" \
        -H "Content-Type: application/json" -d '{"title": "cold shower", "due_date": "2026-12-31"}'
   curl -s "http://localhost:8000/v1/tasks?state=todo&state=doing" -H "X-API-Key: $KEY"
   curl -s -X PATCH http://localhost:8000/v1/tasks/<id> -H "X-API-Key: $KEY" \
        -H "Content-Type: application/json" -d '{"state": "done"}'
   ```

3. In Swagger UI (`/docs`) click **Authorize** and paste the key.

A lost key can't be recovered. Register again to get a new one.

## Observability

- Logs go to stdout as one JSON object per line, e.g.
  `{"ts": "...", "level": "INFO", "msg": "request", "request_id": "...", "method": "GET", "path": "/v1/tasks", "status": 200, "duration_ms": 3.1, "user_id": "..."}`
- Every response has an `X-Request-ID` header. Send your own to trace a request.
- `GET /v1/health` → `200 {"status":"ok",...}` or `503` if the database is unreachable.
- SLOs and resilience measures: [`docs/slo.md`](docs/slo.md). Security: [`docs/security-notes.md`](docs/security-notes.md).

## Workflow

`main` is protected: after the initial setup commit, every change goes through a pull request
with a review and a green pipeline. This is an individual project, so each pull request is reviewed
by the author with the checklist in the pull request template, and the review is left as a comment.
Releases are tagged `vX.Y.Z` and described in [`docs/CHANGELOG.md`](docs/CHANGELOG.md).
See [`docs/workflow.md`](docs/workflow.md).
