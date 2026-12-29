#!/usr/bin/env bash
set -euo pipefail
: "${IMAGE_REPOSITORY:?Set IMAGE_REPOSITORY to your registry image path}"
: "${IMAGE_TAG:?Set IMAGE_TAG to an immutable tag}"
helm upgrade --install demo helm/cloud-native-app --namespace cloud-native --create-namespace -f helm/cloud-native-app/values-prod.yaml --set-string image.repository="$IMAGE_REPOSITORY" --set-string image.tag="$IMAGE_TAG" --set-string env.APP_VERSION="$IMAGE_TAG" --atomic --wait --timeout 10m
kubectl -n cloud-native rollout status deployment/demo-cloud-native-app --timeout=5m