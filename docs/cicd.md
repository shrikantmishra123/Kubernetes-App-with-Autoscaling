# GitHub Actions and GKE identity

CI runs on pull requests and pushes to main. It installs pinned direct dependencies, lints, tests, renders Helm, builds a container and fails on fixable HIGH/CRITICAL Trivy findings. A separate `workflow_run` deploy starts only after successful CI for a push to main, checks out that exact commit, rebuilds and scans it, pushes a SHA-tagged image, and deploys with Helm `--atomic`. Smoke tests use an API-server port-forward after rollout; they do not prove external load-balancer availability. Trivy database updates can reveal new findings. Unfixed findings are ignored by this demo scan, not proven safe.

## GitHub setup

1. Push the repository to GitHub. Set branch protection on `main` to require the CI check and review; disallow untrusted direct pushes. `workflow_run` uses the default branch's workflow definition: protect it.
2. Create a GitHub **production** environment and configure required reviewers and branch restrictions where your GitHub plan supports them. Environment variables below are visible to the deployment job after approval. No long-lived cloud secret is required.
3. Add environment variables `GCP_PROJECT_ID`, `GCP_REGION`, `GKE_CLUSTER`, `GCP_ARTIFACT_REPOSITORY`, `GCP_SERVICE_ACCOUNT` (email), and `GCP_WORKLOAD_IDENTITY_PROVIDER` (full resource name). Values must refer to the same GKE/Artifact Registry project and region.
4. Ensure the GitHub-hosted runner can reach the cluster API. Private clusters need an appropriately secured self-hosted runner and networking; do not expose an API endpoint simply to make the pipeline work.

## Administrator one-time Google setup

Use the same `PROJECT_ID`, `REGION`, `REPOSITORY` from [deployment](deployment.md). An administrator with permission to manage IAM, Workload Identity Federation and Kubernetes RBAC must run the following in a local cloud CLI. A dedicated service account and provider per repository/environment are recommended.

```bash
export GITHUB_REPOSITORY='<OWNER>/<REPO>'
export PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
export SA="github-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
gcloud iam service-accounts create github-deployer --project "$PROJECT_ID"
gcloud iam workload-identity-pools create github --location=global --project "$PROJECT_ID" --display-name='GitHub Actions'
gcloud iam workload-identity-pools providers create-oidc github --location=global --project "$PROJECT_ID" --workload-identity-pool=github --issuer-uri='https://token.actions.githubusercontent.com' --attribute-mapping='google.subject=assertion.sub,attribute.repository=assertion.repository' --attribute-condition="assertion.repository == '${GITHUB_REPOSITORY}' && assertion.ref == 'refs/heads/main' && assertion.sub == 'repo:${GITHUB_REPOSITORY}:environment:production'"
gcloud iam service-accounts add-iam-policy-binding "$SA" --project "$PROJECT_ID" --role roles/iam.workloadIdentityUser --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github/attribute.repository/${GITHUB_REPOSITORY}"
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" --location "$REGION" --project "$PROJECT_ID" --member="serviceAccount:${SA}" --role=roles/artifactregistry.writer
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${SA}" --role=roles/container.clusterViewer
```

The provider resource name for `GCP_WORKLOAD_IDENTITY_PROVIDER` is `projects/<PROJECT_NUMBER>/locations/global/workloadIdentityPools/github/providers/github`. The condition ties tokens to the exact repository, main ref and protected environment. GitHub organization/repository numeric ID conditions are a stronger defense against name reuse; customize and test them for your organization. Google IAM role grants above permit cluster discovery and registry writing, not cluster-admin. Validate effective permissions under your organization's policies; GKE IAM/RBAC interaction and cluster access policies can require additional narrowly scoped configuration. Avoid broad project-wide developer/admin roles.

Install the monitoring CRDs, create `cloud-native` namespace, then replace the placeholder in [ci-rbac.yaml](../kubernetes/ci-rbac.yaml) with the service-account email and apply it as a Kubernetes administrator: `kubectl apply -f kubernetes/namespace.yaml -f kubernetes/ci-rbac.yaml`. This Role can manage application objects and Helm release Secrets in that namespace; it can therefore read all Secrets in the namespace. Dedicate the namespace to this application and do not place unrelated credentials there. `pods/portforward` is included for the smoke test. When ingress is enabled, review additional controller and RBAC requirements. Keep monitoring and cluster-wide CRDs managed separately by administrators.

Commit the workflow to the default branch, merge a reviewed PR, approve the environment deployment, and inspect the Actions run. Reruns of an immutable tag may fail if the rebuilt image differs; use a digest-based promotion pipeline or a uniquely tagged build artifact for stricter reproducibility. The current workflow rebuilds after CI rather than promoting the exact scanned binary; lock dependencies and pin action/image digests or promote a signed image by digest for production.