# Архитектура системы: C4 (L1–L7) и Sequence Diagrams

> Все диаграммы выполнены в нотации Mermaid и рендерятся в PNG на этапе сборки итогового отчёта.  
> **Примечание по уровням L1–L7:** классическая модель C4 определяет уровни L1–L4 (Context, Container, Component, Code). Для выполнения расширенного требования `C4 (L1–L7)` из ТЗ уровни L5–L7 покрывают инфраструктурную топологию Kubernetes, поток трафика/Service Mesh и конвейер наблюдаемости/холодного хранения.

---

## C4 L1 — System Context

```mermaid
flowchart LR
    Operator["Оператор / Покупатель<br/>(shop-cli)"]
    LoadGen["Нагрузочный генератор<br/>(Locust)"]
    SRE["SRE / Инженер<br/>(kubectl / Grafana / Jaeger)"]

    System["Order & Inventory Platform<br/>(Distributed Shop System)<br/>REST + EDA (Kafka) + K8s"]

    Operator -->|"CLI / HTTP запросы<br/>(товары, заказы, аналитика)"| System
    LoadGen -->|"Симуляция потока трафика<br/>и burst-запросов"| System
    SRE -->|"Мониторинг метрик, логов,<br/>трейсов и chaos-тесты"| System
```

---

## C4 L2 — Container Diagram

```mermaid
flowchart TB
    CLI["shop-cli<br/>(Java 25 + Picocli)"]
    Locust["Locust<br/>(Python Load Test)"]

    subgraph Edge["Внешний контур и Gateway"]
        HAProxy["HAProxy (+ Keepalived стенд)<br/>Балансировщик :8080"]
        IstioGW["Istio IngressGateway<br/>+ Envoy RateLimit"]
    end

    subgraph Services["Микросервисы (Java 25 + Spring Boot 3.5)"]
        OrderSvc["order-service<br/>(Заказы, Saga, Idempotency)"]
        InvSvc["inventory-service<br/>(Каталог, Остатки, Кэш)"]
        AnalyticsSvc["analytics-audit-service<br/>(EDA Audit + Холодный архив)"]
    end

    subgraph Data["Слой данных и брокер"]
        Valkey["Valkey<br/>(Кэш + Идемпотентность + RateLimit)"]
        Kafka["Apache Kafka (KRaft)<br/>(orders.events, inventory.events)"]
        PG["PostgreSQL<br/>(orders_db, inventory_db)"]
        CH["ClickHouse<br/>(order_events_log, cold archive)"]
    end

    CLI --> HAProxy
    Locust --> HAProxy
    HAProxy --> IstioGW
    IstioGW -->|"gRPC check"| Valkey
    IstioGW --> OrderSvc
    IstioGW --> InvSvc
    IstioGW --> AnalyticsSvc

    OrderSvc -->|"HTTP GET pre-check<br/>(Istio Retry + CB)"| InvSvc
    OrderSvc --> PG
    OrderSvc --> Valkey
    OrderSvc <-->|"Produce/Consume"| Kafka

    InvSvc --> PG
    InvSvc --> Valkey
    InvSvc <-->|"Consume/Produce"| Kafka

    AnalyticsSvc -->|"Consume all events"| Kafka
    AnalyticsSvc -->|"Batch HTTP Insert / Query"| CH
```

---

## C4 L3 — Component Diagram

### 3.1. `order-service`
```mermaid
flowchart LR
    OrderCtrl["OrderController<br/>(REST API)"]
    Idem["IdempotencyService<br/>(Valkey SETNX)"]
    PreCheck["InventoryHttpClient<br/>(Spring RestClient)"]
    OrderCore["OrderSagaService<br/>(Транзакции + JPA)"]
    KafkaPub["OrderEventProducer<br/>(KafkaTemplate)"]
    KafkaSub["InventoryEventListener<br/>(@KafkaListener)"]
    OrderRepo["OrderRepository<br/>(orders_db)"]

    OrderCtrl --> Idem
    OrderCtrl --> OrderCore
    OrderCore --> PreCheck
    OrderCore --> OrderRepo
    OrderCore --> KafkaPub
    KafkaSub --> OrderCore
```

### 3.2. `inventory-service`
```mermaid
flowchart LR
    InvCtrl["InventoryController<br/>(REST + Chaos Fault Toggle)"]
    Cache["InventoryCacheService<br/>(Valkey Cache-Aside)"]
    InvCore["InventoryDomainService<br/>(Атомарное списание + Dedup)"]
    InvRepo["InventoryRepository<br/>(inventory_db)"]
    OrderSub["OrderEventListener<br/>(@KafkaListener)"]
    InvPub["InventoryEventProducer<br/>(KafkaTemplate)"]

    InvCtrl --> Cache
    Cache --> InvCore
    InvCore --> InvRepo
    OrderSub --> InvCore
    InvCore --> Cache
    InvCore --> InvPub
```

### 3.3. `analytics-audit-service`
```mermaid
flowchart LR
    EventSub["AuditKafkaConsumer<br/>(orders.events + inventory.events)"]
    Metrics["AuditIngestionService<br/>(E2E Latency + Counters)"]
    ChClient["ClickHouseHttpClient<br/>(RestClient JSONEachRow)"]
    AnalyticsCtrl["AnalyticsController<br/>(Summary & Order Timeline)"]

    EventSub --> Metrics
    Metrics --> ChClient
    AnalyticsCtrl --> ChClient
```

---

## C4 L4 — Code / Domain & Event Model

```mermaid
classDiagram
    class OrderEntity {
        +UUID id
        +String sku
        +int quantity
        +BigDecimal unitPrice
        +BigDecimal totalAmount
        +OrderStatus status
        +Instant createdAt
    }

    class InventoryItem {
        +String sku
        +String name
        +BigDecimal price
        +int availableQty
        +Instant updatedAt
    }

    class OrderCreatedEvent {
        +UUID eventId
        +UUID orderId
        +String sku
        +int quantity
        +BigDecimal totalAmount
        +Instant occurredAt
    }

    class StockReservedEvent {
        +UUID eventId
        +UUID orderId
        +String sku
        +int reservedQty
        +Instant occurredAt
    }

    class StockRejectedEvent {
        +UUID eventId
        +UUID orderId
        +String sku
        +String reason
        +Instant occurredAt
    }

    OrderEntity --> OrderCreatedEvent : publishes
    InventoryItem --> StockReservedEvent : on success
    InventoryItem --> StockRejectedEvent : on insufficient stock
```

---

## L5 — Deployment & Kubernetes Topology (WSL2 + k3d + Cilium + KWOK)

```mermaid
flowchart TB
    Host["Windows 10 Host (8 GB RAM)<br/>HAProxy (:8080) + shop-cli + Locust"]

    subgraph WSL2["WSL2 VM (limit 4.8 GB RAM, 4GB swap)"]
        subgraph K3D["k3d Cluster (k3s + Cilium eBPF CNI)"]
            subgraph NS_Shop["Namespace: shop (Istio Sidecar Injection)"]
                P1["order-service + istio-proxy<br/>HPA (1..2)"]
                P2["inventory-service + istio-proxy<br/>HPA (1..2)"]
                P3["analytics-audit-service + istio-proxy"]
            end

            subgraph NS_Data["Namespace: shop-data (Cilium NetworkPolicy)"]
                PG_Pod["PostgreSQL"]
                CH_Pod["ClickHouse (low-ram)"]
                VK_Pod["Valkey"]
                KF_Pod["Kafka KRaft + kafka-exporter"]
            end

            subgraph NS_Istio["Namespace: istio-system"]
                Istiod["istiod (minimal)"]
                IGW["istio-ingressgateway"]
                RL["envoyproxy/ratelimit"]
            end

            subgraph NS_Obs["Namespace: observability"]
                VM["VictoriaMetrics + vmagent"]
                VL["VictoriaLogs + Fluent Bit"]
                JG["Jaeger (OTLP)"]
                GF["Grafana + Alerting"]
            end

            KWOK["KWOK Virtual Nodes<br/>+ Scale Demo"]
        end
    end

    Host --> IGW
    IGW --> NS_Shop
    NS_Shop --> NS_Data
    NS_Obs --> NS_Shop
    NS_Obs --> NS_Data
```

---

## L6 — Network, Traffic Routing & Service Mesh Flow

```mermaid
flowchart LR
    Client["Клиент / Locust"] -->|"HTTP :8080"| HAProxy["HAProxy<br/>(LB + HealthChecks)<br/>+ Keepalived VRRP стенд"]
    HAProxy -->|"NodePort :30080"| IGW["Istio IngressGateway"]
    IGW -->|"gRPC ShouldRateLimit"| RL["Envoy RateLimit"]
    RL -->|"RESP :6379"| Valkey["Valkey"]
    IGW -->|"> limit"| R429["HTTP 429 Too Many Requests"]
    IGW -->|"<= limit (mTLS)"| Order["order-service<br/>(istio-proxy)"]
    Order -->|"mTLS + Retry(2) +<br/>CircuitBreaker(3x5xx -> eject 15s)"| Inv["inventory-service<br/>(istio-proxy)"]
```

---

## L7 — Observability Pipeline & Cold Storage Lifecycle

```mermaid
flowchart TB
    Apps["Микросервисы + Istio Sidecars + Kafka Exporter"]
    Apps -->|"/actuator/prometheus & :15020/stats"| VMAgent["vmagent"]
    VMAgent -->|"Remote Write"| VM["VictoriaMetrics"]

    Apps -->|"stdout ECS JSON Logs"| FB["Fluent Bit DaemonSet"]
    FB -->|"HTTP /insert/jsonline"| VL["VictoriaLogs"]

    Apps -->|"OTLP :4318 / :4317"| Jaeger["Jaeger All-in-One"]

    VM --> Grafana["Grafana<br/>(Dashboards + Alert Rules)"]
    VL --> Grafana
    Jaeger --> Grafana

    Kafka["Kafka Topics"] -->|"Consume"| Analytics["analytics-audit-service"]
    Analytics -->|"MergeTree + 90d TTL"| CH["ClickHouse Cold Storage"]
```

---

## Sequence Diagrams

### S1. Успешное оформление заказа (Cache + HTTP Pre-check + Kafka Saga + ClickHouse)

```mermaid
sequenceDiagram
    actor User as shop-cli
    participant GW as HAProxy / Istio GW
    participant RL as RateLimit + Valkey
    participant Ord as order-service
    participant Inv as inventory-service
    participant K as Kafka (KRaft)
    participant An as analytics-audit-service
    participant CH as ClickHouse

    User->>GW: POST /api/v1/orders (Idempotency-Key)
    GW->>RL: gRPC ShouldRateLimit
    RL-->>GW: OK
    GW->>Ord: Forward request
    Ord->>RL: Check Idempotency-Key
    Ord->>Inv: GET /api/v1/inventory/items/{sku}
    Inv-->>Ord: 200 OK (Item price, cache hit/miss)
    Ord->>Ord: Save PENDING in PostgreSQL
    Ord->>K: Publish OrderCreatedEvent (orders.events)
    Ord-->>User: 202 Accepted (PENDING)

    K->>Inv: Consume OrderCreatedEvent
    Inv->>Inv: Atomic decrement in PostgreSQL + Invalidate Valkey
    Inv->>K: Publish StockReservedEvent (inventory.events)

    K->>Ord: Consume StockReservedEvent
    Ord->>Ord: Update order status -> RESERVED

    K->>An: Consume OrderCreated + StockReserved
    An->>CH: INSERT order_events_log & cold archive
```

### S2. Срабатывание Rate Limiter и Istio Circuit Breaker при отказе

```mermaid
sequenceDiagram
    actor Load as Locust / shop-cli burst
    participant GW as Istio IngressGateway
    participant RL as Envoy RateLimit (Valkey)
    participant Ord as order-service (Envoy)
    participant Inv as inventory-service

    loop Burst > 5 POST req / 1s
        Load->>GW: POST /api/v1/orders
        GW->>RL: Check limit
        RL-->>GW: OVER_LIMIT
        GW-->>Load: 429 Too Many Requests
    end

    Note over Inv: Chaos: inventory-service returns 500
    Load->>GW: POST /api/v1/orders
    GW->>Ord: Forward
    Ord->>Inv: GET /api/v1/inventory/items/{sku} (attempt 1..2 + retry)
    Inv-->>Ord: 500 Internal Server Error (x3 consecutive errors)
    Note over Ord: Istio OutlierDetection ejects inventory pod for 15s
    Load->>GW: Next POST /api/v1/orders
    GW->>Ord: Forward
    Ord-->>Load: 503 Service Unavailable (fail-fast, Circuit Open)
```
