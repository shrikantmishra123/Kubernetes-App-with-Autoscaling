#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' 'This removes the Helm application release only, not the cluster or monitoring.'
if [[ "${CONFIRM:-}" != yes ]]; then printf '%s\n' 'Set CONFIRM=yes to continue.'; exit 1; fi
helm uninstall demo --namespace cloud-native