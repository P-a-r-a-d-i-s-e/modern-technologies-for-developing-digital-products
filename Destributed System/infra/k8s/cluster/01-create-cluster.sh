#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="shop-cluster"

echo "==> Удаляем старый кластер (если есть)..."
k3d cluster delete "$CLUSTER_NAME" 2>/dev/null || true

echo "==> Создаём локальный k3d кластер без Flannel (для Cilium CNI)..."
k3d cluster create "$CLUSTER_NAME" \
  --api-port 6550 \
  --servers 1 \
  --agents 0 \
  --k3s-arg "--flannel-backend=none@server:*" \
  --k3s-arg "--disable-network-policy@server:*" \
  --k3s-arg "--disable=traefik@server:*" \
  -p "30080:30080@server:0" \
  -p "30081:30081@server:0" \
  -p "30021:30021@server:0"

echo "==> Проверяем ноды (до установки CNI статус будет NotReady — это нормально):"
kubectl get nodes -o wide
