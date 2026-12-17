# Postmortems

Blameless write-ups of real events from building ProdGuard. They come from actual terminal output and CI logs captured during the build, not from invented scenarios. Where a cause was never proven, the write-up says so.

| ID | Event | Severity | Status |
|---|---|---|---|
| [PM-001](PM-001-grafana-oomkilled.md) | Grafana CrashLoopBackOff caused by OOMKilled | Low | Resolved |
| [PM-002](PM-002-trivy-gate-blocked-release.md) | Trivy gate blocked the first release (42 findings) | Low | Resolved |
| [PM-003](PM-003-canary-catches-bad-release.md) | Canary aborted a bad release automatically (controlled test) | Informational | Resolved |
| [PM-004](PM-004-rollout-paused-four-hours.md) | Rollout sat Paused for about four hours without an alert | Low | Resolved, follow-up open |
| [PM-005](PM-005-short-outage-did-not-trip-slo-alert.md) | A 200 second database outage did not trip the SLO burn-rate alert | Low | Understood, follow-up open |
| [PM-006](PM-006-stale-postgres-backup.md) | Postgres backup stale for 16 h 45 min | Medium | Resolved, cause not proven |
| [PM-007](PM-007-argocd-manifest-timeout.md) | ArgoCD could not render the Loki chart (DeadlineExceeded) | Low | Resolved |
| [PM-008](PM-008-repository-hygiene.md) | A kubeconfig reached the public repository; sealed secrets were silently ignored | Medium | Resolved |

Severity is relative to this lab: nothing here touched real users or real data.
