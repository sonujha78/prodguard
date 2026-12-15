#!/usr/bin/env bash
# Smoke test of the whole platform. Needs ./scripts/dev.sh forward running.
cd "$(dirname "$0")/.."
fail=0
check() { local name="$1"; shift
  if out=$("$@" 2>&1); then echo "PASS  $name"; else echo "FAIL  $name"; echo "$out" | head -3 | sed 's/^/        /'; fail=$((fail + 1)); fi; }
apps_ok()    { bad=$(kubectl get applications -n argocd --no-headers | grep -vE "Synced +Healthy"); [ -z "$bad" ] || { echo "$bad"; return 1; }; }
rollout_ok() { ph=$(kubectl get rollout orders-api -n apps -o jsonpath="{.status.phase}"); [ "$ph" = "Healthy" ] || { echo "rollout phase=$ph"; return 1; }; }
order_ok()   { [ "$(curl -s -o /dev/null -m 5 -w '%{http_code}' -X POST http://localhost:8088/orders -H 'Content-Type: application/json' -d '{"item":"smoke","quantity":1,"amount":1}')" = "201" ]; }
targets_ok() { curl -s -m 5 localhost:9090/api/v1/query --data-urlencode 'query=count(up{namespace="apps"}==0)' | python3 -c 'import json,sys; sys.exit(1 if json.load(sys.stdin)["data"]["result"] else 0)'; }
logs_ok()    { curl -s -m 8 -G localhost:3100/loki/api/v1/query_range --data-urlencode 'query={namespace="apps",app="orders-api"}' --data-urlencode 'limit=1' | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["data"]["result"] else 1)'; }
backup_ok()  { python3 - "$(kubectl get cronjob postgres-backup -n data -o jsonpath='{.status.lastSuccessfulTime}')" << 'PY'
import sys, datetime
t = datetime.datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00"))
age = (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 3600
print("last backup %.1f h ago" % age); sys.exit(0 if age < 8 else 1)
PY
}
route_ok()   { [ "$(kubectl exec -n monitoring alertmanager-kps-alertmanager-0 -c alertmanager -- amtool config routes test --config.file=/etc/alertmanager/config_out/alertmanager.env.yaml severity=critical alertname=X)" = "oncall-critical" ]; }
remed_ok()   { [ "$(kubectl get deploy remediator -n apps -o jsonpath='{.status.availableReplicas}')" = "1" ]; }
check "ArgoCD: सारी Applications Synced और Healthy" apps_ok
check "orders-api Rollout Healthy" rollout_ok
check "POST /orders 201 देता है (ingress से)" order_ok
check "Prometheus: apps के सारे targets up" targets_ok
check "Loki में orders-api के logs आ रहे हैं" logs_ok
check "Postgres backup 8 घंटे से नया है" backup_ok
check "Alertmanager: critical alert सही receiver पर जाता है" route_ok
check "remediator चल रहा है" remed_ok
echo; [ "$fail" -eq 0 ] && echo "सब जाँचें पास" || echo "$fail जाँच फेल"
exit "$fail"
