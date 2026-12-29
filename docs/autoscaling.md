# Autoscaling and deployment experiments

## How HPA works

Kubelets measure container CPU; Metrics Server aggregates the resource metrics API. The HPA controller periodically compares average CPU usage to each container's CPU **request**, not its CPU limit. Approximately: `desired = ceil(current replicas * current utilization / target utilization)`, subject to tolerance, missing/not-ready metrics, min/max limits, scaling policies, and stabilization. For example, 2 Pods at 120% of requested CPU and a 60% target suggest 4 Pods. New Pods take time to schedule, start, become ready, and appear in metrics. Traffic increases can cause scale-up; after traffic decreases, this chart retains recent higher recommendations for a 300-second scale-down stabilization window to reduce flapping. It does not mean scale-down happens exactly at five minutes.

HPA changes Pod count; node autoscaling changes node capacity when Pods cannot schedule and later removes suitable underused nodes. Node scaling has its own bounds and delays. GKE Standard node autoscaling is enabled in the cluster command; EKS requires a separately installed autoscaler or Karpenter. Resource quotas, node pool maximums, IP exhaustion and cloud quotas can still block scale-up.

## Demonstration

Only test systems you own or are explicitly authorized to test. Expose a controlled target as described in [deployment](deployment.md); use its load-balancer URL, not a local `kubectl port-forward`, which selects only one backend Pod. Restrict access to your test client. Generate traffic from outside the cluster or another approved environment with sufficient capacity. Adjust workload/VUs to suit the cluster and budget. The maximum iterations are set by `MAX_WORK_ITERATIONS`; the default `WORK_ITERATIONS` is 500000. Requests above capacity can receive 429, and requests may exceed p95 or error thresholds; that is useful evidence, not proof of failure in k6.

```bash
kubectl get apiservices | grep metrics.k8s.io
kubectl -n cloud-native get hpa
kubectl -n cloud-native describe hpa demo-cloud-native-app
kubectl -n cloud-native top pods
kubectl -n cloud-native get pods -w
```

In separate local terminals:

```bash
kubectl -n cloud-native get hpa -w
```

```bash
mkdir -p load-testing/results
BASE_URL='http://<AUTHORIZED_LOAD_BALANCER>' WORK_ITERATIONS=500000 k6 run --summary-export load-testing/results/load-summary.json load-testing/load.js
```

The load scenario ramps to 10, 50, 100, then 200 virtual users and down. A virtual user is not requests per second; actual request rate depends on latency and sleep. Test smoke, stress, and spike scripts similarly. High loads may overwhelm your client, the service, or budget. Watch HPA desired/current and Pod readiness; stop k6 and observe scale-down after stabilization. Correlate k6 timestamps/RPS and failures with Grafana CPU, available replicas and HPA desired/current. HPA may not reach 10 if workload is insufficient or constrained. Metrics Server warmup and a small cluster may delay results.

## Rollout availability experiment

Use a real load-balanced endpoint with multiple backends. Build and push **two distinct immutable image tags** from committed version 1 and version 2 sources following [deployment](deployment.md#container-image); both can use the same source with distinct version labels for a basic rollout test. Set `IMAGE_REPOSITORY` to your registry, `V1` and `V2` to the pushed tags, and `BASE_URL` to your authorized load balancer. Create the first release after installing monitoring:

```bash
export IMAGE_REPOSITORY='<REGISTRY_IMAGE>' V1='<PUSHED_V1_TAG>' V2='<PUSHED_V2_TAG>'
export BASE_URL='http://<AUTHORIZED_LOAD_BALANCER>'
helm upgrade --install demo helm/cloud-native-app -n cloud-native --create-namespace -f helm/cloud-native-app/values-prod.yaml --set service.type=LoadBalancer --set-string image.repository="$IMAGE_REPOSITORY" --set-string image.tag="$V1" --set-string env.APP_VERSION="$V1" --atomic --wait --timeout 10m
curl -fsS "$BASE_URL/api/version"
```

Confirm the endpoint corresponds to this Service before testing. In a separate terminal run the following and leave it running while deploying version 2:

```bash
mkdir -p load-testing/results
BASE_URL="$BASE_URL" DURATION=5m k6 run --summary-export load-testing/results/availability-summary.json load-testing/availability.js
```

In another terminal observe Pods with `kubectl -n cloud-native get pods -w`, then in the deployment terminal:

```bash
helm upgrade demo helm/cloud-native-app -n cloud-native -f helm/cloud-native-app/values-prod.yaml --set service.type=LoadBalancer --set-string image.repository="$IMAGE_REPOSITORY" --set-string image.tag="$V2" --set-string env.APP_VERSION="$V2" --atomic --wait --timeout 10m
kubectl -n cloud-native rollout status deployment/demo-cloud-native-app
kubectl -n cloud-native rollout history deployment/demo-cloud-native-app
curl -fsS "$BASE_URL/api/version"
helm history demo -n cloud-native
```

The k6 terminal summary and JSON report contain `deployment_failed_requests` (non-200 or transport failures) and `http_req_failed`; record the counts, test window, and version outputs. A zero count is evidence for that particular test, not a guarantee. A curl can hit either version during rollout. Use a sufficiently long test to cover the full upgrade, routing convergence, and post-deployment checks. Multiple samples and realistic client timeouts strengthen evidence.

If the rollout fails, `--atomic` attempts a Helm rollback. Inspect `helm history demo -n cloud-native`, then `helm rollback demo <REVISION> -n cloud-native --wait` if necessary. Kubernetes alternatives: `kubectl -n cloud-native rollout undo deployment/demo-cloud-native-app` and `kubectl -n cloud-native rollout status deployment/demo-cloud-native-app`. A Kubernetes-only undo does not update Helm's release history or restore chart-managed ConfigMaps, so prefer Helm rollback for Helm-managed applications. PDBs do not control Deployment rolling update behavior. Reserve capacity for a surge Pod; readiness and graceful shutdown reduce but cannot eliminate failures caused by routing propagation or backend behavior.