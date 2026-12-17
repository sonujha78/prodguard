# PM-007: ArgoCD could not render the Loki chart (DeadlineExceeded)

- **Date:** 2026-12-15
- **Component:** ArgoCD repo-server and application-controller
- **Severity:** Low
- **Status:** Resolved

## Summary
The `loki` Application stayed at sync status `Unknown` and no Loki pods appeared. Health showed `Healthy`, which was misleading: nothing had been created, so nothing could be unhealthy.

## Diagnosis
`kubectl get application loki -o jsonpath` on `.status.conditions` gave: `ComparisonError ... failed to generate manifest for source 1 of 2: rpc error: code = DeadlineExceeded`. A refresh did not help.

The same morning `helm template` for the Alloy chart failed locally with `context deadline exceeded` while downloading from a GitHub release asset host, and an earlier `helm repo add` had hit a DNS timeout. The network path to chart repositories was slow.

## Root cause
Manifest generation for the large Loki chart exceeded the controller's repo-server request deadline (default 60 s), on top of a slow download.

## Fix
- `controller.repo.server.timeout.seconds: "180"` in `argocd-cmd-params-cm`
- `ARGOCD_EXEC_TIMEOUT=150s` on the repo-server (the outer timeout must exceed the inner one)
- restart the application controller; Loki then synced and `loki-0` came up

The change was applied with `kubectl`, so it is recorded in the `Makefile` (`make argocd-tune`) to survive a reinstall.

## Action items
| Item | Status |
|---|---|
| Record timeouts in the Makefile | Done |
| Treat "Healthy and Unknown" as a warning sign | Noted |
