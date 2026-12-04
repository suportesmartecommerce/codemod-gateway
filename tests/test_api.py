import json
from pathlib import Path

from fastapi.testclient import TestClient

from codemod_gateway.api.app import create_app
from tests.conftest import valid_output

REQUEST = json.loads((Path(__file__).parents[1] / "examples/request.json").read_text())


def client(make_service, outputs, **kw):
    return TestClient(create_app(make_service(outputs, **kw)))


def test_generate_ok(make_service):
    r = client(make_service, [valid_output()]).post("/v1/migrations:generate", json=REQUEST)
    assert r.status_code == 200
    body = r.json()
    assert body["result"]["schema_version"] == "1.0"
    assert "prompt" not in json.dumps(body).replace("prompt_version", "")


def test_generate_rejects_malformed(make_service):
    r = client(make_service, ['{"files": []}']).post("/v1/migrations:generate", json=REQUEST)
    assert r.status_code == 422
    assert r.json()["error"] == "schema_violation"
    assert r.json()["violations"]


def test_not_in_pilot(make_service):
    c = client(make_service, [valid_output()], teams=("other",))
    assert c.post("/v1/migrations:generate", json=REQUEST).status_code == 403


def test_unknown_request_fields_rejected(make_service):
    c = client(make_service, [valid_output()])
    r = c.post("/v1/migrations:generate", json={**REQUEST, "prompt_override": "x"})
    assert r.status_code == 422


def test_metrics_and_health(make_service):
    c = client(make_service, [valid_output()])
    c.post("/v1/migrations:generate", json=REQUEST)
    assert c.get("/v1/metrics").json()["accepted"] == 1
    assert c.get("/v1/health").json()["pinned_prompt_version"] == "ref-1"
    assert c.get("/v1/contract").json()["title"] == "ChangeSet v1"
