# ProdGuard

**A production-style Kubernetes platform that ships its own releases, watches itself, raises alerts and repairs what it safely can. Built on one laptop, then broken on purpose.**

[![CI](https://github.com/sonujha78/prodguard/actions/workflows/ci.yml/badge.svg)](https://github.com/sonujha78/prodguard/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![ProdGuard explainer](docs/images/prodguard-explainer.png)

> **Honest framing.** ProdGuard is a personal home lab that simulates production conditions. It is not production experience, and nothing in it served real users. What it does contain is a complete operate-and-recover loop: deploy, observe, alert, diagnose, fix, automate, and write down what happened. Every number in this document was captured from real terminal output, CI logs or Prometheus during the build. Where something was not verified, the text says so.

## Contents

1. [Why this project exists](#1-why-this-project-exists)
2. [What it does](#2-what-it-does)
3. [Architecture](#3-architecture)
4. [Tech stack](#4-tech-stack)
5. [Repository layout](#5-repository-layout)
6. [Quick start](#6-quick-start)
7. [The build, phase by phase](#7-the-build-phase-by-phase)
8. [SLOs, alerts and routing](#8-slos-alerts-and-routing)
9. [Chaos experiments and results](#9-chaos-experiments-and-results)
10. [Load test](#10-load-test)
11. [Security posture](#11-security-posture)
12. [Runbooks and postmortems](#12-runbooks-and-postmortems)
13. [Mistakes and what they taught me](#13-mistakes-and-what-they-taught-me)
14. [Known limitations](#14-known-limitations)
15. [What I would do next](#15-what-i-would-do-next)
16. [Resource footprint](#16-resource-footprint)
17. [Developer workflow](#17-developer-workflow)

---

## 1. Why this project exists

Most beginner DevOps projects stop at "I built a CI/CD pipeline". Experienced engineers are judged on something else: what happens when things break at an inconvenient hour. Interview questions reflect that:

- A pod is in `CrashLoopBackOff`, what do you do?
- Latency spiked after a deploy, how do you roll back?
- How do you design alerts that do not page people for nothing?
- How do you keep secrets out of Git?

ProdGuard is my way of practising those answers on a real system instead of reading about them. The loop is always the same:

**break something on purpose, detect it, diagnose it, fix it through Git, automate the fix where it is safe, and write it up.**

The project is deliberately built the way a small production team would build it: everything is declared in Git, nothing is changed by hand (ArgoCD reverts hand edits), every release passes security gates, and every alert links to a runbook.

## 2. What it does

| Capability | How it works | Evidence from the build |
|---|---|---|
| Infrastructure as code | Terraform creates a 3-node `kind` cluster, namespaces, ingress-nginx and metrics-server | `terraform apply`: 6 resources, 3 nodes `Ready` |
| Secure supply chain | GitHub Actions: tests, Gitleaks, Terraform and Helm validation, Trivy image scan, publish to GHCR; actions pinned by commit SHA | Trivy blocked the first release: 42 fixable HIGH/CRITICAL findings ([PM-002](postmortems/PM-002-trivy-gate-blocked-release.md)) |
| GitOps delivery | ArgoCD app-of-apps with sync waves, automated sync, self-heal and prune; a CI bot commits the new image tag | A manual `kubectl set env` had been reverted by ArgoCD when checked 50 seconds later |
| Progressive delivery | Argo Rollouts canary (20%, 50%, 100%) with a Prometheus analysis of the canary pods only | Bad release: 5 of 232 requests lost, automatic abort ([PM-003](postmortems/PM-003-canary-catches-bad-release.md)) |
| Observability | Prometheus, Grafana, Alertmanager, Loki with Alloy, Tempo (see [tracing status](#tracing-status)) | Metrics, logs and alerts all queried live during incidents |
| SLO alerting | 99.5% availability SLO, multi-window burn-rate alerts, cause-based alerts, severity routing and inhibition | Database alert fired at +171 s; routing verified with `amtool` |
| Auto-remediation | Webhook service with an allow-list, cooldown, hourly cap, audit log and least-privilege RBAC | Real alert reached it during chaos; a test alert created a backup Job that completed in 4 s |
| Chaos engineering | Chaos Mesh experiments with a runner that records a timeline per run | Five experiments, results in [section 9](#9-chaos-experiments-and-results) |
| Stateful data | Postgres StatefulSet with PVC, Redis cache, scheduled backups, automated restore test | Pod deleted, data intact; `rows restored: 3`, `restore test passed` |
| Secrets in Git | Sealed Secrets: only encrypted values are committed | Sealed files in a public repo; password never in plain text |
| Policy and network controls | NetworkPolicies and Kyverno audit policies | Stray access timed out; bad pod flagged `fail: 3` |
| Load and validation | k6 scenario and a one-command smoke test | 11,008 requests, p95 141 ms, 0.00% failed; 8 of 8 checks pass |

## 3. Architecture

### 3.1 System overview

```mermaid
flowchart LR
  dev["Developer<br/>git push"] --> gh["GitHub repository<br/>main branch"]
  gh --> ci["GitHub Actions<br/>tests, Gitleaks, Trivy"]
  ci --> ghcr["GHCR<br/>sha-tagged images"]
  ci -->|"bot commit<br/>new image tag"| gh
  gh -->|"poll and sync"| argo["ArgoCD<br/>app-of-apps"]

  subgraph K["kind cluster: 1 control plane, 2 workers"]
    direction LR
    ing["ingress-nginx"] --> orders["orders-api<br/>Argo Rollout, canary"]
    orders --> pay["payments-svc<br/>Go"]
    orders --> pg[("Postgres<br/>StatefulSet and PVC")]
    orders -.->|"cache, optional"| rd[("Redis")]
    bk["Backup CronJob"] --> pg
    rem["remediator<br/>allow-listed actions"]
    subgraph O["monitoring namespace"]
      prom["Prometheus"] --> am["Alertmanager"]
      graf["Grafana"]
      loki["Loki"]
      tempo["Tempo"]
      alloy["Alloy<br/>log agent"] --> loki
    end
    orders -->|"/metrics"| prom
    pay -->|"/metrics"| prom
    orders -.->|"OTLP traces"| tempo
    am -->|"webhook"| rem
    prom --> graf
    loki --> graf
    tempo --> graf
    ro["Argo Rollouts<br/>controller"] -->|"canary analysis"| prom
    chaos["Chaos Mesh"] -.->|"fault injection"| orders
    kyv["Kyverno<br/>audit policies"] -.-> orders
  end

  argo --> K
  ghcr --> K
  user["client / k6"] --> ing
```

### 3.2 Release flow

```mermaid
sequenceDiagram
  autonumber
  actor Dev as Developer
  participant GH as GitHub
  participant CI as GitHub Actions
  participant R as GHCR
  participant Argo as ArgoCD
  participant Roll as Argo Rollouts
  participant P as Prometheus

  Dev->>GH: git push
  GH->>CI: trigger workflow
  CI->>CI: tests, Gitleaks, Terraform and Helm checks
  CI->>CI: build image and run Trivy (fails on fixable HIGH or CRITICAL)
  CI->>R: push image tagged sha-xxxxxxx
  CI->>GH: bot commit updates the image tag in the values file [skip ci]
  Argo->>GH: detects the new commit
  Argo->>Roll: applies the new Rollout spec
  Roll->>Roll: canary at 20% weight
  Roll->>P: ratio of 5xx for the canary pods only
  alt healthy
    Roll->>Roll: 50%, second analysis, then 100%
  else unhealthy
    Roll->>Roll: abort, send traffic back to stable
  end
```

### 3.3 From symptom to action

```mermaid
flowchart LR
  app["orders-api, payments-svc"] -->|"metrics"| prom["Prometheus<br/>recording rules and alert rules"]
  app -->|"JSON logs"| alloy["Alloy"] --> loki["Loki"]
  prom --> am["Alertmanager<br/>group, route, inhibit"]
  am -->|"critical"| crit["oncall-critical receiver"]
  am -->|"warning"| warn["team-warning receiver"]
  am -->|"Watchdog"| nul["null"]
  crit -->|"webhook"| rem["remediator"]
  warn -->|"webhook"| rem
  rem -->|"allow-list, cooldown, hourly cap"| act{"action"}
  act -->|"PostgresBackupStale"| job["create backup Job from the CronJob"]
  act -->|"burn or database alert"| diag["collect pod state and error logs, read-only"]
  rem --> audit["JSON audit log"]
  prom --> graf["Grafana"]
  loki --> graf
  graf --> human["Human: dashboard, then logs, then runbook"]
```

### 3.4 Canary decision

```mermaid
flowchart TD
  start["New pod template hash"] --> w20["Set weight 20%"]
  w20 --> an1{"Analysis run 1<br/>canary 5xx ratio, 4 samples"}
  an1 -->|"ratio below 5%"| w50["Set weight 50%"]
  an1 -->|"ratio at or above 5%"| abort["Abort and return to stable<br/>app shows Degraded until Git is fixed"]
  an1 -->|"no data"| pause["Inconclusive: rollout pauses<br/>a human must promote or abort"]
  w50 --> an2{"Analysis run 2"}
  an2 -->|"ratio below 5%"| full["100%: canary becomes stable"]
  an2 -->|"ratio at or above 5%"| abort
  an2 -->|"no data"| pause
```

### 3.5 Namespaces and allowed network paths

```mermaid
flowchart LR
  ingn["ingress-nginx"] -->|"8080"| oa["orders-api"]
  monn["monitoring<br/>Prometheus, Alertmanager"] -->|"8080, 8081"| oa
  monn --> ps["payments-svc"]
  monn -->|"8080"| rm["remediator"]
  oa -->|"8081"| ps
  subgraph apps["namespace: apps (default deny ingress)"]
    oa
    ps
    rm
  end
  subgraph data["namespace: data (default deny ingress)"]
    pgd[("postgres")]
    rdd[("redis")]
    bkj["backup and restore jobs"]
  end
  oa -->|"5432"| pgd
  oa -->|"6379"| rdd
  bkj -->|"5432"| pgd
  stray["any other pod"] -. "timeout" .-> pgd
```

## 4. Tech stack

| Layer | Tool and version | Role |
|---|---|---|
| Local cluster | kind v0.30.0, Kubernetes v1.34.0 | 1 control plane and 2 workers on Docker |
| Infrastructure as code | Terraform with providers `tehcyx/kind` ~0.9, `hashicorp/kubernetes` ~2.36, `hashicorp/helm` ~2.17 | Cluster, namespaces, ingress-nginx 4.12.1, metrics-server 3.12.2 |
| Packaging | Helm, one reusable chart (`charts/app`) | Probes, resources, HPA, PDB, hardened security context, optional Rollout |
| CI | GitHub Actions, every action pinned by commit SHA | Tests, Gitleaks, Terraform and Helm checks, Trivy, publish |
| Registry | GitHub Container Registry | `sha-` tagged images, never `latest` |
| GitOps | ArgoCD v3.6.6 | App-of-apps, sync waves, self-heal, prune |
| Progressive delivery | Argo Rollouts (chart 2.44.1) | Canary with Prometheus analysis |
| Metrics and alerts | kube-prometheus-stack 96.2.1 (Prometheus, Alertmanager, Grafana 13.4.0, kube-state-metrics, node-exporter) | SLO rules, routing, dashboards |
| Logs | Loki (chart 7.7.0) and Alloy (chart 1.17.0) | Central JSON logs |
| Traces | Tempo (chart 1.24.4, a deprecated chart) and OpenTelemetry in orders-api | See [tracing status](#tracing-status) |
| Chaos | Chaos Mesh (chart 2.8.9) | Network, pod and stress faults |
| Policy | Kyverno chart 3.10.0 (app v1.20.0), `ValidatingPolicy` in audit mode; Kubernetes NetworkPolicy | Guardrails and network isolation |
| Secrets | Sealed Secrets 0.40.0 | Encrypted secrets in Git |
| Security scanning | Trivy v0.69.3, Gitleaks | Image and secret scanning in CI |
| Dependency updates | Dependabot, grouped and limited | Weekly PRs for actions, pip, Go modules, Docker |
| Services | Go 1.27 (payments-svc); Python 3.12 with FastAPI 0.168.0, Starlette 1.10.0, uvicorn 0.34.0, psycopg 3.2.13, redis-py 5.2.1, OpenTelemetry SDK 1.46.1 (orders-api and remediator) | Workloads |
| Data | Postgres 17 (alpine) and Redis 7 (alpine) | State and cache |
| Base images | `python:3.12-slim`, `alpine:3.25`, multi-stage, non-root UID 10001 | Small, non-root images |
| Load testing | k6 (`grafana/k6` container) | Load scenario |

## 5. Repository layout

```
prodguard/
├── .github/
│   ├── workflows/ci.yml              # test, scan, build, publish, GitOps tag bump
│   └── dependabot.yml                # grouped, limited weekly updates
├── apps/
│   ├── orders-api/                   # FastAPI service, Postgres store, Redis cache, failure injection
│   ├── payments-svc/                 # Go service with configurable latency and failure rate
│   └── frontend/                     # placeholder, never built
├── charts/
│   ├── app/                          # one generic chart used by both services
│   └── values/                       # per-service values (image tag is bumped by CI)
├── gitops/
│   ├── bootstrap/root.yaml           # the only object applied by hand
│   └── apps/                         # 15 child ArgoCD Applications
├── infra/terraform/                  # kind cluster, namespaces, ingress-nginx, metrics-server
├── platform/
│   ├── chaos/                        # Chaos Mesh values and experiments
│   ├── data/                         # Postgres, Redis, backup CronJob, restore-test Job
│   ├── logging/                      # Loki and Alloy values
│   ├── monitoring/                   # kube-prometheus-stack values and SLO rules
│   ├── network-policies/             # default deny plus explicit allows
│   ├── policies/                     # Kyverno values and audit policies
│   ├── remediation/                  # remediator Deployment, RBAC, ServiceMonitor
│   ├── rollouts/                     # Argo Rollouts values
│   ├── secrets/                      # SealedSecrets (encrypted only)
│   └── tracing/                      # Tempo values
├── remediation/                      # remediator source code and tests
├── runbooks/                         # one runbook per alert
├── postmortems/                      # blameless write-ups of real events
├── load-tests/                       # k6 scenario and last results
├── scripts/                          # dev.sh, traffic.sh, incident.sh, loadtest.sh, validate.sh, verify-image.sh
├── docs/                             # incident run reports, terminal layout, images
├── docker-compose.yml                # quick local run without Kubernetes
├── Makefile
└── LICENSE                           # MIT
```

## 6. Quick start

> **Status of this section.** These steps were assembled from the commands used during the build. They have **not** been replayed on an empty machine. Expect to adjust.

Prerequisites: Docker, kind, kubectl, Helm, Terraform, Git, `kubeseal`, `gh` (optional), about 6 GB of free RAM for the full stack.

The ArgoCD Applications point at `github.com/sonujha78/prodguard` and the images at `ghcr.io/sonujha78/...`. If you fork, change those two places.

```bash
# 1. Cluster, namespaces, ingress, metrics-server
make cluster-up

# 2. ArgoCD, with longer repo-server timeouts for large charts
make argocd
make argocd-tune

# 3. Sealed Secrets controller
make sealed-secrets
# SealedSecrets are bound to the cluster key. In a new cluster, create your own:
PGPASS=$(openssl rand -hex 16)
kubectl create secret generic postgres-credentials -n data \
  --from-literal=POSTGRES_USER=orders --from-literal=POSTGRES_PASSWORD="$PGPASS" \
  --from-literal=POSTGRES_DB=orders --dry-run=client -o yaml \
  | kubeseal --controller-name sealed-secrets-controller --controller-namespace kube-system --format yaml \
  > platform/secrets/postgres-credentials.sealed.yaml
kubectl create secret generic orders-db -n apps \
  --from-literal=DATABASE_URL="postgresql://orders:${PGPASS}@postgres.data.svc.cluster.local:5432/orders" \
  --dry-run=client -o yaml \
  | kubeseal --controller-name sealed-secrets-controller --controller-namespace kube-system --format yaml \
  > platform/secrets/orders-db.sealed.yaml
unset PGPASS
git add platform/secrets && git commit -m "chore: seal secrets for this cluster" && git push

# 4. Hand everything to ArgoCD
kubectl apply -f gitops/bootstrap/root.yaml

# 5. Look around
./scripts/dev.sh preflight
./scripts/dev.sh forward        # ArgoCD :8089, Grafana :3000, Prometheus :9090, Alertmanager :9093, Loki :3100
./scripts/validate.sh           # 8 smoke checks
```

Application entry point through the ingress: `POST http://localhost:8088/orders` with `{"item":"keyboard","quantity":1,"amount":2499}`.

Without Kubernetes: `docker compose up -d --build` runs the two services on ports 8080 and 8081.

## 7. The build, phase by phase

### Phase 0: repository
Public repository, MIT license, topics, conventional commits. A `.gitignore` for Terraform state, kubeconfigs, secrets, Python and Go artefacts.

### Phase 1: services with failure switches built in
- **payments-svc (Go):** `/healthz`, `/readyz`, `/metrics`, `POST /charge`. Environment switches `PAYMENT_LATENCY_MS` and `PAYMENT_FAILURE_RATE` create latency and error incidents on demand. Graceful shutdown fails readiness first.
- **orders-api (FastAPI):** the same probes plus `/orders`, JSON structured logs, Prometheus request histogram, `orders_created_total` and `orders_failed_total{reason}`, optional OpenTelemetry. Switches: `STARTUP_FAIL` (CrashLoopBackOff), `READY_DELAY_SECONDS` (probe failures), `ENABLE_DEBUG_ENDPOINTS` (memory leak), `DB_POOL_MAX` (connection exhaustion).
- **First incident created:** payments at 100% failure gave three `HTTP 502` and `orders_failed_total{reason="payment"} 3.0`.

### Phase 2: containers
Multi-stage builds, non-root numeric UID 10001, `.dockerignore`. Verified with `id -u`: both containers report `10001`. Early sizes: payments-svc 23.8 MB, orders-api 271 MB. A `docker-compose.yml` runs both with health checks.

### Phase 3: Terraform and the cluster
`kind` cluster with one control plane and two workers, host ports 8088 and 8443 mapped to ingress, namespaces `apps`, `data`, `monitoring`, `argocd`, ingress-nginx and metrics-server through the Helm provider. Result: `Apply complete! Resources: 6 added`, three nodes `Ready`, ingress answering with its default 404. *A mistake here is described in [section 13](#13-mistakes-and-what-they-taught-me) (a kubeconfig was committed and removed).*

### Phase 4: one Helm chart for every service
Startup, readiness and liveness probes, resource requests and limits, HPA, PodDisruptionBudget, read-only root filesystem, dropped capabilities, `RuntimeDefault` seccomp, topology spread, `maxUnavailable: 0` and a `preStop` sleep for zero-downtime rollouts.

Observed behaviour: pods spread across both workers; deleting a pod recreated it within two seconds; `helm rollback` restored service after a failure was injected. One finding: immediately after a "successful" rollout, one request still hit an old pod and returned `201` instead of the expected `502`. A rollout finishing is not the same as all traffic having moved.

### Phase 5: state
- Postgres StatefulSet with a 1 Gi PVC and Redis (64 MB, LRU, no persistence).
- orders-api moved from an in-memory store to Postgres behind a pool (`DB_POOL_MAX=5`, an advisory lock around schema creation) with a read-through Redis cache that degrades to a miss on any error.
- Removing the in-memory store fixed an inconsistency: with two replicas, `GET /orders` returned different lists depending on the pod. After the change all six probes returned `3`.
- **Resilience tests:** deleting every orders-api pod at once produced a window of about four seconds of `503` (`10: 503, 11: 503, 12: 503, 14: 200`). A `rollout restart` produced **30 of 30** `200`. Deleting `postgres-0` kept all rows. Scaling Redis to zero kept orders-api answering `200`. Cache metrics afterwards: `hit 3, miss 2` on one pod and `hit 3, error 1` on the other (the error is the Redis outage).

### Phase 5B: secrets and backups
- **Sealed Secrets** controller 0.40.0. The Helm repository URL for the project had moved (the old `bitnami-labs` Pages URL returned 404), so the controller is installed from the official release manifest and recorded in the `Makefile`. The private key is backed up outside the repository.
- **Backups:** CronJob every six hours (`0 */6 * * *`), `pg_dump -Fc` to a temp file then an atomic rename, seven days of retention.
- **Restore test:** a Job restores the newest dump into a scratch database, counts rows and drops it. Result: `rows restored: 3`, `restore test passed`.

### Phase 6: CI
Workflow jobs: Gitleaks over full history, orders-api tests (Python 3.12), payments-svc tests (Go), Terraform `fmt`/`init`/`validate`, `helm lint`, a report-only Trivy misconfiguration scan, then build, scan and publish per image, and finally a job that commits the new image tag. Every action is pinned by commit SHA, and the workflow token is read-only except where needed.

**The first run failed on purpose.** Trivy found 42 fixable HIGH or CRITICAL issues and nothing was published (see [PM-002](postmortems/PM-002-trivy-gate-blocked-release.md)). After upgrading Go, Alpine, Debian layers, Starlette and FastAPI, a local scan reported 0 findings and CI went green. Dependabot opened 10 to 15 pull requests in its first minutes; they were closed and the configuration now groups and limits them.

### Phase 7: GitOps
`gitops/bootstrap/root.yaml` is the only object applied by hand. It creates every other Application from `gitops/apps/` with sync waves (secrets, then data, then services).

- **Cutover:** `helm uninstall`, then ArgoCD took over. Result: all Applications `Synced` and `Healthy`, order count preserved.
- **Self-heal test (drift):** `kubectl set env deploy/payments-svc PAYMENT_FAILURE_RATE=1`. Fifty seconds later the live value was back to `"0"` and an order returned `201`.
- **Closing the loop:** CI commits `chore(gitops): deploy sha-xxxxxxx [skip ci]`; the loop was observed end to end. A push of `ac20ab3` produced bot commit `c525c48`, and both Deployments ran `sha-ac20ab3` minutes later.
- **ArgoCD timeouts:** a large chart failed with `DeadlineExceeded`; see [PM-007](postmortems/PM-007-argocd-manifest-timeout.md).

### Phase 8: observability
kube-prometheus-stack through ArgoCD with trimmed resources (`kind` hides control-plane metrics, so those scrapes are disabled). ServiceMonitors scrape orders-api and payments-svc; Loki and Alloy collect logs for the `apps` and `data` namespaces; Grafana has Loki and Tempo datasources.

- Grafana was `OOMKilled` at a 256Mi limit ([PM-001](postmortems/PM-001-grafana-oomkilled.md)).
- A Prometheus detail worth remembering: `increase()` needs at least two samples per series. A 30-request burst returned `0`; a steady one request per second for a minute returned `59.6`.
- Logs: orders-api JSON lines with `message`, `method`, `path`, `status` and `duration_ms` were queryable in Loki and in Grafana Explore.

#### Tracing status
Tempo is deployed (`tempo-0` is `Running`) and orders-api exports OTLP/HTTP traces straight to it. **Verified:** the Tempo search API returned traces for orders-api, and a TraceQL search for `POST` spans returned a trace with the request span and a child span for the call to payments-svc. One bug was found on the way: the Grafana datasource pointed at port 3100 while Tempo's API listens on 3200 (fixed in a later commit). The Go service (payments-svc) has no tracing code of its own, so its internal work is not traced. The Tempo Helm chart is reported as deprecated by Helm.

### Phase 9: SLOs and alerts
See [section 8](#8-slos-alerts-and-routing).

### Phase 10: canary releases
orders-api runs as an Argo Rollout. Details in [PM-003](postmortems/PM-003-canary-catches-bad-release.md) and [PM-004](postmortems/PM-004-rollout-paused-four-hours.md). Summary of measured results:

| Release | Result |
|---|---|
| Cutover from Deployment to Rollout | 6 of 143 requests failed, in one instant |
| Harmless change | 0 failed of 317, promoted to 100% |
| Bad `PAYMENTS_URL` | 5 of 232 failed, analysis `Failed`, rollout aborted, Git revert restored `Healthy` (20 of 20 requests succeeded) |

### Phase 11: network policies and Kyverno
- **NetworkPolicies (ingress only):** default deny in `apps` and `data`, explicit allows (see the [diagram](#35-namespaces-and-allowed-network-paths)). They were tested by hand before being committed:

| Test | Result |
|---|---|
| Before: pod in `default` to Postgres 5432 | `open`, `exit=0` |
| After: same pod to Postgres 5432 | `Connection timed out`, `exit=1` |
| After: orders-api to Postgres 5432 | `connected` |
| After: application traffic for 15 s | 14 correct, 0 wrong; all pods `1/1`; 0 scrape targets down |

- **Kyverno (audit mode):** four `ValidatingPolicy` objects for the `apps` and `data` namespaces: no `latest` tag, memory limits required, run as non-root, no privileged containers. The classic `ClusterPolicy` is deprecated and was scheduled for removal in Kyverno 1.20, so the newer policy type is used. Results from the PolicyReports:

| Object | pass | fail |
|---|---|---|
| ProdGuard pods, ReplicaSets and Deployments | 4 | 0 |
| `bad-demo` (`nginx:latest`, no limits, root) | 1 | **3** |

### Phase 12: chaos
See [section 9](#9-chaos-experiments-and-results).

### Phase 13: runbooks and postmortems
Five runbooks and eight postmortems from real events. See [section 12](#12-runbooks-and-postmortems).

### Phase 14: auto-remediation
A FastAPI webhook receiver for Alertmanager.

| Control | Value |
|---|---|
| Allow-list | `PostgresBackupStale` creates a backup Job; `OrdersErrorBudgetBurnFast` and `OrdersDatabaseErrors` collect diagnostics (pod state and recent error logs), read-only |
| Cooldown | 30 minutes per alert (`COOLDOWN_SECONDS=1800`) |
| Hourly cap | 6 actions (`MAX_ACTIONS_PER_HOUR`) |
| Dry run | `DRY_RUN` switch |
| Audit | one JSON line per decision (`done`, `skipped`, `error`) |
| RBAC | read pods and logs in `apps` and `data`; read the backup CronJob and create Jobs in `data`; nothing else |
| Webhook behaviour | always answers `200`, so a failed action cannot cause a retry storm |

**Deliberately not automated:** restarting or scaling workloads. ArgoCD self-heal would revert hand changes, so such actions would be pointless.

Verification: 8 unit tests passed, the image scan was clean, and in the cluster:

| Step | Result |
|---|---|
| Diagnostics alert | `done`, pods `apps: 6, data: 6` |
| Backup alert | `done`, `backup-auto-1797326930` `Complete` in 4 s; CronJob `lastSuccessfulTime` advanced |
| Same alert again | `skipped`, reason `cooldown` |
| Real alert during chaos | audit log showed `OrdersDatabaseErrors`, `collect_diagnostics`, `done` |

### Phase 15: load test and validation
See [section 10](#10-load-test). `scripts/validate.sh` runs eight smoke checks (all ArgoCD Applications synced and healthy, Rollout healthy, order creation through the ingress, Prometheus targets up, Loki logs present, backup newer than 8 hours, Alertmanager routing, remediator available). Final run: **8 of 8 PASS**.

### Phase 16: packaging
This README, the postmortems and the explainer image.

## 8. SLOs, alerts and routing

**SLOs for `POST /orders`:** 99.5% of requests without a 5xx, and p95 latency under 500 ms. Prometheus retention is two days, so the longest window used is one day and a full 30-day budget is not computed.

| Alert | Condition | For | Severity |
|---|---|---|---|
| `OrdersErrorBudgetBurnFast` | 5xx ratio above 0.072 (14.4x burn) on 1 h **and** 5 m | 2 m | critical |
| `OrdersErrorBudgetBurnMedium` | above 0.03 (6x) on 6 h and 30 m | 15 m | warning |
| `OrdersErrorBudgetBurnSlow` | above 0.015 (3x) on 1 d and 2 h | 1 h | warning |
| `OrdersLatencyP95High` | p95 above 500 ms | 5 m | warning |
| `OrdersDatabaseErrors` | any failed order with reason `database` in 5 m | 2 m | critical |
| `PostgresBackupStale` | last successful backup older than 8 h | 10 m | warning |
| `ContainerOOMKilled` | restarts increased and last reason is `OOMKilled` | none | warning |

Every alert carries a `runbook_url`. Recording rules cover error ratios over six windows and p95 latency. The numerator uses `or vector(0)` so the ratio stays defined when no errors exist.

**Alertmanager routing** (verified with `amtool config routes test`):

| Labels | Receiver |
|---|---|
| `severity=critical` | `oncall-critical` |
| `severity=warning` | `team-warning` |
| `Watchdog`, `InfoInhibitor` | `null` |

Both real receivers post to the remediator webhook; no chat integration is configured. Inhibition: a critical alert silences warning alerts with the same name and namespace, and a fast burn silences the medium and slow burns.

**What the alerts did in practice**
- Sustained 100% payment failure: `OrdersErrorBudgetBurnFast` went pending, then firing two minutes later.
- 200 s database outage: `OrdersDatabaseErrors` fired at +171 s; the burn alert did not, because the one-hour window stayed at 0.012 ([PM-005](postmortems/PM-005-short-outage-did-not-trip-slo-alert.md)).
- `PostgresBackupStale` fired for real after a 16 h 45 min gap ([PM-006](postmortems/PM-006-stale-postgres-backup.md)).

## 9. Chaos experiments and results

Chaos Mesh experiments live in `platform/chaos/experiments/` and are deliberately **not** managed by ArgoCD (self-heal would keep re-running them). `scripts/incident.sh <name>` applies one, sends one order per second, records which alerts fire and when, removes the fault, measures recovery and writes a report to `docs/incidents/`.

| Experiment | Fault | Orders (ok / failed) | Alert | Recovery | Notes |
|---|---|---|---|---|---|
| `partition-postgres` | orders-api cut off from Postgres for 200 s | 135 / **192** | `OrdersDatabaseErrors` at **+171 s** | first order OK **+12 s** after removal | Remediator ran diagnostics (audit log). Burn-rate alert did not fire ([PM-005](postmortems/PM-005-short-outage-did-not-trip-slo-alert.md)) |
| `network-delay-payments` | 800 ms (±50 ms) delay for 420 s | 303 / 0 | `OrdersLatencyP95High` at **+361 s** | immediate | Fired as soon as the 5-minute `for` allowed |
| `redis-failure` | cache pod failure for 150 s | 287 / 0 | none | immediate | Graceful degradation works. Redis container restarted |
| `pod-kill-orders` | one orders-api pod killed (120 s run) | 258 / 0 | none | immediate | No container restarts: the pod was replaced |
| `memory-stress-orders` | 400 MB stress on a 256Mi limit (150 s) | 288 / 0 | **none** | immediate | One orders-api container was **OOMKilled**, with no alert. This gap led to the `ContainerOOMKilled` alert and a runbook |

Two honest notes about the runner itself. The first version crashed on an empty associative array (`set -u`), leaving two reports incomplete, and it counted an alert that was still firing from the previous experiment as new. Both were fixed and three experiments were re-run; the table shows the re-run results for those three.

## 10. Load test

Scenario (`load-tests/orders.js`): ramp to 10 virtual users, hold, ramp to 40, hold, ramp down, about 4.5 minutes. Thresholds: failed requests under 1%, p95 under 500 ms.

| Metric | Run 1 | Run 2 |
|---|---|---|
| Requests | 10,910 | 11,008 |
| Throughput | 40.3 per second | 40.7 per second |
| p95 latency | 177 ms | **141 ms** |
| Average latency | 50 ms | 45 ms |
| Failed | **0.00%** | **0.00%** |
| Thresholds | passed | passed |

**Autoscaling in run 2** (HPA target: 70% CPU): the HPA went from 3 to 4 to **5 replicas**, which is its configured maximum, and average CPU against the request reached about **336%**. In other words, at 40 requests per second the service was at its replica ceiling and CPU-bound against its request; latency still held. Run 2 ran while one extra canary pod existed.

## 11. Security posture

**In place**
- Non-root containers (UID 10001), read-only root filesystem, all capabilities dropped, `RuntimeDefault` seccomp, no service account token mounted for the apps.
- Trivy gate in CI (fails on fixable HIGH or CRITICAL); local script runs the same check.
- Gitleaks on every push with full history.
- Secrets are SealedSecrets; the Sealed Secrets key is backed up outside the repository.
- GitHub Actions pinned by commit SHA; least-privilege workflow permissions.
- NetworkPolicies: default deny ingress in `apps` and `data`, with explicit allows, tested to block stray access.
- Kyverno audit policies and PolicyReports.
- Remediator RBAC limited to reading pods and logs and creating Jobs from one CronJob.
- Images are tagged by commit SHA, never `latest`.

**Not in place (see limitations):** egress policies, TLS, authentication on the ingress, image signing, digest pinning, off-cluster backups.

## 12. Runbooks and postmortems

**Runbooks** (`runbooks/`), each linked from its alert:

| Runbook | Alert |
|---|---|
| `orders-error-budget-burn.md` | the three burn-rate alerts |
| `orders-high-latency.md` | `OrdersLatencyP95High` |
| `database-unavailable.md` | `OrdersDatabaseErrors` |
| `postgres-backup-stale.md` | `PostgresBackupStale` |
| `container-oomkilled.md` | `ContainerOOMKilled` |

**Postmortems** (`postmortems/`), written from real terminal output, with unproven causes labelled as such:

| ID | Event |
|---|---|
| [PM-001](postmortems/PM-001-grafana-oomkilled.md) | Grafana CrashLoopBackOff from OOMKilled |
| [PM-002](postmortems/PM-002-trivy-gate-blocked-release.md) | Trivy gate blocked the first release (42 findings) |
| [PM-003](postmortems/PM-003-canary-catches-bad-release.md) | Canary aborted a bad release automatically |
| [PM-004](postmortems/PM-004-rollout-paused-four-hours.md) | Rollout paused for four hours without an alert |
| [PM-005](postmortems/PM-005-short-outage-did-not-trip-slo-alert.md) | Short outage did not trip the SLO alert |
| [PM-006](postmortems/PM-006-stale-postgres-backup.md) | Postgres backup stale for 16 h 45 min |
| [PM-007](postmortems/PM-007-argocd-manifest-timeout.md) | ArgoCD could not render a large chart |
| [PM-008](postmortems/PM-008-repository-hygiene.md) | Kubeconfig in public history; sealed secrets ignored |

## 13. Mistakes and what they taught me

I kept these in on purpose. Each one is a real thing that happened during the build.

| What happened | What it taught me |
|---|---|
| A generated kubeconfig was committed to the public repository | Generated files go into `.gitignore` before the first commit; read `git status` before every push |
| `.gitignore` contained `secrets/` and silently excluded the sealed secrets | "Commit succeeded" is not "everything was committed" |
| My scan helper printed "clean" when the image had failed to build | A security check must separate "found nothing" from "did not run" |
| `pip` pins from a Python 3.14 laptop did not match the Python 3.12 container | Resolve dependencies on the runtime the container uses; make CI match |
| The first FastAPI upgrade conflicted with a pinned OpenTelemetry SDK | Upgrade dependency families together |
| The Sealed Secrets chart URL had moved and returned 404 | Third-party URLs change; keep a fallback and record the working path |
| Large Helm charts timed out in ArgoCD and downloads timed out locally | Look at `.status.conditions`, not only the health column; "Healthy" can mean "nothing created yet" |
| A 256Mi memory limit killed Grafana | Measure before trimming; alert on OOM kills |
| A canary with no traffic paused a rollout for four hours | Safe defaults need an alert, or they fail silently |
| A 200 s outage did not trip the SLO alert | Burn-rate alerts and cause-based alerts cover different failure shapes |
| `increase()` returned 0 for a short burst | Rate functions need two samples per series |
| Output pasted into a terminal ran as commands | Keep a dedicated terminal for commands and copy output elsewhere |
| A deprecated Kyverno policy type was about to be removed | Check the project's release notes before writing policies |

## 14. Known limitations

- **One laptop.** A `kind` cluster is not highly available. Prometheus and Alertmanager run as single replicas.
- **Egress is open.** NetworkPolicies cover ingress only.
- **Backups share the cluster** with the database. If the cluster dies, so do the backups. A real setup copies them off-cluster.
- **Tracing is only partly exercised** and the Go service is not instrumented (see [tracing status](#tracing-status)).
- **No TLS and no authentication** on the ingress; the ArgoCD and Grafana UIs are reached by port-forward.
- **The cutover to a Rollout caused a brief error spike** (6 of 143 requests).
- **Readiness does not cover payments**, so a bad payments URL passes readiness and only the canary analysis catches it.
- **Remediator state is in memory** (cooldowns reset when the pod restarts), so it runs as a single replica with the `Recreate` strategy.
- **Chaos Mesh's daemon is privileged.** In a real cluster it would live in a tightly controlled namespace.
- **The HPA ceiling of 5 pods was reached** at 40 requests per second.
- **The bootstrap from an empty machine was not replayed**, and sealed secrets must be recreated for a new cluster.
- **`apps/frontend` is an empty placeholder.**
- **An unexplained backup anomaly** is recorded in [PM-006](postmortems/PM-006-stale-postgres-backup.md).
- **Tempo's Helm chart is deprecated.**

## 15. What I would do next

- Replay the whole bootstrap on a clean machine and automate it.
- Copy backups off-cluster and run the restore test on a schedule.
- Alert on a Rollout paused for more than 15 minutes, and add a synthetic probe so canary analysis always has data.
- Add egress policies and move to a CNI with richer policy features in a real cluster.
- Instrument the Go service and replace the deprecated Tempo chart.
- Add image signing and base image digest pinning.
- Add a shorter-window burn-rate pair for very fast failures.
- Move chat notifications on top of the existing receivers.

## 16. Resource footprint

Host: 14 GiB of RAM. At the end of the build, with every component running, about 9.6 GiB was in use and about 5.2 GiB remained available. Before observability was installed the three `kind` nodes used roughly 1.3 GiB, 0.5 GiB and 0.7 GiB. Resource requests and limits are set on every workload, and several components were trimmed (Prometheus 2-day retention, a single replica for most things, optional components such as the Kyverno cleanup controller disabled).

## 17. Developer workflow

Four terminals made the work manageable (also in `docs/DEV-TERMINALS.md`):

| Terminal | Purpose | Command |
|---|---|---|
| T1 main | day-to-day work | `./scripts/dev.sh preflight` |
| T2 forwards | UIs for ArgoCD, Grafana, Prometheus, Alertmanager, Loki | `./scripts/dev.sh forward` |
| T3 watch | live Applications, pods and Rollout | `watch -n 5 'kubectl get applications -n argocd; kubectl get pods -n apps'` |
| T4 traffic | steady traffic | `./scripts/traffic.sh 60` |

Helper scripts: `dev.sh` (preflight, forward, status, ArgoCD password), `traffic.sh`, `incident.sh`, `loadtest.sh`, `validate.sh`, `verify-image.sh`. Make targets: `cluster-up`, `cluster-down`, `argocd`, `argocd-tune`, `sealed-secrets`, `incident-<experiment>`, `chaos-stop`, `load-test`, `validate`, `dev-preflight`, `dev-forward`, `dev-status`.

Working rules that kept the system honest:

1. Fix through Git. ArgoCD reverts hand edits within seconds.
2. Run `git pull --rebase origin main` before every push (the CI bot also commits to `main`).
3. Put `[skip ci]` on commits that only change values or experiments, otherwise each one triggers a canary.
4. Check the rendered output before and after a refactor (`helm template` diff) so a refactor changes nothing by accident.

<!--
SCREENSHOTS (uncomment after adding the files under docs/images/screenshots/):

## Screenshots
| | |
|---|---|
| ![ArgoCD](docs/images/screenshots/argocd-apps.png) | ![Grafana](docs/images/screenshots/grafana-namespace-pods.png) |
| ![Loki](docs/images/screenshots/loki-logs.png) | ![Alert firing](docs/images/screenshots/alert-firing.png) |
| ![Rollout](docs/images/screenshots/rollout-tree.png) | ![Trace](docs/images/screenshots/tempo-trace.png) |
-->

## License

MIT. See [LICENSE](LICENSE).
