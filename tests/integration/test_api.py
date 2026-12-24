import pytest
from fastapi.testclient import TestClient

from task_queue.api import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as c:
        yield c


def test_lifecycle(client):
    response = client.post("/api/jobs", json={"task": "slug", "text": "Hi!"})
    assert response.status_code == 202
    job = response.json()
    claim = client.post("/internal/claim", json={"name": "test"}).json()
    assert claim["id"] == job["id"]
    overview = client.get("/api/overview").json()
    assert "lease" not in overview["jobs"][0]
    assert overview["active"]["test"] == job["id"]
    path = "/internal/finish/" + job["id"]
    report = {"lease": claim["lease"], "result": "hi"}
    assert client.post(path, json=report).status_code == 200
    assert client.post(path, json=report).status_code == 409
    assert client.get("/api/jobs/" + job["id"]).json()["result"] == "hi"


def test_validation(client):
    assert client.get("/ui/").status_code == 200
    assert client.get("/api/jobs/unknown").status_code == 404
    assert client.post("/api/jobs", json={"task": "other", "text": "x"}).status_code == 422
    assert client.post("/api/jobs", json={"task": "slug", "text": "x", "duration": 16}).status_code == 422


def test_key_conflict(client):
    headers = {"Idempotency-Key": "invoice-42"}
    body = {"task": "analyze", "text": "One"}
    assert client.post("/api/jobs", json=body, headers=headers).status_code == 202
    body["text"] = "Two"
    assert client.post("/api/jobs", json=body, headers=headers).status_code == 409
