# PM-006: Postgres backup stale for 16 h 45 min

- **Date:** 2026-12-15
- **Component:** Postgres backup CronJob
- **Severity:** Medium (recovery point objective missed)
- **Status:** Resolved, cause not proven

## Summary
`PostgresBackupStale` (warning) fired at about 04:45Z. The last successful backup was `2026-12-14T12:00:03Z`, about 16 h 45 min earlier. The CronJob schedule is every six hours, so the runs at 18:00Z and 00:00Z never happened.

## Evidence
- `kubectl get cronjob`: `SUSPEND False`, last schedule time equal to 12:00Z of the previous day.
- `kubectl get events -n data`: empty (events expire after about an hour, so the original reason could not be recovered).
- `kubectl describe cronjob`: no events.

## Most likely cause (not proven)
The laptop or the Docker engine was asleep or stopped overnight, so the controller never created the jobs. This is a hypothesis, not a finding.

## Resolution
A manual job (`kubectl create job --from=cronjob/postgres-backup`) completed and `lastSuccessfulTime` advanced, which also showed that manually created jobs count towards that field. Later, the remediator created `backup-auto-...` the same way from a test alert and it completed in 4 seconds.

## An open question
The manual job ran two pods: one failed with `pg_dump: could not open file "/backups/....dump.tmp": No such file or directory`, the retry succeeded. The volume listing afterwards held two dump files with timestamps ten seconds apart. How a file could be "missing" on the first attempt and exist afterwards was **not explained**. The Job's `backoffLimit` hid the failed attempt from every alert.

## What went well
The alert fired and routed correctly, and the restore test (`rows restored: 3`) had already proven that backups restore.

## Action items
| Item | Status |
|---|---|
| Alert on failed Jobs, not only on a stale success time | Open |
| Run the restore test on a schedule | Open |
| Investigate the missing `.tmp` file on first attempt | Open |
| Backups live on the same cluster; copy them off-cluster in a real environment | Known limitation |
