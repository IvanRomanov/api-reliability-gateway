import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.main import create_app


def signed_headers(payload: dict, secret: str) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(payload, separators=(",", ":")).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return body, {"Content-Type": "application/json", "X-Signature": signature}


def test_accepts_valid_event_and_returns_it(tmp_path):
    secret = "test-secret"
    client = TestClient(create_app(str(tmp_path / "events.db"), secret))
    payload = {"event_id": "evt-1", "event_type": "order.created", "data": {"order": 42}}
    body, headers = signed_headers(payload, secret)

    response = client.post("/webhooks/events", content=body, headers=headers)
    assert response.status_code == 202
    assert response.json()["duplicate"] is False
    assert client.get("/webhooks/events/evt-1").json()["payload"]["data"]["order"] == 42


def test_duplicate_event_is_idempotent(tmp_path):
    secret = "test-secret"
    client = TestClient(create_app(str(tmp_path / "events.db"), secret))
    payload = {"event_id": "evt-2", "event_type": "invoice.paid", "data": {}}
    body, headers = signed_headers(payload, secret)

    assert client.post("/webhooks/events", content=body, headers=headers).json()["duplicate"] is False
    assert client.post("/webhooks/events", content=body, headers=headers).json()["duplicate"] is True


def test_rejects_invalid_signature(tmp_path):
    client = TestClient(create_app(str(tmp_path / "events.db"), "correct-secret"))
    response = client.post(
        "/webhooks/events",
        json={"event_id": "evt-3", "event_type": "test", "data": {}},
        headers={"X-Signature": "sha256=invalid"},
    )
    assert response.status_code == 401
