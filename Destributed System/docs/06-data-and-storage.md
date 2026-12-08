# Архитектура хранения данных: PostgreSQL + ClickHouse + Valkey

## 1. Паттерн Database-per-Service и распределение БД

| Хранилище | Тип | Владелец | Назначение |
|---|---|---|---|
| **PostgreSQL 16** (`orders_db`) | RDBMS | `order-service` | Транзакционное хранение заказов и переходов статусов Saga (`PENDING -> RESERVED / REJECTED`) |
| **PostgreSQL 16** (`inventory_db`) | RDBMS | `inventory-service` | Каталог товаров, атомарное списание остатков, таблица `processed_events` для дедупликации Kafka |
| **ClickHouse** (`analytics`) | NoSQL / Columnar | `analytics-audit-service` | Иммутабельный event log (`order_events_log`), холодный архив заказов (`orders_cold_archive`) и витрина дневной статистики (`MaterializedView`) |
| **Valkey 8** | In-Memory KV (Redis-like) | `inventory-service`, `order-service`, `ratelimit` | Кэширование каталога (Cache-Aside + TTL), ключи идемпотентности REST (`Idempotency-Key`), счётчики Envoy Rate Limiter |

> **Оптимизация под 8 ГБ RAM:** Физически PostgreSQL запущен в одном контейнере, но содержит две полностью изолированные базы данных (`orders_db`, `inventory_db`). Межбазовые `JOIN` и прямые обращения чужих сервисов запрещены.

---

## 2. ClickHouse как аналитическое и холодное хранилище

Почему выбран **ClickHouse** вместо MongoDB или обычной RDBMS для аудита:
1. **Высокая скорость append-only записи (MergeTree):** Поток доменных событий из Kafka вставляется через лёгкий HTTP-интерфейс (`FORMAT JSONEachRow`) с минимальным оверхедом на CPU/RAM.
2. **Встроенный жизненный цикл холодных данных (`PARTITION BY` + `TTL`):**
   - Таблица `order_events_log` партиционируется по месяцам (`PARTITION BY toYYYYMM(occurred_at)`).
   - Установлена политика `TTL toDateTime(occurred_at) + INTERVAL 90 DAY DELETE` (в продакшен-конфигурации вместо `DELETE` подключается `TO DISK 's3_cold'` для прозрачного вытеснения старых партиций в объектное хранилище MinIO/S3).
3. **Агрегация без нагрузки на OLTP:** Материализованное представление `daily_sku_stats_mv` в реальном времени считает количество событий и объём заказов, позволяя `shop-cli analytics summary` отрабатывать за миллисекунды.

---

## 3. Стратегия работы с Valkey (Redis-like)

1. **Cache-Aside + явная инвалидация (`inventory-service`):**
   - Ключ `inventory:item:{sku}` кэшируется на 120 секунд.
   - При обновлении товара через REST или списании остатка через Kafka ключ удаляется из Valkey, исключая рассинхронизацию.
2. **Идемпотентность (`order-service`):**
   - Ключ `idemp:order:{Idempotency-Key}` сохраняется с TTL 24 часа, предотвращая повторное создание заказа при ретраях клиента.
3. **Глобальный Rate Limiting (`envoyproxy/ratelimit`):**
   - Использует тот же инстанс Valkey по RESP-протоколу (`:6379`) для хранения счётчиков запросов на IngressGateway.
