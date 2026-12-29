# Monitoring guide

## Install Prometheus and Grafana

From a local terminal with cluster-admin approval, install kube-prometheus-stack, which provides Prometheus, Grafana, kube-state-metrics and ServiceMonitor CRDs. Review the chart version, storage, RBAC and resource footprint before installing; defaults are for learning, not durable production monitoring. Pin an approved chart version for repeatability.

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --namespace monitoring --create-namespace --wait --timeout 10m
kubectl -n monitoring get pods
kubectl get crd servicemonitors.monitoring.coreos.com
```

Then deploy the app with `values-prod.yaml`. It creates a ServiceMonitor labeled `release: monitoring`, matching kube-prometheus-stack's default selector for this Helm release. If you change the stack release name, set `monitoring.serviceMonitor.release` accordingly. The stack must discover monitors in `cloud-native`; check the stack's namespace selector if customized. The ServiceMonitor selects the app Service and Prometheus scrapes `/metrics` on its endpoints every 15 seconds. Prometheus stores time series; Grafana queries them. HPA uses Metrics Server independently.

Access Grafana through the **local terminal** only:

```bash
kubectl -n monitoring port-forward service/monitoring-grafana 3000:80
```

Open http://127.0.0.1:3000. The username is `admin`; retrieve the generated password locally with `kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 --decode; printf '\n'`. Do not paste it into tickets or screenshots. Replace defaults, secure access and use persistent storage in production. The stack normally provisions a Prometheus datasource. Verify it under Grafana Connections > Data sources; if absent, add Prometheus with URL `http://monitoring-kube-prometheus-prometheus.monitoring.svc:9090` from inside the cluster (confirm actual Service name with `kubectl -n monitoring get svc`).

Import [dashboard.json](../monitoring/grafana/dashboard.json) using Dashboards > New > Import, select the Prometheus datasource, and choose it in the dashboard's datasource dropdown. The queries assume namespace `cloud-native` and Helm release `demo`. Adapt labels if using other names. The stack's kubelet/cAdvisor and kube-state-metrics scraping must be healthy for CPU, memory, replicas, and HPA panels. Scrape availability is the fraction of discovered app targets up, not end-user availability; if targets disappear entirely the panel may show no data rather than zero.

## PromQL examples

In Grafana Explore or Prometheus expression browser:

```promql
sum(rate(app_http_requests_total{namespace="cloud-native"}[5m]))
sum(rate(app_http_requests_total{namespace="cloud-native",status=~"5.."}[5m]))
histogram_quantile(0.95, sum by (le) (rate(app_http_request_duration_seconds_bucket{namespace="cloud-native"}[5m])))
sum(rate(container_cpu_usage_seconds_total{namespace="cloud-native",container="app"}[5m]))
sum(container_memory_working_set_bytes{namespace="cloud-native",container="app"})
kube_horizontalpodautoscaler_status_desired_replicas{namespace="cloud-native"}
kube_deployment_status_replicas_available{namespace="cloud-native"}
avg(up{namespace="cloud-native",service="demo-cloud-native-app"})
```

HTTP count and duration come from app instrumentation; filter `status=~"5.."` for server errors or include 4xx to inspect rejected work. CPU/memory come from kubelet/cAdvisor, replica/HPA metrics from kube-state-metrics, and `up` from Prometheus scrape results. Rate windows require enough scrape samples. Latency histogram p95 is an approximation. Compare dashboard times with k6's end-of-test report and `kubectl describe hpa` events, accounting for scrape and scaling delays.

## Report template

Create your own report after running the authorized tests; no benchmark results are provided here:

```text
Date/time and timezone:
Cluster, node count, resource requests/limits:
Image tag, HPA target/min/max, work iterations:
k6 scenario, duration, VUs, requests/s:
HTTP failures and p95 latency:
Peak CPU and HPA desired/current replicas:
Available Pod count and scale-down delay:
Rollout failed-request count and observed versions:
Constraints, cost, conclusions, and links to redacted screenshots:
```

Use k6 `--summary-export` as shown in the README and save the JSON report locally. Do not invent a successful result if the system has not been tested.

## Screenshots

After the experiment, capture the app homepage, Grafana dashboard over the load period, terminal HPA/Pod watches, k6 summary, and Helm rollout history. Suggested names: `app.png`, `hpa.png`, `grafana.png`, `k6.png`, `rollout.png`. Redact tokens, passwords, private IPs, account IDs, and hostnames before publishing. Screenshots are not included because they depend on your live environment.