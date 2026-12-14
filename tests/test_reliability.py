import json
import logging
import time

import pytest

from conftest import assert_error, register
from pledge import __version__, repo
from pledge.logs import JsonFormatter
from pledge.ratelimit import RateLimiter

# ---------- health ----------


def test_health(client):
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "database": "ok"}


def test_health_reports_broken_database(client, monkeypatch):
    monkeypatch.setattr(client.app.state.db, "ping", lambda: False)
    response = client.get("/v1/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"


def test_ping_fails_for_unopenable_database(tmp_path):
    from pledge.db import Database

    assert Database(str(tmp_path)).ping() is False  # a folder is not a database


# ---------- errors never crash the service ----------


def test_unexpected_error_returns_500_and_service_keeps_running(client, auth, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(repo, "list_tasks", boom)
    error = assert_error(client.get("/v1/tasks", headers=auth), 500, "internal_error")
    assert "disk on fire" not in error["message"]  # no internals leaked
    assert client.get("/v1/health").status_code == 200


def test_unknown_route_and_method(client):
    assert_error(client.get("/v1/nothing"), 404, "not_found")
    assert_error(client.put("/v1/health"), 405, "method_not_allowed")


# ---------- request IDs and headers ----------


def test_request_id_is_echoed_or_generated(client):
    assert (
        client.get("/v1/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"]
        == "abc-123"
    )
    generated = client.get("/v1/health", headers={"X-Request-ID": "bad id\n"}).headers[
        "X-Request-ID"
    ]
    assert generated != "bad id\n" and len(generated) == 32


def test_security_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


# ---------- rate limiting ----------


def test_rate_limiter_refills():
    now = [0.0]
    limiter = RateLimiter(capacity=2, period=60, clock=lambda: now[0])
    assert limiter.hit("k")[0] and limiter.hit("k")[0]
    allowed, retry = limiter.hit("k")
    assert not allowed and retry == pytest.approx(30)
    assert limiter.hit("other")[0]  # buckets are per key
    now[0] = 30.0
    assert limiter.hit("k")[0]


def test_rate_limiter_prunes_idle_buckets(monkeypatch):
    import pledge.ratelimit as rl

    monkeypatch.setattr(rl, "_MAX_BUCKETS", 3)
    now = [0.0]
    limiter = RateLimiter(capacity=1, period=1, clock=lambda: now[0])
    for i in range(3):
        limiter.hit(f"k{i}")
    now[0] = 100.0
    limiter.hit("new")
    assert len(limiter._buckets) <= 3


def test_api_rate_limit_returns_429(make_client):
    client = make_client(rate_limit_per_minute=3)
    auth = register(client)
    for _ in range(3):
        assert client.get("/v1/tasks", headers=auth).status_code == 200
    response = client.get("/v1/tasks", headers=auth)
    assert_error(response, 429, "rate_limited")
    assert int(response.headers["Retry-After"]) >= 1
    assert client.get("/v1/health").status_code == 200  # health is never limited


def test_registration_rate_limit(make_client):
    client = make_client(register_limit_per_hour=2)
    register(client, "a")
    register(client, "b")
    assert_error(client.post("/v1/users", json={"name": "c"}), 429, "rate_limited")


# ---------- timeout ----------


def test_slow_request_times_out_with_504(client, auth, monkeypatch):
    from dataclasses import replace

    state = client.app.state
    state.settings = replace(state.settings, request_timeout_seconds=0.1)
    real = repo.list_tasks

    def slow(*args, **kwargs):
        time.sleep(0.3)
        return real(*args, **kwargs)

    monkeypatch.setattr(repo, "list_tasks", slow)
    assert_error(client.get("/v1/tasks", headers=auth), 504, "timeout")


# ---------- structured logs ----------


def test_json_log_format():
    record = logging.LogRecord("pledge", logging.INFO, __file__, 1, "request", None, None)
    record.fields = {"status": 200, "path": "/v1/health"}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["msg"] == "request" and entry["status"] == 200 and entry["level"] == "INFO"


def test_json_log_includes_exception():
    try:
        raise ValueError("x")
    except ValueError:
        import sys

        record = logging.LogRecord(
            "pledge", logging.ERROR, __file__, 1, "fail", None, sys.exc_info()
        )
    assert "ValueError" in json.loads(JsonFormatter().format(record))["exc"]


def test_requests_are_logged_as_json(client, caplog):
    caplog.set_level(logging.INFO, logger="pledge")
    client.get("/v1/health")
    access = [json.loads(JsonFormatter().format(r)) for r in caplog.records if r.msg == "request"]
    assert access and access[-1]["path"] == "/v1/health" and "duration_ms" in access[-1]
