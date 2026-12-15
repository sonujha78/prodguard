# Postgres backup stale

**Alert:** `PostgresBackupStale` (warning): the last successful backup is older than 8 hours (the schedule is every 6 hours).

## Impact
The recovery point objective is being missed. Nothing is broken today, but a database loss now would lose more data than agreed.

## 1. See what the CronJob did
```bash
kubectl get cronjob postgres-backup -n data
kubectl describe cronjob postgres-backup -n data | tail -15
kubectl get jobs -n data
kubectl get events -n data --sort-by=.lastTimestamp | tail -10
```
Check that `SUSPEND` is `False` and look for `MissSchedule` or `TooManyMissedTimes` events.

## 2. If a Job ran and failed
```bash
kubectl logs -n data job/<job-name>
```
| Log | Cause |
|---|---|
| `No space left on device` | `postgres-backups` PVC is full; retention only removes files older than 7 days |
| `password authentication failed` | credentials changed; check the SealedSecret |
| `could not translate host name "postgres"` | database or Service is down, see the database runbook |

## 3. If no Job ran at all
In this lab the usual reason is that the laptop or the Docker engine was asleep or stopped at the scheduled time. In a real cluster, check the CronJob controller and cluster health.

## 4. Take a backup now
```bash
kubectl create job --from=cronjob/postgres-backup backup-manual-$(date +%s) -n data
kubectl wait --for=condition=complete job/backup-manual-* -n data --timeout=120s
```
Then prove it restores:
```bash
kubectl apply -f platform/data/restore-test/job.yaml
kubectl logs -n data job/restore-test
kubectl delete job restore-test -n data
```

## Prevention
- Run the restore test on a schedule, not only by hand.
- Keep a copy of backups outside the cluster.
