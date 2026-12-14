from conftest import assert_error, register
from pledge.auth import KEY_PREFIX, hash_api_key


def test_register_returns_key_once_and_key_works(client):
    response = client.post("/v1/users", json={"name": "  Aysel  "})
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Aysel"
    assert body["api_key"].startswith(KEY_PREFIX)

    me = client.get("/v1/users/me", headers={"X-API-Key": body["api_key"]})
    assert me.status_code == 200
    assert me.json() == {"id": body["id"], "name": "Aysel", "created_at": body["created_at"]}
    assert "api_key" not in me.json()


def test_keys_are_unique(client):
    assert register(client, "a") != register(client, "b")


def test_key_is_stored_only_as_hash(client, settings):
    key = register(client)["X-API-Key"]
    conn = client.app.state.db.connect()
    stored = [row[0] for row in conn.execute("SELECT key_hash FROM users")]
    conn.close()
    assert key not in stored
    assert hash_api_key(key, settings.key_pepper) in stored


def test_hash_depends_on_pepper():
    assert hash_api_key("plg_x", "pepper-one-123456") != hash_api_key("plg_x", "pepper-two-123456")


def test_register_validation(client):
    for payload in ({}, {"name": ""}, {"name": "   "}, {"name": "x" * 41}, {"name": 5}):
        assert_error(client.post("/v1/users", json=payload), 422, "validation_failed")


def test_register_rejects_unknown_fields(client):
    error = assert_error(
        client.post("/v1/users", json={"name": "a", "admin": True}), 422, "validation_failed"
    )
    assert error["details"][0]["field"] == "body.admin"


def test_missing_key_is_401(client):
    response = client.get("/v1/tasks")
    assert_error(response, 401, "unauthenticated")
    assert "X-API-Key" in response.headers["WWW-Authenticate"]


def test_wrong_key_is_401(client, auth):
    assert_error(
        client.get("/v1/users/me", headers={"X-API-Key": "plg_wrong"}), 401, "unauthenticated"
    )
