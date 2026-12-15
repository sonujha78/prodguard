import pytest
from fastapi.testclient import TestClient

from app import actions, main


class FakeK8s:
    def __init__(self):
        self.posts = []

    async def get_json(self, path, params=None):
        if path.endswith("/cronjobs/postgres-backup"):
            return {
                "metadata": {"uid": "u1"},
                "spec": {"jobTemplate": {"metadata": {"labels": {}}, "spec": {"template": {"spec": {}}}}},
            }
        if path.endswith("/pods"):
            return {
                "items": [
                    {
                        "metadata": {"name": "orders-api-1"},
                        "status": {"phase": "Running", "containerStatuses": [{"ready": True, "restartCount": 0}]},
                    }
                ]
            }
        raise AssertionError(f"unexpected path {path}")

    async def get_text(self, path, params=None):
        return 'plain line\n{"level": "ERROR", "message": "payment failed"}\n'

    async def post_json(self, path, body):
        self.posts.append((path, body))
        return {}


def payload(name, status="firing"):
    return {"status": status, "alerts": [{"status": status, "labels": {"alertname": name}}]}


def first(resp):
    return resp.json()["processed"][0]


@pytest.fixture()
def client():
    main.state.k8s = FakeK8s()
    main.state.policy = actions.Policy(cooldown_seconds=1800, max_per_hour=6)
    main.state.dry_run = False
    return TestClient(main.app)


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_unknown_alert_is_ignored(client):
    r = first(client.post("/alerts", json=payload("SomethingElse")))
    assert r["outcome"] == "ignored"
    assert main.state.k8s.posts == []


def test_resolved_alert_is_ignored(client):
    r = first(client.post("/alerts", json=payload("PostgresBackupStale", status="resolved")))
    assert r["outcome"] == "ignored"
    assert main.state.k8s.posts == []


def test_backup_creates_job_owned_by_cronjob(client):
    r = first(client.post("/alerts", json=payload("PostgresBackupStale")))
    assert r["outcome"] == "done"
    path, body = main.state.k8s.posts[0]
    assert path == "/apis/batch/v1/namespaces/data/jobs"
    assert body["metadata"]["name"].startswith("backup-auto-")
    assert body["metadata"]["ownerReferences"][0]["uid"] == "u1"


def test_cooldown_blocks_second_run(client):
    assert first(client.post("/alerts", json=payload("PostgresBackupStale")))["outcome"] == "done"
    second = first(client.post("/alerts", json=payload("PostgresBackupStale")))
    assert second["outcome"] == "skipped" and second["detail"] == "cooldown"
    assert len(main.state.k8s.posts) == 1


def test_dry_run_does_not_create_job(client):
    main.state.dry_run = True
    r = first(client.post("/alerts", json=payload("PostgresBackupStale")))
    assert r["outcome"] == "done" and "would_create_job" in r["detail"]
    assert main.state.k8s.posts == []


def test_diagnostics_reports_errors(client):
    r = first(client.post("/alerts", json=payload("OrdersErrorBudgetBurnFast")))
    assert r["outcome"] == "done"
    assert "payment failed" in str(r["detail"]["errors"])


def test_hourly_limit(client):
    main.state.policy = actions.Policy(cooldown_seconds=0, max_per_hour=1)
    assert first(client.post("/alerts", json=payload("PostgresBackupStale")))["outcome"] == "done"
    r = first(client.post("/alerts", json=payload("OrdersDatabaseErrors")))
    assert r["outcome"] == "skipped" and r["detail"] == "hourly-limit"
