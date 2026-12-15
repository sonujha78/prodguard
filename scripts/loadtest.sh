#!/usr/bin/env bash
# Run the k6 scenario and record how the HPA reacts.
cd "$(dirname "$0")/.."
hpa_log=$(mktemp)
( while true; do
    echo "$(date +%H:%M:%S) $(kubectl get hpa orders-api -n apps -o jsonpath='cpu={.status.currentMetrics[0].resource.current.averageUtilization}% replicas={.status.currentReplicas}/{.status.desiredReplicas}' 2>/dev/null)" >> "$hpa_log"
    sleep 15
  done ) &
hpid=$!
docker run --rm -i --network host --user "$(id -u):$(id -g)" \
  -v "$PWD/load-tests":/scripts grafana/k6 run --summary-export=/scripts/results/summary.json /scripts/orders.js 2>&1 | tail -28
kill "$hpid" 2>/dev/null
echo; echo "--- HPA का बर्ताव (सिर्फ़ बदलाव)"
uniq -f1 "$hpa_log"
echo; echo "--- मुख्य आँकड़े"
python3 - << 'PY'
import json
d = json.load(open("load-tests/results/summary.json"))["metrics"]
def v(m): x = d[m]; return x.get("values", x)
r, t, f = v("http_reqs"), v("http_req_duration"), v("http_req_failed")
print("requests: %d (%.1f/s)" % (r["count"], r["rate"]))
print("latency  : p95=%.0f ms, avg=%.0f ms" % (t["p(95)"], t["avg"]))
print("failed   : %.2f%%" % (f.get("rate", f.get("value", 0)) * 100))
PY
