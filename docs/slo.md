# Service level objectives

Measured over a rolling 30-day window, from the structured access logs the service writes
(one JSON line per request with `status` and `duration_ms`). `/v1/health` is excluded.

## SLO 1: Availability, 99.5 %

**At least 99.5 % of API requests return a non-5xx response.**
`429` and other `4xx` count as success, because they are the service working as designed.

*Why:* Pledge is a personal to-do tool, not a payment system. If it is down for a short while,
people lose a few minutes, not money. 99.5 % allows about 3.6 hours of failure per month, which
is realistic for one container with a SQLite file and no on-call team. A stricter goal (99.9 %)
would need several replicas and a shared database, which is out of scope.

*How we measure:* `1 − count(status >= 500) / count(all)` over the access logs.
The container `HEALTHCHECK` and `GET /v1/health` (which also pings the database) let a platform
restart the service when it stops answering.

## SLO 2: Latency, 95 % under 300 ms

**95 % of API requests finish in under 300 ms, measured at the server (`duration_ms`).**

*Why:* Ticking off a task should feel instant. About 100 ms feels immediate and 300 ms is still
smooth for a tap. Every endpoint is a single indexed SQLite query on a small data set, so in tests
requests take only a few milliseconds; 300 ms leaves room for slow disks and busy hosts. We use the
95th percentile instead of the average, so a few slow requests do not hide behind many fast ones.

*How we measure:* the 95th percentile of `duration_ms` in the access logs.

## Error budget

If one month uses up the budget (0.5 % of requests failed, or p95 above 300 ms), the team stops
feature work and fixes reliability first.

## Resilience measures that support these goals

| Measure | Where | Effect |
|---|---|---|
| Request timeout (default 5 s) | `middleware.py` | A stuck request returns `504` instead of holding a worker forever. |
| Rate limiting (token bucket) | `ratelimit.py`, `middleware.py` | One noisy client cannot slow the service for everyone; returns `429` with `Retry-After`. |
| SQLite `busy_timeout` and WAL mode | `db.py` | Concurrent reads and writes wait briefly instead of failing at once. |
| Catch-all error handler | `middleware.py`, `errors.py` | An unexpected exception becomes a `500` JSON error; the process keeps running. |
| Health check | `GET /v1/health`, Docker `HEALTHCHECK` | Reports `503` when the database is unreachable, so the platform can restart the service. |
