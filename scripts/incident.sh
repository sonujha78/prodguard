#!/usr/bin/env bash
# Run one chaos experiment end to end and write a timeline report to docs/incidents/.
# Usage: ./scripts/incident.sh <experiment> [chaos-seconds]
cd "$(dirname "$0")/.."
name="${1:-}"
file="platform/chaos/experiments/$name.yaml"
if [ ! -f "$file" ]; then
  echo "experiment नहीं मिला. विकल्प:"; ls platform/chaos/experiments | sed 's/\.yaml$//; s/^/  /'; exit 1
fi
case "$name" in
  network-delay-payments) dflt=420 ;;
  partition-postgres)     dflt=200 ;;
  redis-failure)          dflt=150 ;;
  memory-stress-orders)   dflt=150 ;;
  *)                      dflt=120 ;;
esac
dur="${2:-$dflt}"
PROM="${PROM:-http://localhost:9090}"
curl -s -m 3 "$PROM/-/ready" > /dev/null || { echo "Prometheus नहीं मिला. दूसरे टर्मिनल में ./scripts/dev.sh forward चलाइए"; exit 1; }

firing() {
  curl -s -m 5 "$PROM/api/v1/query" \
    --data-urlencode 'query=ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"}' \
    | python3 -c 'import json,sys; print("\n".join(sorted({r["metric"]["alertname"] for r in json.load(sys.stdin)["data"]["result"]})))' 2>/dev/null
}
restarts() {
  kubectl get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}{"\t"}{range .status.containerStatuses[*]}{.name}={.restartCount}/{.lastState.terminated.reason}{" "}{end}{"\n"}{end}' 2>/dev/null | sort
}

mkdir -p docs/incidents
report="docs/incidents/$(date +%Y%m%d-%H%M)-$name.md"
tlog=$(mktemp); seenf=$(mktemp); rb=$(mktemp); ra=$(mktemp)
pre=" $(firing | tr '\n' ' ') "
restarts > "$rb"
[ "$pre" != "  " ] && echo "ध्यान: ये alerts पहले से बज रहे थे, गिनती से बाहर:$pre"

./scripts/traffic.sh $((dur + 150)) > "$tlog" 2>&1 &
tpid=$!
sleep 15
t0=$SECONDS
kubectl apply -f "$file" > /dev/null || { echo "apply फेल"; kill "$tpid"; exit 1; }
echo "chaos शुरू: $name ($dur सेकंड)"
while [ $((SECONDS - t0)) -lt "$dur" ]; do
  for a in $(firing); do
    case "$pre" in *" $a "*) continue ;; esac
    if ! grep -q "^$a " "$seenf"; then
      echo "$a +$((SECONDS - t0))s" >> "$seenf"
      echo "  +$((SECONDS - t0))s  alert बजा: $a"
    fi
  done
  sleep 10
done
kubectl delete -f "$file" --ignore-not-found > /dev/null
t1=$SECONDS
echo "chaos हटाया, रिकवरी देख रहा हूँ"
rec=-1
while [ $((SECONDS - t1)) -lt 150 ]; do
  code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' -X POST http://localhost:8088/orders \
    -H 'Content-Type: application/json' -d '{"item":"probe","quantity":1,"amount":1}')
  if [ "$code" = "201" ]; then rec=$((SECONDS - t1)); break; fi
  sleep 3
done
wait "$tpid" 2>/dev/null
restarts > "$ra"
{
  echo "# Incident run: $name"
  echo
  echo "- date (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "- chaos duration: ${dur}s"
  if [ "$rec" -ge 0 ]; then echo "- first successful order after chaos removed: +${rec}s"; else echo "- first successful order after chaos removed: not within 150s"; fi
  echo
  echo "## Alerts that fired (seconds after chaos start)"
  echo "- already firing before the run (ignored):${pre}"
  if [ -s "$seenf" ]; then sed 's/^/- /; s/ +/: +/' "$seenf"; else echo "- none"; fi
  echo
  echo "## Traffic during the run (one request per second)"
  tail -1 "$tlog" | sed 's/^/- /'
  echo
  echo "## Containers that restarted during the run"
  d=$(diff "$rb" "$ra" | grep '^>' | sed 's/^> //' | grep -E '=[1-9][0-9]*/')
  if [ -n "$d" ]; then echo "$d" | sed 's/^/    /'; else echo "    none"; fi
  echo
  echo "## Remediator audit log (last 15 minutes)"
  kubectl logs -n apps deploy/remediator --since=15m 2>/dev/null | grep '"event"' | cut -c1-230 | sed 's/^/    /'
  echo
  echo "## Pods after the run"
  kubectl get pods -n apps --no-headers | sed 's/^/    /'
  kubectl get pods -n data --no-headers | sed 's/^/    /'
} > "$report"
echo "रिपोर्ट: $report"
