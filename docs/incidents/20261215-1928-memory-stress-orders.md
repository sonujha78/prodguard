# Incident run: memory-stress-orders

- date (UTC): 2026-12-15T14:03:56Z
- chaos duration: 150s
- first successful order after chaos removed: +0s

## Alerts that fired (seconds after chaos start)
- already firing before the run (ignored):   
- none

## Traffic during the run (one request per second)
- 300 सेकंड पूरे: सही=288, गलत=0

## Containers that restarted during the run
    apps/orders-api-68fb9d7858-rrngg	app=1/OOMKilled 

## Remediator audit log (last 15 minutes)

## Pods after the run
    orders-api-68fb9d7858-rrngg    1/1   Running   1 (4m45s ago)   5h9m
    orders-api-68fb9d7858-vtpdt    1/1   Running   0               9m16s
    orders-api-99f5fdb9b-v2tcj     1/1   Running   0               4h36m
    payments-svc-cdfc6f598-m54tn   1/1   Running   0               4h35m
    payments-svc-cdfc6f598-qcch5   1/1   Running   0               4h34m
    remediator-575d6bb75d-2ldxd    1/1   Running   0               4h36m
    backup-auto-1797326930-vblsh     0/1   Completed   0             4h35m
    postgres-0                       1/1   Running     0             29h
    postgres-backup-29955240-vzb24   0/1   Completed   0             8h
    postgres-backup-29955600-4nw2r   0/1   Completed   0             111m
    redis-86d6dd4775-rhgrz           1/1   Running     4 (11m ago)   29h
