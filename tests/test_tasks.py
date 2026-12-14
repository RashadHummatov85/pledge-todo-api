from datetime import timedelta

import pytest

from conftest import assert_error, register
from pledge import repo


def create(client, auth, **fields):
    response = client.post("/v1/tasks", json={"title": "cold shower", **fields}, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def days(n: int) -> str:
    return (repo.utc_today() + timedelta(days=n)).isoformat()


# ---------- create / read ----------


def test_create_task(client, auth):
    response = client.post(
        "/v1/tasks", json={"title": " read 10 pages ", "due_date": days(3)}, headers=auth
    )
    assert response.status_code == 201
    task = response.json()
    assert response.headers["Location"] == f"/v1/tasks/{task['id']}"
    assert task["title"] == "read 10 pages"
    assert task["state"] == "todo"
    assert task["due_date"] == days(3)
    assert task["overdue"] is False
    assert task["completed_at"] is None


def test_get_task(client, auth):
    task = create(client, auth, notes="before 8am")
    response = client.get(f"/v1/tasks/{task['id']}", headers=auth)
    assert response.status_code == 200
    assert response.json() == task


def test_unknown_task_is_404(client, auth):
    assert_error(client.get("/v1/tasks/does-not-exist", headers=auth), 404, "task_not_found")


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 121},
        {"title": "ok", "notes": "n" * 1001},
        {"title": "ok", "due_date": "not-a-date"},
        {"title": "ok", "state": "done"},
        {"title": ["list"]},
    ],
)
def test_create_validation(client, auth, payload):
    assert_error(client.post("/v1/tasks", json=payload, headers=auth), 422, "validation_failed")


def test_due_date_in_past_rejected_but_yesterday_allowed(client, auth):
    error = assert_error(
        client.post("/v1/tasks", json={"title": "a", "due_date": days(-2)}, headers=auth),
        422,
        "validation_failed",
    )
    assert error["details"][0]["field"] == "body.due_date"
    create(client, auth, due_date=days(-1))


def test_malformed_json(client, auth):
    response = client.post(
        "/v1/tasks", content="{", headers={**auth, "Content-Type": "application/json"}
    )
    assert_error(response, 422, "validation_failed")


# ---------- update / state machine ----------


def test_edit_fields(client, auth):
    task = create(client, auth, notes="x", due_date=days(2))
    response = client.patch(
        f"/v1/tasks/{task['id']}",
        json={"title": "ice bath", "notes": None, "due_date": None},
        headers=auth,
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["title"], body["notes"], body["due_date"]) == ("ice bath", None, None)


def test_partial_update_keeps_other_fields(client, auth):
    task = create(client, auth, notes="keep me")
    body = client.patch(f"/v1/tasks/{task['id']}", json={"title": "new"}, headers=auth).json()
    assert body["notes"] == "keep me"


@pytest.mark.parametrize(
    "payload", [{"title": None}, {"title": ""}, {"due_date": days(-5)}, {"color": "red"}]
)
def test_update_validation(client, auth, payload):
    task = create(client, auth)
    assert_error(
        client.patch(f"/v1/tasks/{task['id']}", json=payload, headers=auth),
        422,
        "validation_failed",
    )


def test_full_lifecycle(client, auth):
    task_id = create(client, auth)["id"]

    def move(state):
        return client.patch(f"/v1/tasks/{task_id}", json={"state": state}, headers=auth)

    assert move("doing").json()["state"] == "doing"
    done = move("done").json()
    assert done["state"] == "done" and done["completed_at"] is not None
    assert move("done").status_code == 200  # same state is idempotent
    reopened = move("todo").json()
    assert reopened["state"] == "todo" and reopened["completed_at"] is None
    assert move("dropped").json()["state"] == "dropped"
    assert move("todo").json()["state"] == "todo"


@pytest.mark.parametrize(
    ("path", "target"),
    [(["done"], "doing"), (["done"], "dropped"), (["dropped"], "doing"), (["dropped"], "done")],
)
def test_invalid_transitions_are_409(client, auth, path, target):
    task_id = create(client, auth)["id"]
    for state in path:
        client.patch(f"/v1/tasks/{task_id}", json={"state": state}, headers=auth)
    response = client.patch(f"/v1/tasks/{task_id}", json={"state": target}, headers=auth)
    assert_error(response, 409, "invalid_transition")


def test_update_unknown_task(client, auth):
    assert_error(
        client.patch("/v1/tasks/nope", json={"title": "x"}, headers=auth), 404, "task_not_found"
    )


# ---------- delete ----------


def test_delete(client, auth):
    task_id = create(client, auth)["id"]
    response = client.delete(f"/v1/tasks/{task_id}", headers=auth)
    assert response.status_code == 204 and response.content == b""
    assert_error(client.get(f"/v1/tasks/{task_id}", headers=auth), 404, "task_not_found")
    assert_error(client.delete(f"/v1/tasks/{task_id}", headers=auth), 404, "task_not_found")


# ---------- list, filters, pagination ----------


def test_list_filters(client, auth):
    a = create(client, auth, title="a", due_date=days(1))
    b = create(client, auth, title="b", due_date=days(5))
    c = create(client, auth, title="c")
    client.patch(f"/v1/tasks/{b['id']}", json={"state": "done"}, headers=auth)

    def ids(query):
        response = client.get(f"/v1/tasks{query}", headers=auth)
        assert response.status_code == 200, response.text
        return [t["id"] for t in response.json()["items"]]

    assert ids("") == [a["id"], b["id"], c["id"]]  # by due date, undated last
    assert ids("?state=done") == [b["id"]]
    assert ids("?state=todo&state=done") == [a["id"], b["id"], c["id"]]
    assert ids(f"?due_before={days(2)}") == [a["id"]]
    assert ids(f"?due_after={days(2)}") == [b["id"]]


def test_overdue(client, auth):
    late = create(client, auth, due_date=days(-1))
    create(client, auth, due_date=days(1))
    done_late = create(client, auth, due_date=days(-1))
    client.patch(f"/v1/tasks/{done_late['id']}", json={"state": "done"}, headers=auth)

    assert late["overdue"] is True
    items = client.get("/v1/tasks?overdue=true", headers=auth).json()["items"]
    assert [t["id"] for t in items] == [late["id"]]


def test_pagination(client, auth):
    for i in range(5):
        create(client, auth, title=f"t{i}")
    page = client.get("/v1/tasks?limit=2&offset=2", headers=auth).json()
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 2)
    assert [t["title"] for t in page["items"]] == ["t2", "t3"]


@pytest.mark.parametrize(
    "query",
    [
        "?limit=0",
        "?limit=101",
        "?offset=-1",
        "?state=nope",
        "?due_before=x",
        f"?due_after={days(5)}&due_before={days(1)}",
    ],
)
def test_list_validation(client, auth, query):
    assert_error(client.get(f"/v1/tasks{query}", headers=auth), 422, "validation_failed")


# ---------- per-user access ----------


def test_users_cannot_see_or_touch_each_others_tasks(client):
    alice = register(client, "alice")
    bob = register(client, "bob")
    task_id = create(client, alice)["id"]

    assert client.get("/v1/tasks", headers=bob).json()["total"] == 0
    for method, kwargs in [
        ("get", {}),
        ("patch", {"json": {"title": "hacked"}}),
        ("delete", {}),
    ]:
        response = client.request(method, f"/v1/tasks/{task_id}", headers=bob, **kwargs)
        assert_error(response, 404, "task_not_found")

    assert client.get(f"/v1/tasks/{task_id}", headers=alice).json()["title"] == "cold shower"
