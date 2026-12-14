from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pledge.config import Settings
from pledge.main import create_app

TEST_PEPPER = "test-pepper-not-a-real-secret"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(key_pepper=TEST_PEPPER, db_path=str(tmp_path / "test.db"))


@pytest.fixture
def make_client(settings) -> Iterator[Callable[..., TestClient]]:
    """Build a client, optionally overriding settings: make_client(rate_limit_per_minute=2)."""
    clients: list[TestClient] = []

    def factory(**overrides) -> TestClient:
        app: FastAPI = create_app(replace(settings, **overrides))
        client = TestClient(app, raise_server_exceptions=False)
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.close()


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def register(client: TestClient, name: str = "aysel") -> dict[str, str]:
    """Register a user and return the auth headers for them."""
    response = client.post("/v1/users", json={"name": name})
    assert response.status_code == 201, response.text
    return {"X-API-Key": response.json()["api_key"]}


@pytest.fixture
def auth(client) -> dict[str, str]:
    return register(client)


def assert_error(response, status: int, code: str) -> dict:
    """Every error must have the same documented shape."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert error["status"] == status
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error
