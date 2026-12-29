# Deployment guide

Run all commands from the repository root in a local terminal unless labeled otherwise. Replace every `<PLACEHOLDER>`; do not include angle brackets. Commands create billable resources. Never use a shared production project for load tests without authorization. Cloud quotas, organizational policies, API enablement, networking, billing, and IAM can require an administrator; do not grant broad owner access merely to follow this guide.

## Container image

The Dockerfile's builder `FROM` selects Python slim; `WORKDIR` sets the build directory; `COPY` copies pinned direct dependencies; `RUN pip install` installs them into a transferable prefix. The second `FROM` starts a smaller runtime stage; `ENV` configures Python buffering and bytecode; `RUN` creates a dedicated user and group; `WORKDIR` selects the app directory; `COPY --from` transfers dependencies and `COPY --chown` adds source files. `USER` drops privileges, `EXPOSE` documents the port, `HEALTHCHECK` requests `/health`, and `CMD` launches Uvicorn with graceful shutdown. `EXPOSE` does not publish a port. Kubernetes uses its own probes, not Docker's health check. Pinning the base image by digest and locking transitive dependencies further improves reproducibility.

Build and push to an authenticated registry from the local Docker environment:

```bash
export IMAGE_REPOSITORY='<REGION>-docker.pkg.dev/<PROJECT>/<REPOSITORY>/cloud-native-app'
export IMAGE_TAG="$(git rev-parse HEAD)"
docker build -t "$IMAGE_REPOSITORY:$IMAGE_TAG" .
docker push "$IMAGE_REPOSITORY:$IMAGE_TAG"
```

`git rev-parse HEAD` represents the committed source only; commit your changes before building. Configure immutable registry tags or deploy an image digest for stronger immutability. Tag reuse can fail with immutable repositories. Avoid pushing secrets in the build context.

## GKE primary

Install [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), Docker, [kubectl](https://kubernetes.io/docs/tasks/tools/), [Helm](https://helm.sh/docs/intro/install/), and [k6](https://grafana.com/docs/k6/latest/set-up/install-k6/). Install the GKE auth plugin with `gcloud components install gke-gcloud-auth-plugin` if supported by your installation; package-managed installations may require the separate OS package. Authenticate `gcloud auth login` and select a billed project. Cluster and Artifact Registry creation, API enablement, IAM and billing setup require elevated project permissions; delegate these one-time steps to an administrator if unavailable.

Set your choices in the **local cloud CLI**:

```bash
export PROJECT_ID='<YOUR_PROJECT_ID>'
export REGION='<REGION>'                 # for example us-central1
export CLUSTER='cloud-native-demo'
export REPOSITORY='cloud-native'
gcloud config set project "$PROJECT_ID"
gcloud services enable container.googleapis.com artifactregistry.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com
gcloud artifacts repositories create "$REPOSITORY" --repository-format=docker --location="$REGION" --description='Demo images'
gcloud container clusters create "$CLUSTER" --region "$REGION" --num-nodes 1 --machine-type e2-standard-2 --enable-autoscaling --min-nodes 1 --max-nodes 3 --workload-pool="${PROJECT_ID}.svc.id.goog"
gcloud container clusters get-credentials "$CLUSTER" --region "$REGION" --project "$PROJECT_ID"
kubectl get nodes
kubectl get --raw /apis/metrics.k8s.io/v1beta1/nodes
```

The regional Standard cluster usually creates one node per zone initially; min/max are per zone with these flags, so three zones can mean 3 initial and up to 9 nodes. Use a smaller approved topology if necessary. The command uses provider-default VPC/subnet and public control-plane access; verify the default network exists and firewall/routing policies permit the chosen cluster and authorized administration. For production select a dedicated VPC/subnet, private nodes/control-plane access, authorized networks, least-privilege node service accounts, regional failure domains and organization-specific settings. This example does not provision those controls. GKE node service accounts need Artifact Registry Reader on the repository, especially for cross-project registries; request a narrowly scoped grant from an administrator. Verify node identity and registry permissions rather than assuming defaults.

Configure Docker, build, and push:

```bash
gcloud auth configure-docker "${REGION}-docker.pkg.dev"
export IMAGE_REPOSITORY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}/cloud-native-app"
export IMAGE_TAG="$(git rev-parse HEAD)"
docker build -t "$IMAGE_REPOSITORY:$IMAGE_TAG" .
docker push "$IMAGE_REPOSITORY:$IMAGE_TAG"
```

Install monitoring first as described in [monitoring](monitoring.md), then install the application with the Helm commands in the [README](../README.md#helm-deployment-guide). For a temporary private local connection:

```bash
kubectl -n cloud-native port-forward service/demo-cloud-native-app 8080:80
```

Open http://127.0.0.1:8080. Port-forward chooses one Pod and is unsuitable for rollout availability measurement. To create a **billable public load balancer**, explicitly authorize exposure, ensure cloud firewall controls are appropriate, and set `--set service.type=LoadBalancer` on the Helm install/upgrade along with the same image and values flags; check `kubectl -n cloud-native get svc -w`. Public HTTP is unencrypted and exposes work and metrics: use a private load balancer, TLS, authentication and network restrictions for real deployments. Ingress is disabled by default; enabling it requires a compatible installed controller, DNS, a matching host/class and TLS. The example uses an nginx-compatible ingress class, not an installed controller. Choose a maintained, supported controller or gateway for your environment. GKE's built-in Ingress has provider-specific requirements and is not configured by this example.

## EKS optional

Install [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), [eksctl](https://eksctl.io/installation/), kubectl, Helm, Docker and k6. Configure an authorized AWS CLI profile (`aws configure` or SSO) and verify `aws sts get-caller-identity`. Cluster creation requires IAM, VPC, CloudFormation, EC2 and EKS permissions; ask an administrator if needed. The example uses eksctl-managed VPC/subnets and a managed node group; customize networking, access and availability zones to your policy.

```bash
export AWS_REGION='<AWS_REGION>'
export AWS_ACCOUNT_ID='<AWS_ACCOUNT_ID>'
export CLUSTER='cloud-native-demo'
aws ecr create-repository --repository-name cloud-native-app --region "$AWS_REGION" --image-tag-mutability IMMUTABLE
eksctl create cluster --name "$CLUSTER" --region "$AWS_REGION" --nodes 2 --nodes-min 2 --nodes-max 4 --node-type t3.medium --managed
aws eks update-kubeconfig --region "$AWS_REGION" --name "$CLUSTER"
kubectl get nodes
export IMAGE_REPOSITORY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/cloud-native-app"
export IMAGE_TAG="$(git rev-parse HEAD)"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
docker build -t "$IMAGE_REPOSITORY:$IMAGE_TAG" .
docker push "$IMAGE_REPOSITORY:$IMAGE_TAG"
```

The node role needs ECR pull permissions. EKS does not necessarily install Metrics Server: install the provider-supported Metrics Server add-on or the current upstream manifest after review, then verify `kubectl get --raw /apis/metrics.k8s.io/v1beta1/nodes` and `kubectl top nodes`. Node-group min/max alone do **not** install Cluster Autoscaler; install and configure a version compatible with the cluster and least-privilege IAM, or use a properly configured Karpenter installation. Without it, Pods can remain Pending at node capacity. Install kube-prometheus-stack and use the same Helm commands with the ECR image. This repository's GitHub deployment workflow is GKE-specific; it does not automatically deploy to EKS.

## Cleanup

In the local terminal, verify your current context/project first. These commands delete resources; adapt names and get approval. `helm uninstall demo -n cloud-native`, then `helm uninstall monitoring -n monitoring`; delete namespaces only if dedicated to this demo: `kubectl delete namespace cloud-native monitoring`. Ensure cloud load balancers and addresses have disappeared. For GKE:

```bash
gcloud container clusters delete "$CLUSTER" --region "$REGION" --project "$PROJECT_ID"
gcloud artifacts repositories delete "$REPOSITORY" --location "$REGION" --project "$PROJECT_ID"
```

For EKS, `eksctl delete cluster --name "$CLUSTER" --region "$AWS_REGION"` then `aws ecr delete-repository --repository-name cloud-native-app --force --region "$AWS_REGION"`. Also check orphaned load balancers, disks, IP addresses, VPCs, logs, registry storage, and monitoring volumes in the console. WIF providers/service accounts may be shared; remove them only if dedicated. Check billing afterwards.