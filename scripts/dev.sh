#!/usr/bin/env bash
# Local developer helper for the ProdGuard lab.
#   ./scripts/dev.sh preflight        check docker, kind cluster, kubectl context, leftovers
#   ./scripts/dev.sh forward          port-forward ArgoCD, Grafana, Prometheus, Alertmanager, Loki (Ctrl+C stops all)
#   ./scripts/dev.sh status           check which UIs answer
#   ./scripts/dev.sh argocd-password  print the initial ArgoCD admin password
# Override a busy port with e.g. GRAFANA_PORT=3001 ./scripts/dev.sh forward
set -u

CTX="kind-prodguard"
ARGOCD_PORT="${ARGOCD_PORT:-8089}"
GRAFANA_PORT="${GRAFANA_PORT:-3000}"
PROM_PORT="${PROM_PORT:-9090}"
AM_PORT="${AM_PORT:-9093}"
LOKI_PORT="${LOKI_PORT:-3100}"

port_busy() { ss -ltn | awk 'NR>1 {print $4}' | grep -q ":$1$"; }

cmd_preflight() {
  if docker info >/dev/null 2>&1; then echo "OK    docker चल रहा है"; else echo "FAIL  docker बंद है"; return 1; fi
  if docker ps --format '{{.Names}}' | grep -q '^prodguard-control-plane$'; then
    echo "OK    kind cluster के containers चल रहे हैं"
  else
    echo "FAIL  kind containers बंद हैं. चलाइए: docker start prodguard-control-plane prodguard-worker prodguard-worker2"
    return 1
  fi
  local cur; cur=$(kubectl config current-context 2>/dev/null)
  if [ "$cur" != "$CTX" ]; then
    echo "WARN  kubectl अभी '$cur' पर था, $CTX पर ला रहा हूँ"
    kubectl config use-context "$CTX" >/dev/null || return 1
  else
    echo "OK    kubectl context = $CTX"
  fi
  kubectl get nodes --no-headers 2>&1 | awk '{print "      node " $1 "  " $2}'
  kubectl get applications -n argocd --no-headers 2>&1 | awk '{print "      app  " $1 "  " $2 "  " $3}'
  for p in 8080 8081; do
    if port_busy "$p"; then echo "WARN  पोर्ट $p पर कुछ चल रहा है (पुराना local uvicorn या docker run?). देखिए: ss -ltnp | grep :$p"; fi
  done
}

cmd_forward() {
  kubectl config use-context "$CTX" >/dev/null || exit 1
  trap 'echo; echo "सब port-forward बंद कर रहा हूँ"; kill 0' INT TERM
  local forwards=(
    "argocd|argocd|argocd-server|$ARGOCD_PORT|443"
    "grafana|monitoring|kps-grafana|$GRAFANA_PORT|80"
    "prometheus|monitoring|kps-prometheus|$PROM_PORT|9090"
    "alertmanager|monitoring|kps-alertmanager|$AM_PORT|9093"
    "loki|monitoring|loki|$LOKI_PORT|3100"
  )
  local f name ns svc lport rport
  for f in "${forwards[@]}"; do
    IFS='|' read -r name ns svc lport rport <<< "$f"
    if port_busy "$lport"; then echo "SKIP  $name: पोर्ट $lport पहले से इस्तेमाल में है"; continue; fi
    ( while true; do
        kubectl --context "$CTX" port-forward -n "$ns" "svc/$svc" "$lport:$rport" >/dev/null 2>&1
        sleep 2
      done ) &
    echo "START $name -> localhost:$lport"
  done
  echo
  echo "ArgoCD: https://localhost:$ARGOCD_PORT   Grafana: http://localhost:$GRAFANA_PORT   (बंद करने के लिए Ctrl+C)"
  wait
}

cmd_status() {
  chk() {
    local code; code=$(curl -sk -m 3 -o /dev/null -w '%{http_code}' "$2" 2>/dev/null)
    case "$code" in 2*|3*|401|403) echo "OK    $1  ($code)  $2" ;; *) echo "DOWN  $1  ($code)  $2" ;; esac
  }
  chk argocd       "https://localhost:$ARGOCD_PORT"
  chk grafana      "http://localhost:$GRAFANA_PORT/api/health"
  chk prometheus   "http://localhost:$PROM_PORT/-/ready"
  chk alertmanager "http://localhost:$AM_PORT/-/ready"
  chk loki         "http://localhost:$LOKI_PORT/ready"
  chk app          "http://localhost:8088/orders"
}

case "${1:-}" in
  preflight)        cmd_preflight ;;
  forward)          cmd_forward ;;
  status)           cmd_status ;;
  argocd-password)  kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo ;;
  *) sed -n '2,8p' "$0" ;;
esac
