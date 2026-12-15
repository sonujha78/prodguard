# Orders error budget burn

**Alerts:** `OrdersErrorBudgetBurnFast` (critical), `OrdersErrorBudgetBurnMedium`, `OrdersErrorBudgetBurnSlow` (warning)
**SLO:** 99.5% of `POST /orders` requests return a non-5xx response.

## Impact
Customers cannot place orders. Fast burn means the monthly error budget would be gone in about two days at the current rate.

## 1. Confirm and size the problem
```promql
orders:sli_error_ratio:rate5m
sum by (status) (rate(http_requests_total{job="orders-api",path="/orders",method="POST"}[5m]))
```
A ratio above 0.072 on both 5m and 1h windows is what fires the critical alert.

## 2. Find which dependency is failing
Loki (Grafana, Explore):
```logql
{namespace="apps", app="orders-api"} | json | level="ERROR"
```
| Log message | Meaning | Go to |
|---|---|---|
| `payment failed` | payments-svc is returning errors or timing out | step 3 |
| `database error` | Postgres is unreachable or rejecting writes | [database-unavailable](database-unavailable.md) |
| no errors, but 5xx present | the app itself is failing | step 4 |

## 3. Payments failing
```bash
kubectl get pods -n apps -l app.kubernetes.io/name=payments-svc
kubectl logs -n apps -l app.kubernetes.io/name=payments-svc --tail=30
kubectl get deploy payments-svc -n apps -o jsonpath='{.spec.template.spec.containers[0].env}'; echo
```
If `PAYMENT_FAILURE_RATE` is above 0 or the pods are crashing, check what changed recently:
```bash
git log --oneline -10 -- charts/values/payments-svc.yaml
```

## 4. Check the last deployment
```bash
git log --oneline -10
kubectl rollout history deploy/orders-api -n apps
kubectl get applications -n argocd
```
If the burn started right after a deploy, roll back through Git:
```bash
git revert <bad-commit-sha>
git pull --rebase origin main && git push
kubectl annotate application orders-api -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

## 5. Verify recovery
Send traffic and watch `orders:sli_error_ratio:rate5m` fall back to 0. The critical alert resolves once the 5-minute window is clean.

## Prevention
- Canary releases with automatic rollback on error ratio (Argo Rollouts).
- Keep the payment dependency optional where the business allows (queue and retry).
