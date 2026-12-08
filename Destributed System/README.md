# Distributed Order & Inventory Platform (`distributed-shop`)

Распределённая событийно-ориентированная микросервисная система (Java 25 + Spring Boot 3.5 + Apache Kafka KRaft + PostgreSQL + ClickHouse + Valkey) и локальная Kubernetes-платформа (`k3d` + Cilium + KWOK + Istio + Envoy Rate Limit + HAProxy/Keepalived + VictoriaMetrics/VictoriaLogs/Jaeger/Grafana + Locust), оптимизированная под машину с **8 ГБ ОЗУ**.

## Архитектура и стек
- **Микросервисы (Java 25, Spring Boot 3.5.16, Virtual Threads):**
  - `order-service` — приём заказов, идемпотентность через Valkey, синхронный HTTP pre-check в `inventory-service` (защищён Istio Retry & Circuit Breaker), публикация и обработка событий Saga в Kafka (`orders.events` / `inventory.events`), хранение в `PostgreSQL (orders_db)`.
  - `inventory-service` — каталог и остатки в `PostgreSQL (inventory_db)`, кэширование Cache-Aside в `Valkey`, атомарное списание по событиям Kafka с дедупликацией, chaos-флаг для проверки Circuit Breaker.
  - `analytics-audit-service` — батчевый консьюмер всех Kafka-событий в **ClickHouse** (`MergeTree` + `ReplacingMergeTree` + 90-day TTL cold storage + `MaterializedView`).
  - `shop-cli` — консольный клиент на Picocli для полного управления системой без UI.
- **Трафик и Mesh:** `HAProxy` (+ стенд `Keepalived` VRRP) -> `Istio IngressGateway` -> `Envoy RateLimit` (на бэкенде `Valkey`) -> `Istio Service Mesh` (`mTLS`, `OutlierDetection` Circuit Breaker, `Retries`).
- **Kubernetes и Наблюдаемость:** `k3d` + `Cilium CNI` (`NetworkPolicy`) + `HPA` + `KWOK` (виртуальные ноды), `VictoriaMetrics`, `VictoriaLogs` + `Fluent Bit`, `Jaeger (OTLP)`, `Grafana` (дашборды + Alert Rules), `Locust`.

## Структура репозитория
- `services/` — исходный код микросервисов (`order-service`, `inventory-service`, `analytics-audit-service`, `common-events`, `shop-cli`) и unit-тесты
- `docker/` — локальный стек `docker-compose.yml` с конфигурациями PostgreSQL и ClickHouse (`low-ram.xml`)
- `infra/` — манифесты `k3d`, Cilium, KWOK, Helm-чарт `shop-chart`, Istio + Envoy RateLimit + HAProxy/Keepalived, Observability (VictoriaMetrics/VictoriaLogs/Jaeger/Grafana) и нагрузочные/chaos-тесты Locust
- `docs/` — техническая документация (ГОСТ 19/34, US/UC/NFR, C4 L1–L7 и Sequence, сравнение брокеров, Observability и БД)

## Документация
- [Техническое задание (ГОСТ 19/34)](docs/01-tz-gost.md)
- [User Stories, Use Cases, NFR](docs/02-requirements-us-uc-nfr.md)
- [Архитектурные диаграммы C4 (L1–L7) и Sequence](docs/03-architecture-c4-and-sequence.md)
- [Сравнение брокеров: Kafka vs RabbitMQ vs NATS](docs/04-broker-comparison.md)
- [Обоснование стека Observability](docs/05-observability-comparison.md)
- [Хранение данных: PostgreSQL, ClickHouse, Valkey](docs/06-data-and-storage.md)

## Быстрый старт
```bash
git clone https://github.com/P-a-r-a-d-i-s-e/modern-technologies-for-developing-digital-products.git
cd modern-technologies-for-developing-digital-products
```
Подробная пошаговая инструкция по настройке WSL2 (`.wslconfig`), сборке Java-сервисов, запуску `docker-compose` и Kubernetes-стенда находится в [`LOCAL_RUN_AND_SCREENSHOTS_GUIDE.md`](LOCAL_RUN_AND_SCREENSHOTS_GUIDE.md).

