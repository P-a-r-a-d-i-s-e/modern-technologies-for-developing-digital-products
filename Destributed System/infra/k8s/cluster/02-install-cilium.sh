#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Устанавливаем Cilium CNI (WSL2-совместимый режим, 1 replica operator)..."
helm repo add cilium https://helm.cilium.io/ >/dev/null 2>&1 || true
helm repo update cilium

helm upgrade --install cilium cilium/cilium \
  --namespace kube-system \
  --set operator.replicas=1 \
  --set kubeProxyReplacement=false \
  --set hubble.enabled=true \
  --set hubble.relay.enabled=true \
  --set hubble.ui.enabled=false \
  --set resources.limits.memory=256Mi \
  --set operator.resources.limits.memory=128Mi

echo "==> Ожидаем готовности Cilium и CoreDNS..."
kubectl -n kube-system rollout status daemonset/cilium --timeout=420s
kubectl -n kube-system rollout status deployment/cilium-operator --timeout=180s
kubectl -n kube-system rollout status deployment/coredns --timeout=180s

echo "==> Создаём namespaces shop и shop-data..."
kubectl create namespace shop --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace shop-data --dry-run=client -o yaml | kubectl apply -f -

echo "==> Применяем CiliumNetworkPolicy..."
kubectl apply -f "$SCRIPT_DIR/cilium-network-policies.yaml"

echo "==> Статус нод и Cilium:"
kubectl get nodes -o wide
if command -v cilium >/dev/null 2>&1; then
  cilium status --wait=false || true
fi
