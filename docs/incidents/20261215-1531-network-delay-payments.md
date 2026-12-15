# Incident run: network-delay-payments

- date (UTC): 2026-12-15T10:11:09Z
- chaos duration: 420s
- first successful order after chaos removed: +0s

## Alerts that fired (seconds after chaos start)
- OrdersLatencyP95High: +361s

## Traffic during the run (one request per second)
- 570 सेकंड पूरे: सही=303, गलत=0

## Remediator audit log (last 15 minutes)
    {"time": "2026-12-15T09:59:02Z", "event": "done", "alert": "OrdersDatabaseErrors", "action": "collect_diagnostics", "dry_run": false, "result": {"pods": {"apps": [{"pod": "orders-api-68fb9d7858-rrngg", "phase": "Running", "ready":

## Pods after the run
    orders-api-68fb9d7858-rrngg    1/1   Running   0     76m
    orders-api-68fb9d7858-wc7g4    1/1   Running   0     79m
    orders-api-99f5fdb9b-v2tcj     1/1   Running   0     44m
    payments-svc-cdfc6f598-m54tn   1/1   Running   0     42m
    payments-svc-cdfc6f598-qcch5   1/1   Running   0     42m
    remediator-575d6bb75d-2ldxd    1/1   Running   0     44m
    backup-auto-1797326930-vblsh     0/1   Completed   0     42m
    postgres-0                       1/1   Running     0     25h
    postgres-backup-29954880-82qnd   0/1   Completed   0     5h21m
    postgres-backup-29955240-vzb24   0/1   Completed   0     4h11m
    redis-86d6dd4775-rhgrz           1/1   Running     0     25h
