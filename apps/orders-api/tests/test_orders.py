import pytest
from fastapi.testclient import TestClient

from app import payments
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as c:  # runs lifespan startup/shutdown
        yield c


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_readyz(client):
    assert client.get("/readyz").status_code == 200


def test_create_order_success(client, monkeypatch):
    async def fake_charge(*_args, **_kwargs):
        return "txn_test"

    monkeypatch.setattr(payments, "charge", fake_charge)
    resp = client.post("/orders", json={"item": "book", "quantity": 2, "amount": 30.5})
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "confirmed"
    assert body["transaction_id"] == "txn_test"
    assert client.get(f"/orders/{body['id']}").status_code == 200


def test_create_order_payment_failure(client, monkeypatch):
    async def failing_charge(*_args, **_kwargs):
        raise payments.PaymentError("boom")

    monkeypatch.setattr(payments, "charge", failing_charge)
    resp = client.post("/orders", json={"item": "book", "quantity": 1, "amount": 10})
    assert resp.status_code == 502


def test_validation_error(client):
    resp = client.post("/orders", json={"item": "", "quantity": 0, "amount": -5})
    assert resp.status_code == 422


def test_order_not_found(client):
    assert client.get("/orders/does-not-exist").status_code == 404


def test_metrics_exposed(client):
    client.get("/healthz")
    text = client.get("/metrics").text
    assert "http_requests_total" in text
    assert "http_request_duration_seconds" in text


def test_debug_endpoint_disabled_by_default(client):
    assert client.post("/debug/leak?mb=1").status_code == 404
