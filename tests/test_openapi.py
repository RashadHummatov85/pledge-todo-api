"""The committed spec in docs/openapi.yaml must match what the service serves."""

from pathlib import Path

import yaml

SPEC = Path(__file__).resolve().parents[1] / "docs" / "openapi.yaml"


def test_committed_spec_matches_running_service(client):
    committed = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    served = client.get("/v1/openapi.json").json()
    assert committed == served, "Run `python scripts/export_openapi.py` and commit the result."


def test_every_path_is_versioned(client):
    paths = client.get("/v1/openapi.json").json()["paths"]
    assert paths and all(p.startswith("/v1/") for p in paths)


def test_protected_operations_declare_api_key(client):
    paths = client.get("/v1/openapi.json").json()["paths"]
    for path, operations in paths.items():
        for method, op in operations.items():
            public = path == "/v1/health" or (path == "/v1/users" and method == "post")
            assert ("security" in op) != public, f"{method.upper()} {path}"
