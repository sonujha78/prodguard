# Orders high latency

**Alert:** `OrdersLatencyP95High` (warning), p95 of `POST /orders` above 500 ms for 5 minutes.

## Impact
Orders succeed but slowly. Left alone it usually turns into timeouts and then into error budget burn.

## 1. Where is the time going?
```promql
orders:latency_p95:5m
histogram_quantile(0.95, sum by (le, pod) (rate(http_request_duration_seconds_bucket{job="orders-api",path="/orders"}[5m])))
```
One slow pod suggests a node or pod problem. All pods slow suggests a dependency.

## 2. Check the dependencies
```bash
kubectl get deploy payments-svc -n apps -o jsonpath='{.spec.template.spec.containers[0].env}'; echo
kubectl exec -n data postgres-0 -- psql -U orders -d orders -c "select count(*), state from pg_stat_activity group by state;"
```
- `PAYMENT_LATENCY_MS` above 0 means payments-svc is slow by configuration.
- Many connections in `active` or `idle in transaction` means the database pool is saturated (orders-api uses `DB_POOL_MAX=5`).

## 3. Check capacity
```bash
kubectl get hpa -n apps
kubectl top pods -n apps
kubectl top nodes
```
CPU at or above the limit means throttling. An HPA stuck at `maxReplicas` means the service needs a higher ceiling or a faster code path.

## 4. Fix
- Slow dependency: fix or revert it through Git (see the error budget runbook, step 4).
- Pool exhaustion: raise `DB_POOL_MAX` in `charts/values/orders-api.yaml` and keep it below Postgres `max_connections`.
- CPU bound: raise requests and limits, or the HPA ceiling, in the values file.

## Prevention
- Timeouts on every outbound call (already set: `PAYMENTS_TIMEOUT_SECONDS=2`).
- Load test before changing pool or resource settings.
