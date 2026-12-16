# Container OOMKilled

**Alert:** `ContainerOOMKilled` (warning). Seen for real during the `memory-stress-orders` chaos run and earlier when Grafana was limited to 256Mi.

## Impact
The container restarts. With more than one replica users usually notice nothing, which is exactly why this needs its own alert.

## 1. Confirm
```bash
kubectl get pod <pod> -n <ns> -o jsonpath='{range .status.containerStatuses[*]}{.name}{"\t"}{.restartCount}{"\t"}{.lastState.terminated.reason}{"\n"}{end}'
kubectl top pod <pod> -n <ns> --containers
```

## 2. Decide: leak or limit too low
- Memory climbs steadily and never falls: a leak. Look at the Grafana memory panel and recent deploys (`git log -- charts/values/`).
- Memory is flat but sits close to the limit: the limit is too low for the workload. Compare `kubectl top` with `resources.limits.memory` in the values file.

## 3. Fix through Git
Raise the limit (or revert the release) in `charts/values/<service>.yaml`, push, and let ArgoCD roll it out. Do not use `kubectl edit`: self-heal reverts it.

## Prevention
- Set requests close to real usage and limits with headroom (Grafana needed 512Mi, not 256Mi).
- Keep at least two replicas so one OOM kill is invisible to users.
