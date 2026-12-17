# PM-005: A 200 second database outage did not trip the SLO burn-rate alert

- **Date:** 2026-12-15
- **Component:** Alerting
- **Severity:** Low
- **Status:** Understood, follow-up open

## Summary
During the `partition-postgres` chaos run (orders-api cut off from Postgres for 200 seconds) the cause-based alert `OrdersDatabaseErrors` fired at **+171 s**, the remediator ran its diagnostics, and 192 of 327 orders in the run failed. The SLO alert `OrdersErrorBudgetBurnFast` did **not** fire.

## Why
The fast-burn alert needs both windows above 0.072 (14.4x the budget burn for a 99.5% SLO):

| Window | Maximum observed | Threshold | Exceeded |
|---|---|---|---|
| 5 minutes | 0.082 | 0.072 | yes |
| 1 hour | 0.012 | 0.072 | **no** |

The one-hour window diluted a 200 second outage with the clean traffic around it, so the multi-window condition stayed false. The rule behaved exactly as designed. A short, total outage burns little error budget over an hour.

For comparison, an earlier sustained failure (payments failing at 100% for several minutes) did take `OrdersErrorBudgetBurnFast` from pending to firing, two minutes after both windows crossed the threshold.

## What this shows
Burn-rate alerts and cause-based alerts cover different shapes of failure. The cause-based alert caught the short outage; the SLO alert catches long, sustained burns. Neither replaces the other.

## Action items
| Item | Status |
|---|---|
| Keep cause-based alerts for dependencies | Done |
| Consider a shorter window pair for very fast burns | Open |
