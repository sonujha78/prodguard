# PM-001: Grafana CrashLoopBackOff caused by OOMKilled

- **Date:** 2026-12-14
- **Component:** Grafana (kube-prometheus-stack, namespace `monitoring`)
- **Severity:** Low (lab, no users)
- **Status:** Resolved

## Summary
Right after kube-prometheus-stack was deployed through ArgoCD, the Grafana pod stayed at `2/3` containers ready and went into `CrashLoopBackOff`.

## Detection
Manual: `kubectl get pods -n monitoring` showed `kps-grafana ... 2/3 CrashLoopBackOff`. No alert existed for this condition.

## Diagnosis
A per-container status query isolated the failing container in one command:

| Container | Restarts | Last termination |
|---|---|---|
| grafana | 3 | **OOMKilled, exit 137** |
| grafana-sc-dashboard | 0 | none |
| grafana-sc-datasources | 0 | none |

The log of the previous run ended while Grafana was downloading and extracting two optional plugins (`grafana-lokiexplore-app`, `grafana-pyroscope-app`). The readiness probe failures (`connection refused`) were a symptom: the container kept dying before it could listen on port 3000.

## Root cause
The memory limit was 256Mi. I had set it low on purpose to keep the whole stack small on a laptop, and it was too low for Grafana's startup work.

## Fix
Changed through Git, not with `kubectl edit` (ArgoCD self-heal would have reverted it):

- memory request 128Mi to 192Mi, limit 256Mi to **512Mi**
- `grafana.ini` `plugins.preinstall_disabled: true` so optional plugins are not downloaded at startup

Result: pod `3/3 Running`, `RESTARTS 0`, zero "Installing plugin" log lines. Steady state memory after the fix was 272Mi, which is above the old limit and confirms the limit was the cause.

## What went well
- One query over `containerStatuses` pointed at the guilty container immediately.
- The fix went through the normal GitOps path.

## What went badly
- Nothing alerted. An OOM kill of a replicated service is invisible to users, so it needs its own alert.

## Action items
| Item | Status |
|---|---|
| Runbook `runbooks/container-oomkilled.md` | Done |
| `ContainerOOMKilled` Prometheus alert | Done (rule applied; not yet fired in a test) |
