import json
import logging
import os
import sys
import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from app import actions
from app.k8s import K8s

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("remediator")

ACTIONS_TOTAL = Counter(
    "remediation_actions_total", "Remediation outcomes.", ["alert", "action", "outcome"]
)

# Allow-list: only these alerts may trigger anything, and only these actions exist.
ACTION_MAP = {
    "PostgresBackupStale": "trigger_backup",
    "OrdersErrorBudgetBurnFast": "collect_diagnostics",
    "OrdersDatabaseErrors": "collect_diagnostics",
}


class State:
    def __init__(self) -> None:
        self.k8s = K8s()
        self.policy = actions.Policy(
            cooldown_seconds=int(os.getenv("COOLDOWN_SECONDS", "1800")),
            max_per_hour=int(os.getenv("MAX_ACTIONS_PER_HOUR", "6")),
        )
        self.dry_run = os.getenv("DRY_RUN", "false").lower() in ("1", "true", "yes")
        self.diag_namespaces = os.getenv("DIAG_NAMESPACES", "apps,data").split(",")


state = State()
app = FastAPI(title="remediator")


def audit(event: str, **fields) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    log.info(json.dumps({"time": stamp, "event": event, **fields}))


async def process(alert: dict) -> dict:
    name = alert.get("labels", {}).get("alertname", "unknown")
    if alert.get("status") != "firing":
        return {"alert": name, "outcome": "ignored", "detail": "not firing"}
    action = ACTION_MAP.get(name)
    if not action:
        return {"alert": name, "outcome": "ignored", "detail": "no allow-listed action"}

    allowed, reason = state.policy.allow(name)
    if not allowed:
        ACTIONS_TOTAL.labels(name, action, "skipped").inc()
        audit("skipped", alert=name, action=action, reason=reason)
        return {"alert": name, "action": action, "outcome": "skipped", "detail": reason}

    try:
        result = await actions.run(action, state.k8s, state.dry_run, state.diag_namespaces)
    except Exception as exc:
        ACTIONS_TOTAL.labels(name, action, "error").inc()
        audit("error", alert=name, action=action, error=f"{exc.__class__.__name__}: {exc}")
        return {"alert": name, "action": action, "outcome": "error", "detail": exc.__class__.__name__}

    state.policy.record(name)
    ACTIONS_TOTAL.labels(name, action, "done").inc()
    audit("done", alert=name, action=action, dry_run=state.dry_run, result=result)
    return {"alert": name, "action": action, "outcome": "done", "detail": result}


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz():
    return {"status": "ready"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/alerts")
async def alerts(request: Request):
    """Alertmanager webhook. Always answers 200 so a failed action never causes a retry storm."""
    payload = await request.json()
    results = [await process(a) for a in payload.get("alerts", [])]
    return {"processed": results}
