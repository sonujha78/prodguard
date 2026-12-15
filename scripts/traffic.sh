#!/usr/bin/env bash
# Send steady POST /orders traffic: ./scripts/traffic.sh [seconds] [url]
secs="${1:-60}"
url="${2:-http://localhost:8088/orders}"
ok=0; bad=0
end=$((SECONDS + secs))
while [ "$SECONDS" -lt "$end" ]; do
  code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' -X POST "$url" \
    -H 'Content-Type: application/json' -d '{"item":"keyboard","quantity":1,"amount":2499}')
  case "$code" in 2*) ok=$((ok + 1)) ;; *) bad=$((bad + 1)) ;; esac
  [ $(((ok + bad) % 10)) -eq 0 ] && echo "  $(date +%H:%M:%S) सही=$ok गलत=$bad"
  sleep 1
done
echo "$secs सेकंड पूरे: सही=$ok, गलत=$bad"
