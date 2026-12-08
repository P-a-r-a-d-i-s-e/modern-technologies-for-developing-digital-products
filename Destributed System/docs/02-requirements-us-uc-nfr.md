# User Stories, Use Cases и Нефункциональные требования (NFR)

## 1. User Stories

- **US-1 (Оператор склада):** Как оператор склада, я хочу создавать и пополнять товары через `shop-cli`, чтобы актуальные цены и остатки были доступны для оформления заказов.
- **US-2 (Покупатель / Клиент CLI):** Как пользователь системы, я хочу быстро просматривать карточку товара из кэша, чтобы не создавать лишнюю нагрузку на БД при частых чтениях.
- **US-3 (Покупатель / Клиент CLI):** Как пользователь системы, я хочу оформить заказ с ключом идемпотентности (`Idempotency-Key`), чтобы при сетевом повторе не создались дублирующие заказы и двойные списания со склада.
- **US-4 (Покупатель / Клиент CLI):** Как пользователь, я хочу видеть корректный отказ (`REJECTED`), если на складе недостаточно товара, чтобы система сохраняла консистентность остатков.
- **US-5 (Аналитик):** Как аналитик, я хочу получать агрегированную статистику заказов и полную ленту событий из холодного хранилища ClickHouse через CLI, не нагружая транзакционные базы PostgreSQL.
- **US-6 (SRE / Инженер платформы):** Как SRE-инженер, я хочу защитить вход в систему через Rate Limiter, изолировать сбои сервисов через Circuit Breaker и видеть все метрики/логи/трейсы в Grafana и Jaeger.

---

## 2. Use Cases

### UC-1: Создание / пополнение товара и прогрев кэша (Cache-Aside)
- **Актор:** Оператор (`shop-cli`).
- **Предусловие:** `inventory-service`, `PostgreSQL (inventory_db)` и `Valkey` запущены.
- **Основной поток:**
  1. Оператор вызывает `shop-cli item create --sku SKU-101 --name "Laptop" --price 999.00 --qty 10`.
  2. Запрос проходит через `HAProxy -> Istio IngressGateway -> inventory-service`.
  3. `inventory-service` сохраняет/обновляет запись в `PostgreSQL` и сбрасывает устаревший ключ в `Valkey`.
  4. При первом `shop-cli item get --sku SKU-101` происходит **Cache Miss**: данные читаются из `PostgreSQL` и записываются в `Valkey` с TTL 120s (`X-Cache: MISS`).
  5. При повторном `item get` данные отдаются напрямую из `Valkey` (`X-Cache: HIT`).

### UC-2: Успешное оформление заказа (HTTP pre-check + Kafka Saga)
- **Актор:** Клиент (`shop-cli` / Locust).
- **Основной поток:**
  1. Клиент отправляет `POST /api/v1/orders` с `Idempotency-Key`.
  2. `order-service` проверяет ключ в `Valkey`. Если ключ уже обработан — возвращает сохранённый ответ.
  3. `order-service` делает синхронный `GET /api/v1/inventory/items/{sku}` в `inventory-service` (под защитой Istio Retry + Circuit Breaker) для проверки цены и существования товара.
  4. `order-service` сохраняет заказ в статусе `PENDING` в `PostgreSQL (orders_db)` и публикует `OrderCreatedEvent` в Kafka (`orders.events`).
  5. `inventory-service` вычитывает событие, атомарно списывает остаток в `PostgreSQL (inventory_db)`, инвалидирует кэш в `Valkey` и публикует `StockReservedEvent` в Kafka (`inventory.events`).
  6. `order-service` вычитывает `StockReservedEvent` и переводит заказ в `RESERVED`.
  7. `analytics-audit-service` вычитывает оба события из Kafka и записывает их в `ClickHouse` (`order_events_log` и `orders_cold_archive`).

### UC-3: Отказ при нехватке товара (Компенсация в Saga)
- **Альтернативный поток к UC-2:**
  1. На шаге 5 остатка недостаточно (`available_qty < requested_qty`).
  2. `inventory-service` не меняет баланс и публикует `StockRejectedEvent` с причиной `INSUFFICIENT_STOCK`.
  3. `order-service` переводит заказ в статус `REJECTED`.
  4. `analytics-audit-service` фиксирует отказ в `ClickHouse`.

### UC-4: Защита от всплесков трафика (Rate Limiting)
- **Актор:** Клиент (`shop-cli burst` / Locust).
- **Основной поток:**
  1. Клиент отправляет более 5 `POST /api/v1/orders` за 1 секунду (или >20 `GET` за 1 секунду).
  2. `Istio IngressGateway` через `EnvoyFilter` обращается по gRPC к `ratelimit`-сервису, использующему `Valkey`.
  3. При превышении счётчика шлюз отклоняет запрос с кодом **`429 Too Many Requests`** без пропуска нагрузки на Java-сервисы.

### UC-5: Отказ `inventory-service` и срабатывание Istio Circuit Breaker
- **Актор:** SRE / Chaos-сценарий во время нагрузки Locust.
- **Основной поток:**
  1. `inventory-service` переводится в fault-режим (`500`) через `/api/v1/inventory/admin/fault?enabled=true` или масштабируется в `0` реплик.
  2. Синхронные вызовы от `order-service` завершаются ошибкой; после 3 последовательных ошибок (`consecutive5xxErrors: 3`) Istio `OutlierDetection` выводит инстанс из пула балансировки на 15s (с отключённым panic threshold).
  3. `order-service` быстро возвращает `503 Service Unavailable` без исчерпания пула потоков/коннектов.
  4. После восстановления `inventory-service` и истечения `baseEjectionTime` трафик автоматически возвращается в норму.

---

## 3. Нефункциональные требования (NFR)

| Категория | Метрика / Требование | Целевое значение |
|---|---|---|
| **Производительность (чтение)** | `GET /api/v1/inventory/items/{sku}` при Cache Hit (Valkey) | `p95 <= 30 ms` локально через Gateway |
| **Производительность (создание заказа)** | `POST /api/v1/orders` (приём в `PENDING` + публикация в Kafka) | `p95 <= 120 ms` |
| **Асинхронная доставка (EDA)** | End-to-End задержка от `OrderCreated` до записи в ClickHouse | `p95 <= 1500 ms` |
| **Идемпотентность** | Защита от дублей REST (`Idempotency-Key`) и Kafka (`processed_events`) | 100% отсутствие двойного списания |
| **Ресурсный бюджет (8 ГБ ОЗУ)** | Общее потребление всех подов K8s (app + data + Istio + observability) | `<= 3.8 GB` активной RSS (лимит WSL2 `4.8 GB`) |
| **Защита от перегрузки** | Rate Limiter на Gateway | Возврат HTTP `429` при превышении порога |
| **Изоляция сбоев** | Istio Circuit Breaker (`OutlierDetection`) | Размыкание за <= 3 ошибки 5xx подряд |
| **Хранение холодных данных** | Retention/TTL событий в ClickHouse `order_events_log` | 90 дней с партиционированием по месяцам |
| **Наблюдаемость** | Покрытие сигналами | 100% сервисов отдают метрики Prometheus, JSON-логи ECS и OTLP-трейсы |
