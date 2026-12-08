#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Разворачиваем слой данных в namespace shop-data..."
kubectl apply -f "$SCRIPT_DIR/00-namespaces.yaml"
kubectl apply -f "$SCRIPT_DIR/01-postgres.yaml"
kubectl apply -f "$SCRIPT_DIR/02-valkey.yaml"
kubectl apply -f "$SCRIPT_DIR/03-clickhouse.yaml"
kubectl apply -f "$SCRIPT_DIR/04-kafka-kraft.yaml"

echo "==> Ожидаем готовности PostgreSQL, Valkey, ClickHouse, Kafka..."
kubectl -n shop-data rollout status statefulset/postgres --timeout=120s
kubectl -n shop-data rollout status deployment/valkey --timeout=90s
kubectl -n shop-data rollout status statefulset/clickhouse --timeout=180s
kubectl -n shop-data rollout status statefulset/kafka --timeout=180s
kubectl -n shop-data rollout status deployment/kafka-exporter --timeout=90s

kubectl -n shop-data get pods -o wide
