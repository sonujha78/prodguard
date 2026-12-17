# PM-003: Canary aborted a bad release automatically (controlled test)

- **Date:** 2026-12-15
- **Component:** orders-api, Argo Rollouts
- **Severity:** Informational (deliberately injected)
- **Status:** Resolved

## Summary
orders-api was moved from a Deployment to an Argo Rollout with a canary strategy (20%, then 50%, then 100%). Three releases were pushed through Git while one order per second was sent.

| Release | What it was | Result |
|---|---|---|
| Cutover from Deployment to Rollout | first Rollout, no stable version to compare with | **6 of 143 requests failed** at one instant (14:18:48 local) |
| `RELEASE_NOTE=canary-test-1` | harmless env change | 0 failed of 317, both analysis runs `Successful`, promoted to 100% |
| `PAYMENTS_URL` typo (`payments-svc-typo`) | bad release | **5 of 232 requests failed**, analysis `Failed`, rollout `Aborted` |

## The bad release in detail
- Prometheus analysis compares only the canary pods' 5xx ratio (matched by pod template hash) to a 5% threshold.
- Abort message: `Metric "canary-5xx-ratio" assessed Failed due to failed (1) > failureLimit (0)`, aborted at 08:58:46Z (revision 3).
- Traffic returned to the stable ReplicaSet; the Application showed `Degraded`, which is correct because Git still held the broken value.
- Recovery: `git revert` of the bad commit (`b3aca41`). Rollout `Healthy`, 20 of 20 requests succeeded.

## Why the readiness probe did not catch it
`/readyz` checks the database only, not the payments service. This is by design (a payments outage should not take orders-api out of rotation) but it means a bad payments URL passes readiness. Only the canary analysis catches it.

## Improvements made along the way
- The first analysis query returned an empty result whenever no 5xx series existed, and the success condition treated empty as success. That would have let a canary with no metrics pass. The final template distinguishes pass, fail and no data, and no data pauses the rollout (see PM-004).
- `or vector(0)` in the numerator keeps the ratio defined when there are no errors.
- A PodMonitor replaced the ServiceMonitor, because the stable Service never routes to canary pods and Prometheus would never scrape them.

## Action items
| Item | Status |
|---|---|
| Cutover causes a brief error spike; document it | Done (this page) |
| Readiness does not cover payments | Open, accepted trade-off |
