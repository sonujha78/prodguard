import time

JOB_LABEL = {"app.kubernetes.io/managed-by": "remediator"}


class Policy:
    """Guard rails: one run per alert per cooldown window, plus a global hourly cap."""

    def __init__(self, cooldown_seconds: int = 1800, max_per_hour: int = 6) -> None:
        self.cooldown = cooldown_seconds
        self.max_per_hour = max_per_hour
        self._last: dict[str, float] = {}
        self._recent: list[float] = []

    def allow(self, key: str) -> tuple[bool, str]:
        now = time.time()
        self._recent = [t for t in self._recent if now - t < 3600]
        last = self._last.get(key)
        if last is not None and now - last < self.cooldown:
            return False, "cooldown"
        if len(self._recent) >= self.max_per_hour:
            return False, "hourly-limit"
        return True, "ok"

    def record(self, key: str) -> None:
        now = time.time()
        self._last[key] = now
        self._recent.append(now)


async def trigger_backup(k8s, dry_run: bool) -> dict:
    """Create a Job from the postgres-backup CronJob, like `kubectl create job --from=cronjob/...`."""
    cj = await k8s.get_json("/apis/batch/v1/namespaces/data/cronjobs/postgres-backup")
    template = cj["spec"]["jobTemplate"]
    name = f"backup-auto-{int(time.time())}"
    if dry_run:
        return {"would_create_job": name}
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": "data",
            "labels": {**template.get("metadata", {}).get("labels", {}), **JOB_LABEL},
            "annotations": {"cronjob.kubernetes.io/instantiate": "auto"},
            "ownerReferences": [
                {
                    "apiVersion": "batch/v1",
                    "kind": "CronJob",
                    "name": "postgres-backup",
                    "uid": cj["metadata"]["uid"],
                    "controller": True,
                }
            ],
        },
        "spec": template["spec"],
    }
    await k8s.post_json("/apis/batch/v1/namespaces/data/jobs", job)
    return {"created_job": name}


async def collect_diagnostics(k8s, namespaces: list[str], tail: int = 200, max_errors: int = 8) -> dict:
    """Read-only triage bundle: pod health plus the latest ERROR log lines of the app pods."""
    pods_by_ns: dict[str, list[dict]] = {}
    for ns in namespaces:
        items = (await k8s.get_json(f"/api/v1/namespaces/{ns}/pods")).get("items", [])
        rows = []
        for p in items:
            status = p.get("status", {})
            cs = status.get("containerStatuses", [])
            rows.append(
                {
                    "pod": p["metadata"]["name"],
                    "phase": status.get("phase"),
                    "ready": bool(cs) and all(c.get("ready") for c in cs),
                    "restarts": sum(c.get("restartCount", 0) for c in cs),
                }
            )
        pods_by_ns[ns] = rows

    errors: dict[str, list[str]] = {}
    for row in pods_by_ns.get("apps", []):
        if not row["pod"].startswith(("orders-api", "payments-svc")):
            continue
        try:
            text = await k8s.get_text(
                f"/api/v1/namespaces/apps/pods/{row['pod']}/log",
                {"tailLines": tail, "container": "app"},
            )
        except Exception as exc:
            errors[row["pod"]] = [f"log fetch failed: {exc.__class__.__name__}"]
            continue
        lines = [ln[:300] for ln in text.splitlines() if '"ERROR"' in ln]
        if lines:
            errors[row["pod"]] = lines[-max_errors:]
    return {"pods": pods_by_ns, "errors": errors}


async def run(action: str, k8s, dry_run: bool, namespaces: list[str]) -> dict:
    if action == "trigger_backup":
        return await trigger_backup(k8s, dry_run)
    if action == "collect_diagnostics":
        return await collect_diagnostics(k8s, namespaces)
    raise ValueError(f"unknown action {action}")
