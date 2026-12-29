# Cloud-Native Web Application with Kubernetes Autoscaling and Zero-Downtime Deployment

## Project Overview

This hands-on project packages a Python FastAPI application in a non-root container, deploys it to GKE using Helm, scales it using Kubernetes HPA, and observes it with Prometheus and Grafana. GitHub Actions tests, scans, builds, and deploys a commit-tagged image using short-lived Google Cloud credentials. An optional EKS path is included. This is a learning reference, not a substitute for a production security review.

## Problem Statement

Traffic varies and deployments can interrupt users. A fixed number of manually updated servers is difficult to operate reliably. This project demonstrates health-aware replacement and workload-driven replica scaling with observable outcomes.

## Project Objectives

Build locally, ship the same container to a managed cluster, test scaling and rollout availability, and explain the result with evidence rather than assuming success.

## Features

- FastAPI endpoints, structured logs, bounded CPU work, and Prometheus metrics.
- Docker, Kubernetes, Helm, GKE, optional EKS, and GitHub Actions OIDC.
- Rolling updates, HPA, PodDisruptionBudget, probes, non-root security contexts.
- Prometheus ServiceMonitor, Grafana dashboard, and five k6 scenarios.

## Technology Stack

Python/FastAPI serves HTTP; Docker packages it; Kubernetes runs containers; GKE/EKS manage control planes; Helm manages Kubernetes releases; GitHub Actions automates delivery; Prometheus stores metrics; Grafana graphs them; k6 generates test traffic.

## Architecture Diagram

```mermaid
flowchart LR
  U[User / k6] --> LB[Cloud load balancer or ingress]
  LB --> S[ClusterIP Service]
  S --> P1[Ready application pod]
  S --> P2[Ready application pod]
  MS[Metrics Server] --> H[HPA]
  H --> D[Deployment replicas]
  D --> P1
  D --> P2
  P1 -->|/metrics| PR[Prometheus]
  P2 -->|/metrics| PR
  PR --> G[Grafana]
```

## Architecture Explanation

A load balancer or ingress sends traffic to the Service, which selects ready Pods. Each Pod serves the app and `/metrics`. Prometheus discovers the ServiceMonitor and scrapes each Pod; Grafana queries Prometheus. Separately, Metrics Server supplies resource utilization to HPA; Prometheus is not required for CPU HPA. The nodes must have room for both scaled Pods and rolling-update surge Pods.

## Project Directory Structure

```text
app/                    FastAPI, HTML, CSS, JavaScript
tests/                  API tests
Dockerfile              multi-stage container build
docker-compose.yml      local container
kubernetes/             standalone learning manifests and CI RBAC template
helm/cloud-native-app/  canonical deployment chart and values
.github/workflows/      CI and GKE deployment
monitoring/grafana/     dashboard JSON
load-testing/           k6 scenarios
scripts/                setup, deploy, cleanup helpers
docs/                   detailed operational guides
```

## Prerequisites

Local: Python 3.12, Git, Docker/Compose. For Kubernetes: kubectl, Helm 3, k6, a reachable cluster with Metrics Server, and permission to create namespaced resources. For GKE: Google Cloud CLI, `gke-gcloud-auth-plugin`, a billed project, and the permissions listed in [the deployment guide](docs/deployment.md). Commands below run in a **local terminal** unless noted. Cloud resources cost money; ask an administrator for setup when necessary.

## Local Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
ruff check app tests
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. In another local terminal: `curl http://127.0.0.1:8000/api/info`. `/health` returns `{"status":"ok"}`; `/ready`, `/api/version`, `/api/work?iterations=1000`, `/metrics`, and `/docs` are also available. Set `APP_VERSION`, `APP_NAME`, `MAX_WORK_ITERATIONS`, `MAX_CONCURRENT_WORK`, and `LOG_LEVEL` as environment variables before starting. The work endpoint is intentionally CPU intensive, rejects inputs above its configured maximum, and limits concurrent work per process; restrict its network access in real environments.

## Docker Setup

```bash
docker build -t cloud-native-app:local .
docker run -d --name cloud-native-demo -p 127.0.0.1:8000:8000 cloud-native-app:local
docker logs cloud-native-demo
curl -fsS http://127.0.0.1:8000/health
docker stop cloud-native-demo
docker rm cloud-native-demo
docker compose up --build -d
docker compose logs -f app
docker compose down
```

Docker instructions and registry push commands are explained in [deployment](docs/deployment.md#container-image). Do not run both examples on the same host port simultaneously.

## Kubernetes Setup

Check your target first: `kubectl config current-context` and `kubectl get nodes`. The raw manifests are an alternative to Helm, not an additional deployment. Replace the image placeholder in [deployment.yaml](kubernetes/deployment.yaml), then run `kubectl apply -f kubernetes/namespace.yaml` followed by `kubectl apply -f kubernetes/serviceaccount.yaml -f kubernetes/configmap.yaml -f kubernetes/deployment.yaml -f kubernetes/service.yaml -f kubernetes/hpa.yaml -f kubernetes/pdb.yaml`. Do not apply the placeholder Secret or Ingress without editing them. Raw resource names differ from the Helm examples below. See [architecture](docs/architecture.md) for all objects and networking.

## GKE Deployment Guide

Follow the complete [GKE guide](docs/deployment.md#gke-primary) for CLI setup, billing, identity, node autoscaling, registry, cluster creation, access, and cleanup. It creates billable resources and requires appropriate project permissions. Review all placeholders and commands before running.

## Optional EKS Deployment Guide

The [EKS guide](docs/deployment.md#eks-optional) explains ECR, eksctl, credentials, Metrics Server, node autoscaling prerequisites, and cleanup. The GitHub deployment workflow targets GKE only; EKS deployment is manual.

## Helm Deployment Guide

Helm is a package manager for Kubernetes. A chart contains templates and default values; values files override settings. Install monitoring first if using production values, because the ServiceMonitor CRD must exist. In a local terminal configured for your cluster:

```bash
helm lint helm/cloud-native-app
helm template demo helm/cloud-native-app -f helm/cloud-native-app/values-prod.yaml
export IMAGE_REPOSITORY='<REGION>-docker.pkg.dev/<PROJECT>/<REPOSITORY>/cloud-native-app'
export IMAGE_TAG='<PUSHED_IMMUTABLE_TAG>'
helm install demo helm/cloud-native-app -n cloud-native --create-namespace -f helm/cloud-native-app/values-prod.yaml --set-string image.repository="$IMAGE_REPOSITORY" --set-string image.tag="$IMAGE_TAG" --set-string env.APP_VERSION="$IMAGE_TAG" --wait
helm upgrade demo helm/cloud-native-app -n cloud-native -f helm/cloud-native-app/values-prod.yaml --set-string image.repository="$IMAGE_REPOSITORY" --set-string image.tag="$IMAGE_TAG" --set-string env.APP_VERSION="$IMAGE_TAG" --atomic --wait
helm history demo -n cloud-native
helm rollback demo <REVISION> -n cloud-native --wait
helm uninstall demo -n cloud-native
```

For deployment without monitoring, omit `-f .../values-prod.yaml` or explicitly set `--set monitoring.serviceMonitor.enabled=false`. `values-dev.yaml` and `values-prod.yaml` are overrides, not independent charts. `bash scripts/deploy.sh` uses the image variables above and production values.

## CI/CD Pipeline Explanation

```mermaid
flowchart LR
  PR[Pull request] --> CI[Lint, test, Helm render, image scan]
  M[Push to main] --> CI
  CI -->|successful main push| APPROVE[Protected production environment]
  APPROVE --> OIDC[GitHub OIDC to Google Workload Identity]
  OIDC --> BUILD[Build, scan and push SHA image]
  BUILD --> DEPLOY[Helm atomic upgrade]
  DEPLOY --> SMOKE[Rollout and smoke tests]
```

Configure the GitHub environment, OIDC provider, registry permissions, and Kubernetes RBAC as described in [CI/CD](docs/cicd.md). The deployment job runs in **GitHub Actions**, not on your laptop. Configure branch protection and required reviewers. No cloud key is committed or stored as a GitHub secret.

To publish this project, create an empty GitHub repository, then run in the **local terminal** after reviewing its contents and license:

```bash
git init
git add .
git commit -m "Add cloud-native Kubernetes project"
git branch -M main
git remote add origin https://github.com/<OWNER>/<REPOSITORY>.git
git push -u origin main
```

Authenticate using your normal GitHub credential manager or SSH setup. Replace the URL placeholders; never put tokens in the URL or repository. If the directory is already a Git repository, inspect its existing history and remote before running these commands.

## Autoscaling Configuration

HPA uses `autoscaling/v2`, CPU requests of 100m, 60% average utilization, minimum 2 and maximum 10 replicas. It reads Metrics Server, not Grafana. See [autoscaling](docs/autoscaling.md) for the calculation and node scaling.

## Autoscaling Demonstration

```mermaid
flowchart LR
  K[k6 work requests] --> CPU[Pod CPU rises]
  CPU --> MET[Metrics Server]
  MET --> HPA[HPA computes desired replicas]
  HPA --> POD[Deployment adds Pods]
  POD -->|insufficient capacity| NODE[Node autoscaler adds nodes]
```

Use only a system you own or are explicitly authorized to test. Expose a controlled endpoint, then run `BASE_URL=http://<AUTHORIZED_HOST> k6 run load-testing/load.js`. Watch `kubectl -n cloud-native get hpa -w`, `kubectl -n cloud-native get pods -w`, and `kubectl -n cloud-native top pods`. Lower traffic and wait at least five minutes plus metric collection delays for scale-down. Load, thresholds, work limits, and cost are explained in [autoscaling](docs/autoscaling.md).

## Zero-Downtime Deployment

The two-replica minimum, readiness probes, `maxUnavailable: 0`, `maxSurge: 1`, graceful shutdown, and PDB reduce interruptions. They do **not** guarantee zero downtime: node capacity, load balancer draining, failures, network propagation, client timeouts, and application compatibility matter. The PDB controls voluntary disruptions, not Deployment rolling updates. Follow the measured rollout and rollback procedure in [autoscaling](docs/autoscaling.md#rollout-availability-experiment).

## Prometheus Setup

Install kube-prometheus-stack and its CRDs before enabling the chart's ServiceMonitor. The concrete commands, security considerations and PromQL examples are in [monitoring](docs/monitoring.md). Prometheus scrapes `/metrics` on each discovered Pod periodically.

## Grafana Setup

Port-forward Grafana locally, retrieve the generated password securely, and import [dashboard.json](monitoring/grafana/dashboard.json). kube-prometheus-stack normally provisions the Prometheus datasource. See [monitoring](docs/monitoring.md) for commands, datasource selection, interpretation, and screenshots.

## k6 Load Testing

Use `smoke.js`, `load.js`, `stress.js`, `spike.js`, or `availability.js` from [load-testing](load-testing/). `BASE_URL` selects the authorized target and `WORK_ITERATIONS` controls bounded CPU work. For a machine-readable report:

```bash
mkdir -p load-testing/results
BASE_URL=http://<AUTHORIZED_HOST> k6 run --summary-export load-testing/results/load-summary.json load-testing/load.js
```

The <1% HTTP failures and p95 <500 ms thresholds are demonstration targets, not guarantees. Concurrency limits can intentionally produce HTTP 429 responses under load. Store results outside Git and redact sensitive URLs before sharing.

## Monitoring Results

No results are fabricated: run the experiment and record timestamp, cluster size, configuration, k6 summary, HPA desired/current replicas, peak CPU, p95 latency, errors, and observations in your report. Grafana scrape availability is not a user-facing availability SLO. See [monitoring](docs/monitoring.md#report-template).

## Screenshots

After running the tests, capture the app homepage, HPA and Pod watch output, k6 summary, Grafana dashboard, and rollout history. Redact hostnames, project IDs, and credentials before publication. Suggested filenames and steps are in [monitoring](docs/monitoring.md#screenshots).

## Troubleshooting

See [troubleshooting](docs/troubleshooting.md) for image pulls, pending Pods, missing metrics, ServiceMonitor discovery, GitHub authentication, and rollout failures.

## Security Best Practices

Do not expose `/api/work`, `/metrics`, Prometheus, or Grafana publicly without authentication, network controls, and appropriate rate limiting. Use TLS and a maintained ingress/controller for real traffic. The container runs non-root, drops capabilities, uses a read-only filesystem, and has no mounted Kubernetes API token. Secrets are not included; Kubernetes Secrets are base64 encoded, not encrypted by default. Use a managed secrets solution, encryption at rest, and least-privilege RBAC. Pin action SHAs, base image digests, and transitive dependencies after review; update and rescan regularly. These examples do not configure network policies or TLS automatically.

## Cost Considerations

GKE/EKS control planes, nodes, node disks, public load balancers, addresses, logs, metrics storage, registry storage, and network egress may incur charges even when the app is idle. Node autoscaling and load tests can increase costs. Prices and free tiers vary by region and date; check the provider pricing calculator and billing dashboard, set budgets, and obtain approval before creating resources.

## Cleanup Instructions

Stop k6; uninstall application and monitoring; remove public services, cluster, node groups, registry images/repository, reserved addresses and logs according to [deployment cleanup](docs/deployment.md#cleanup). `CONFIRM=yes bash scripts/cleanup.sh` removes only the application Helm release. Verify billing resources afterwards; deleting a namespace alone does not necessarily remove all cloud resources.

## Key Learnings

Separate readiness from liveness, reserve CPU for meaningful HPA utilization, observe actual behavior, control deployment identity, and design for failure rather than claiming guaranteed availability.

## Interview Questions

1. Why CPU requests? HPA CPU utilization is relative to requested CPU, and scheduling uses requests.
2. Why readiness? Services avoid Pods not ready to serve requests.
3. HPA versus node autoscaler? HPA changes Pods; node autoscaling adds/removes infrastructure for unschedulable capacity.
4. What does a PDB protect? Certain voluntary disruptions, not node crashes or the Deployment rolling-update policy.
5. Why OIDC? Short-lived, scoped cloud credentials replace stored long-lived service-account keys.
6. Why can a rollout still fail? Insufficient capacity, readiness failures, routing delays, application errors, and dependencies.

## Future Improvements

Add automated end-to-end cluster tests, TLS and authentication, network policies, SLO alerts, secret management, infrastructure as code, multi-zone resilience tests, dependency lockfiles, signed images, and progressive delivery. Validate every addition against your organization's requirements.