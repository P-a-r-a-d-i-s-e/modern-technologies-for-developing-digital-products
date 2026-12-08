#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KWOK_VERSION="v0.6.1"

echo "==> Устанавливаем KWOK (${KWOK_VERSION}) для эмуляции автоскейлинга воркер-нод без оверхеда RAM..."
kubectl apply -f "https://github.com/kubernetes-sigs/kwok/releases/download/${KWOK_VERSION}/kwok.yaml"
kubectl -n kube-system wait --for=condition=Ready pod -l app=kwok-controller --timeout=120s
kubectl apply -f "https://github.com/kubernetes-sigs/kwok/releases/download/${KWOK_VERSION}/stage-fast.yaml"

echo "==> Создаём виртуальную воркер-ноду kwok-worker-1 и тестовый масштабируемый деплой..."
kubectl apply -f "$SCRIPT_DIR/kwok-demo.yaml"

echo "==> Проверяем виртуальную ноду и поды:"
kubectl get nodes -o wide
kubectl -n default get pods -l app=kwok-scale-demo -o wide
