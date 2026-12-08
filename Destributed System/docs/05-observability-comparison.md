# Обоснование выбора стека Observability

В `Infra-SoW.pdf` предложены к рассмотрению следующие технологии:
- **Логи:** Loki, VictoriaLogs, Elasticsearch+Logstash+Kibana (ELK), SigNoz
- **Метрики:** Prometheus, VictoriaMetrics, InfluxDB
- **Трейсы:** Jaeger, Uptrace, Tempo

Главный критерий отбора для нашего стенда — **суммарное потребление ОЗУ на 8 ГБ ноутбуке** (на весь стек наблюдаемости выделен бюджет **<= 500 МБ RAM**) при сохранении полного покрытия всех трёх сигналов (Metrics, Logs, Traces) и алертинга.

---

## 1. Сравнение вариантов

### Метрики: Prometheus vs VictoriaMetrics vs InfluxDB
- **Prometheus:** Стандарт де-факто, но при большом числе метрик от Istio/Envoy и JVM быстро растёт потребление памяти (~400–700 МБ RSS).
- **InfluxDB:** Универсальная TSDB, но хуже интегрируется с экосистемой Istio/Kubernetes PromQL-дашбордов без адаптации.
- **VictoriaMetrics (Single + `vmagent`):** Полная совместимость с Prometheus scrape-конфигами и PromQL (MetricsQL), высочайшее сжатие данных и низкое потребление памяти (~100–140 МБ суммарно). **Выбор: VictoriaMetrics.**

### Логи: ELK vs Loki vs VictoriaLogs vs SigNoz
- **ELK (Elasticsearch + Logstash + Kibana):** Абсолютно неприменим на 8 ГБ RAM — один Elasticsearch требует минимум 1–2 ГБ heap.
- **SigNoz (ClickHouse + OTel Collector):** Мощная платформа, но дублирует и утяжеляет ClickHouse.
- **Loki:** Легче ELK, но требует настройки объектного/чанк-хранилища и индексации меток.
- **VictoriaLogs (+ Fluent Bit):** Одиночный бинарник (~60–80 МБ RAM), принимает JSON-логи напрямую по HTTP (`/insert/jsonline`), не требует сложной схемы индексов и мгновенно фильтрует по полям `traceId`/`service`. **Выбор: VictoriaLogs + Fluent Bit (~20 МБ).**

### Трейсы: Jaeger vs Tempo vs Uptrace
- **Tempo:** Хорош для хранения в S3/MinIO, но требует отдельного S3-хранилища (MinIO добавил бы ещё ~150–200 МБ RAM).
- **Uptrace:** Требует ClickHouse/PostgreSQL и дополнительной обвязки.
- **Jaeger (all-in-one):** Нативно принимает OpenTelemetry (OTLP :4317/:4318) от Spring Boot `micrometer-tracing-bridge-otel` и Istio; в режиме `MEMORY_MAX_TRACES=10000` потребляет ~90–110 МБ RAM и сразу предоставляет готовый UI + datasource в Grafana. **Выбор: Jaeger.**

---

## 2. Итоговый стек и интеграция с Grafana + Alerting

| Компонент | Роль | Оценка RAM |
|---|---|---|
| **VictoriaMetrics Single + vmagent** | Сбор и хранение метрик JVM, Kafka, ClickHouse, Valkey, Istio | ~130 МБ |
| **VictoriaLogs + Fluent Bit** | Сбор и полнотекстовый поиск структурных JSON-логов (ECS) | ~90 МБ |
| **Jaeger All-in-One (OTLP)** | Хранение и визуализация распределённых трейсов | ~100 МБ |
| **Grafana (Provisioned + Alerting)** | Единое окно дашбордов и правил оповещения (`5xx`, `429`, `Kafka lag`) | ~120 МБ |
| **Итого** | Весь Observability-контур | **~440 МБ** |
