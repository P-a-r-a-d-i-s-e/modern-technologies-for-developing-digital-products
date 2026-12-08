#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Разворачиваем Observability-стек (VictoriaMetrics + VictoriaLogs + Fluent Bit + Jaeger + Grafana)..."
kubectl apply -f "$SCRIPT_DIR/00-namespace.yaml"
kubectl apply -f "$SCRIPT_DIR/01-victoriametrics.yaml"
kubectl apply -f "$SCRIPT_DIR/02-victorialogs-fluentbit.yaml"
kubectl apply -f "$SCRIPT_DIR/03-jaeger.yaml"
kubectl apply -f "$SCRIPT_DIR/04-grafana-dashboards.yaml"
kubectl apply -f "$SCRIPT_DIR/05-grafana.yaml"

echo "==> Ожидаем готовности подов..."
kubectl -n observability rollout status deployment/victoriametrics --timeout=300s
kubectl -n observability rollout status deployment/vmagent --timeout=300s
kubectl -n observability rollout status deployment/victorialogs --timeout=300s
kubectl -n observability rollout status deployment/jaeger --timeout=300s
kubectl -n observability rollout status deployment/grafana --timeout=300s

kubectl -n observability get pods -o wide
