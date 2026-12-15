# Runbooks

One runbook per alert or incident class. Every Prometheus alert carries a `runbook_url` annotation pointing here.

| Runbook | Triggered by |
|---|---|
| [orders-error-budget-burn](orders-error-budget-burn.md) | `OrdersErrorBudgetBurnFast`, `OrdersErrorBudgetBurnMedium`, `OrdersErrorBudgetBurnSlow` |
| [orders-high-latency](orders-high-latency.md) | `OrdersLatencyP95High` |
| [database-unavailable](database-unavailable.md) | `OrdersDatabaseErrors` |
| [postgres-backup-stale](postgres-backup-stale.md) | `PostgresBackupStale` |

## Ground rules

1. The cluster is managed by ArgoCD with `selfHeal` enabled. A manual `kubectl edit` is reverted within seconds. Make fixes in Git, or accept that a manual change is only a short-lived mitigation.
2. Roll back by reverting the commit, not by editing live objects: `git revert <sha> && git push`.
3. Start every investigation with the same three views: the Grafana dashboard, Loki logs for the affected app, and `kubectl get pods`.
4. Write down timestamps as you go. They become the postmortem timeline.
