#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> 1. Устанавливаем Istio (minimal + ingressgateway)..."
istioctl install -y -f "$SCRIPT_DIR/istio-operator.yaml"

echo "==> 2. Включаем sidecar injection для namespace shop..."
kubectl label namespace shop istio-injection=enabled --overwrite

echo "==> 3. Перезапускаем микросервисы в shop для внедрения istio-proxy..."
kubectl -n shop rollout restart deployment/inventory-service deployment/order-service deployment/analytics-audit-service
kubectl -n shop rollout status deployment/inventory-service --timeout=300s
kubectl -n shop rollout status deployment/order-service --timeout=300s
kubectl -n shop rollout status deployment/analytics-audit-service --timeout=300s

echo "==> 4. Применяем Gateway, VirtualService, DestinationRule (Circuit Breaker) и RateLimit (Valkey)..."
kubectl apply -f "$SCRIPT_DIR/istio/gateway-virtualservice.yaml"
kubectl apply -f "$SCRIPT_DIR/istio/destinationrule-cb.yaml"
kubectl apply -f "$SCRIPT_DIR/ratelimit/ratelimit-deployment.yaml"
kubectl -n istio-system rollout status deployment/ratelimit --timeout=240s
kubectl apply -f "$SCRIPT_DIR/ratelimit/envoyfilter-ratelimit.yaml"

echo "==> Проверяем поды shop (ожидается READY 2/2) и istio-system:"
kubectl -n shop get pods -o wide
kubectl -n istio-system get pods -o wide
