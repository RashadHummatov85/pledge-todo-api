# Security notes

Pledge stores short personal commitments for several users. The main assets are each user's tasks
and API keys. The main threats are someone reading or changing another person's tasks, stolen keys,
abuse of the public endpoints, and vulnerable dependencies.

## Risks and measures

| Risk | What we did |
|---|---|
| **Access to another user's tasks** (broken object-level authorization) | Every task query includes `owner_id = <current user>` in SQL (`repo.py`). A task owned by someone else gives `404`, the same as a task that does not exist, so IDs do not reveal whether a task exists. Tests cover reading, editing and deleting across users (`test_users_cannot_see_or_touch_each_others_tasks`). Task IDs are random UUIDs, not counters. |
| **Unauthenticated access** | All `/v1/tasks*` and `/v1/users/me` routes depend on `current_user`, which requires a valid `X-API-Key` header and returns `401` otherwise. Only `GET /v1/health` and `POST /v1/users` are public. A test checks that every other operation in the OpenAPI spec declares the API-key scheme. |
| **Stolen database leaks keys** | Keys have 256 bits of randomness (`secrets.token_urlsafe(32)`). Only an HMAC-SHA256 of the key is stored, keyed with `PLEDGE_KEY_PEPPER`, which lives in the environment, not in the database. The plain key is shown once at registration. |
| **Secrets in the repository** | No secret has a default value. The service refuses to start without `PLEDGE_KEY_PEPPER` (min. 16 characters). `.env` is ignored by git and Docker; `.env.example` holds only placeholders. Tests use an obviously fake pepper. |
| **Injection** | All SQL uses bound parameters. Column names in dynamic `UPDATE`/`WHERE` clauses come from fixed code, never from input. Input is validated by Pydantic: lengths, types, enums, dates, and unknown fields are rejected (`extra="forbid"`), so a client cannot set `owner_id` or `completed_at`. |
| **Cross-site scripting in the web client** | The client renders user text with `textContent` only. A strict `Content-Security-Policy` (no inline scripts, `default-src 'self'`) is sent for the web pages, plus `X-Content-Type-Options`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer` on every response. |
| **Brute force and abuse** | Token-bucket rate limiting: 120 requests/min per API key (or IP), and 10 registrations/hour per IP. Over the limit the API returns `429` with `Retry-After`. Request bodies are bounded by field length limits. |
| **Information leakage in errors** | Unexpected exceptions are logged with a request ID but the client gets a generic `500 internal_error`. Logs never contain API keys; rate-limit buckets use a truncated SHA-256 of the key. |
| **Vulnerable dependencies** | `pip-audit` runs in CI on every push and pull request and fails the pipeline on any known vulnerability. Versions are pinned. Results are recorded in `dependency-scan.md`. |
| **Container hardening** | Slim base image, runs as an unprivileged user (UID 10001), only `/data` is writable, configuration comes from environment variables. |

## Known limits (accepted for this project)

- **No TLS in the app itself.** In a real deployment the service must sit behind HTTPS
  (a reverse proxy or the cloud platform's load balancer); otherwise keys travel in clear text.
- **No key rotation or revocation endpoint.** A user who leaks a key must ask an operator to
  delete the user row. This would be the next feature to add.
- **The web client keeps the key in `localStorage`.** CSP lowers the XSS risk, but an
  `HttpOnly` cookie session would be safer for a browser-first product.
- **Rate limits are in memory**, so they reset on restart and are per instance. With several
  instances a shared store (e.g. Redis) would be needed.
- **SQLite** is fine for one instance; it is not meant for many concurrent writers.
