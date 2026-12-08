#!/usr/bin/env bash
set -euo pipefail

echo "=================================================================="
echo "ЭКСПЕРИМЕНТ CIRCUIT BREAKER (Istio OutlierDetection)"
echo "Убедитесь, что Locust уже запущен и даёт нагрузку (например, 8-12 users)."
echo "=================================================================="

echo "==> Шаг 1: Включаем chaos-режим 500 в inventory-service..."
curl -s -X POST "http://localhost:8080/api/v1/inventory/admin/fault?enabled=true"
echo ""

echo "==> Шаг 2: Делаем 10 пробных заказов — наблюдаем первые 5xx и затем быстрый отказ 503 (Circuit Open)..."
for i in $(seq 1 10); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "http://localhost:8080/api/v1/orders" \
    -H "Content-Type: application/json" \
    -H "Idempotency-Key: cb-test-$RANDOM-$i" \
    -d '{"sku":"SKU-101","quantity":1}')
  echo "Request #$i -> HTTP $CODE"
  sleep 0.5
done

echo "==> Шаг 3: Ждём 16 секунд (baseEjectionTime=15s) и отключаем chaos-режим..."
sleep 16
curl -s -X POST "http://localhost:8080/api/v1/inventory/admin/fault?enabled=false"
echo ""

echo "==> Шаг 4: Проверяем восстановление (ожидаем HTTP 202)..."
for i in $(seq 1 3); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "http://localhost:8080/api/v1/orders" \
    -H "Content-Type: application/json" \
    -H "Idempotency-Key: cb-recover-$RANDOM-$i" \
    -d '{"sku":"SKU-101","quantity":1}')
  echo "Recovery #$i -> HTTP $CODE"
  sleep 1
done
