# Incident run: pod-kill-orders

- date (UTC): 2026-12-15T13:58:54Z
- chaos duration: 120s
- first successful order after chaos removed: +0s

## Alerts that fired (seconds after chaos start)
- already firing before the run (ignored):   
- none

## Traffic during the run (one request per second)
- 270 सेकंड पूरे: सही=258, गलत=0

## Containers that restarted during the run
    none

## Remediator audit log (last 15 minutes)

## Pods after the run
    orders-api-68fb9d7858-rrngg    1/1   Running   0     5h4m
    orders-api-68fb9d7858-vtpdt    1/1   Running   0     4m15s
    orders-api-99f5fdb9b-v2tcj     1/1   Running   0     4h31m
    payments-svc-cdfc6f598-m54tn   1/1   Running   0     4h30m
    payments-svc-cdfc6f598-qcch5   1/1   Running   0     4h29m
    remediator-575d6bb75d-2ldxd    1/1   Running   0     4h31m
    backup-auto-1797326930-vblsh     0/1   Completed   0               4h30m
    postgres-0                       1/1   Running     0               29h
    postgres-backup-29955240-vzb24   0/1   Completed   0               7h58m
    postgres-backup-29955600-4nw2r   0/1   Completed   0               106m
    redis-86d6dd4775-rhgrz           1/1   Running     4 (6m46s ago)   29h
