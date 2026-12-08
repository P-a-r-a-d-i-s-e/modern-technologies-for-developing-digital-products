CREATE DATABASE IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.order_events_log (
    event_id UUID,
    order_id UUID,
    event_type LowCardinality(String),
    sku String,
    quantity Int32,
    total_amount Decimal(12, 2),
    reason String,
    occurred_at DateTime64(3, 'UTC'),
    ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(occurred_at)
ORDER BY (order_id, occurred_at, event_id)
TTL toDateTime(occurred_at) + INTERVAL 90 DAY DELETE;

CREATE TABLE IF NOT EXISTS analytics.orders_cold_archive (
    order_id UUID,
    sku String,
    quantity Int32,
    total_amount Decimal(12, 2),
    final_status LowCardinality(String),
    reason String,
    updated_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(updated_at)
PARTITION BY toYYYYMM(updated_at)
ORDER BY order_id
TTL toDateTime(updated_at) + INTERVAL 365 DAY DELETE;

CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.daily_sku_stats_mv
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(day)
ORDER BY (day, sku, event_type)
AS SELECT
    toDate(occurred_at) AS day,
    sku,
    event_type,
    count() AS events_count,
    sum(total_amount) AS volume_amount
FROM analytics.order_events_log
GROUP BY day, sku, event_type;
