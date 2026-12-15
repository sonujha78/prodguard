# Local terminal layout

| Terminal | Purpose | Command |
|---|---|---|
| T1 main | day-to-day work (activate the venv only here) | `cd ~/prodguard && source apps/orders-api/.venv/bin/activate && ./scripts/dev.sh preflight` |
| T2 forwards | port-forwards for ArgoCD, Grafana, Prometheus, Alertmanager, Loki | `./scripts/dev.sh forward` |
| T3 watch | live state of applications, pods and rollouts | `watch -n 5 'kubectl get applications -n argocd; kubectl get pods -n apps'` |
| T4 traffic | steady traffic and tests | `./scripts/traffic.sh 60` |

UIs: ArgoCD https://localhost:8089, Grafana http://localhost:3000, Prometheus http://localhost:9090, Alertmanager http://localhost:9093.
`./scripts/dev.sh status` shows which UIs answer. Override a busy port with `GRAFANA_PORT=3001`.
