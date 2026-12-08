#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"

echo "==> 1. Последовательная сборка Maven..."
bash "$ROOT_DIR/services/build-all.sh"

echo "==> 2. Последовательная сборка Docker-образов (экономия RAM)..."
docker build -t shop/inventory-service:1.0.0 "$ROOT_DIR/services/inventory-service"
docker build -t shop/order-service:1.0.0 "$ROOT_DIR/services/order-service"
docker build -t shop/analytics-audit-service:1.0.0 "$ROOT_DIR/services/analytics-audit-service"

echo "==> 3. Импорт образов напрямую в k3d кластер shop-cluster..."
k3d image import \
  shop/inventory-service:1.0.0 \
  shop/order-service:1.0.0 \
  shop/analytics-audit-service:1.0.0 \
  -c shop-cluster

echo "==> 4. Деплой Helm-чарта shop-chart в namespace shop..."
helm upgrade --install shop-apps "$SCRIPT_DIR/shop-chart" \
  --namespace shop \
  --create-namespace

echo "==> Ожидаем готовности подов..."
kubectl -n shop rollout status deployment/inventory-service --timeout=180s
kubectl -n shop rollout status deployment/order-service --timeout=180s
kubectl -n shop rollout status deployment/analytics-audit-service --timeout=180s
kubectl -n shop get pods -o wide
