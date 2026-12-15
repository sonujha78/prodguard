# Database unavailable

**Alert:** `OrdersDatabaseErrors` (critical).

## Impact
Orders cannot be saved. `orders-api` readiness checks the database, so affected pods are removed from the Service and the ingress returns 503. No data is lost, but writes are blocked.

## 1. State of Postgres
```bash
kubectl get pods,pvc -n data
kubectl describe pod postgres-0 -n data | tail -20
kubectl logs -n data postgres-0 --tail=40
```

## 2. Common causes
| Symptom | Likely cause | Action |
|---|---|---|
| `postgres-0` Pending | PVC not bound or node pressure | `kubectl describe pvc -n data`, check node resources |
| `CrashLoopBackOff` with "No space left on device" | data volume full | step 3 |
| `Running` but orders-api cannot connect | wrong password or secret out of sync | `kubectl get sealedsecret -A`, `kubectl describe sealedsecret orders-db -n apps` |
| connection refused during a restart | normal restart in progress | wait for `Ready`, orders-api reconnects by itself |

## 3. Disk full
```bash
kubectl exec -n data postgres-0 -- df -h /var/lib/postgresql/data
```
Expand the PVC only if the storage class supports it. Do not delete the PVC: it holds the only copy of the data.

## 4. Last resort: restore from backup
Backups live on the `postgres-backups` PVC. Prove the latest dump restores with `platform/data/restore-test/job.yaml`, then restore into a fresh database. Backups are taken every 6 hours, so expect up to 6 hours of data loss. Note that the backups share the cluster with the database, which is a known limitation of this lab.

## Prevention
- Alert on volume usage before it reaches 100%.
- Ship backups off-cluster in a real environment.
