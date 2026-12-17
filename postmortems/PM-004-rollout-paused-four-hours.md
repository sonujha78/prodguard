# PM-004: Rollout sat Paused for about four hours without an alert

- **Date:** 2026-12-15
- **Component:** orders-api Rollout
- **Severity:** Low
- **Status:** Resolved, follow-up open

## Summary
After a new image tag was committed by the CI bot during an idle period, the canary analysis ran with no traffic. It returned `Inconclusive` and the Rollout paused at step 1/4 (20% weight). It stayed there for roughly four hours.

State observed: Rollout `Paused`, message `InconclusiveAnalysisRun`, three pods (two stable on `sha-0a610fd`, one canary on `sha-e9d1021`), ArgoCD Application `Suspended`.

## Detection
Not by an alert. `scripts/validate.sh` failed two checks (all Applications healthy, Rollout healthy), and `kubectl get rollout` showed `CURRENT 3, UP-TO-DATE 1`.

## Root cause
The AnalysisTemplate treats "no data" as inconclusive on purpose: a canary that cannot be measured must not be promoted. With no requests flowing, Prometheus had nothing to compare. Nobody sent traffic, and nothing noticed the pause.

## Resolution
Started traffic and ran `kubectl argo rollouts promote orders-api -n apps`. The Rollout went to 50%, passed a fresh analysis run, completed and became `Healthy`. All eight validation checks passed.

## What went well
The safe default worked: an unmeasurable release did not reach 100%.

## What went badly
A release can be half-finished for hours without anyone being told.

## Action items
| Item | Status |
|---|---|
| Alert when a Rollout stays Paused longer than 15 minutes (needs Argo Rollouts metrics scraped) | Open |
| Synthetic probe so analysis always has data | Open |
