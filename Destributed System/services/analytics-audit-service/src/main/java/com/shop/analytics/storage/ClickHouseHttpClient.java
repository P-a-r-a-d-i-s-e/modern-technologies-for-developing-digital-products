package com.shop.analytics.storage;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.shop.analytics.api.AnalyticsDtos.AnalyticsSummary;
import com.shop.analytics.api.AnalyticsDtos.ColdArchiveRow;
import com.shop.analytics.api.AnalyticsDtos.EventLogRow;
import com.shop.analytics.api.AnalyticsDtos.SkuBreakdown;
import java.math.BigDecimal;
import java.net.URI;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.util.UriComponentsBuilder;

@Component
public class ClickHouseHttpClient {

    private static final Logger log = LoggerFactory.getLogger(ClickHouseHttpClient.class);

    private final RestClient restClient;
    private final ObjectMapper objectMapper;
    private final String baseUrl;
    private final String database;
    private final String user;
    private final String password;
    private final AtomicBoolean schemaInitialized = new AtomicBoolean(false);

    public ClickHouseHttpClient(
            RestClient.Builder restClientBuilder,
            ObjectMapper objectMapper,
            @Value("${app.clickhouse.url}") String baseUrl,
            @Value("${app.clickhouse.database}") String database,
            @Value("${app.clickhouse.user:default}") String user,
            @Value("${app.clickhouse.password:}") String password) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(2));
        factory.setReadTimeout(Duration.ofSeconds(5));
        this.restClient = restClientBuilder.requestFactory(factory).build();
        this.objectMapper = objectMapper;
        this.baseUrl = baseUrl;
        this.database = database;
        this.user = user;
        this.password = password;
    }

    public void ensureSchema() {
        if (schemaInitialized.get()) {
            return;
        }
        synchronized (schemaInitialized) {
            if (schemaInitialized.get()) {
                return;
            }
            executeSql("CREATE DATABASE IF NOT EXISTS " + database);
            executeSql("""
                CREATE TABLE IF NOT EXISTS %s.order_events_log (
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
                TTL toDateTime(occurred_at) + INTERVAL 90 DAY DELETE
                """.formatted(database));
            executeSql("""
                CREATE TABLE IF NOT EXISTS %s.orders_cold_archive (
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
                TTL toDateTime(updated_at) + INTERVAL 365 DAY DELETE
                """.formatted(database));
            schemaInitialized.set(true);
            log.info("Verified ClickHouse schema in database={}", database);
        }
    }

    public void insertEventLogs(List<EventLogRow> rows) {
        if (rows.isEmpty()) {
            return;
        }
        ensureSchema();
        insertJsonEachRow("INSERT INTO %s.order_events_log FORMAT JSONEachRow".formatted(database), rows);
    }

    public void insertColdArchives(List<ColdArchiveRow> rows) {
        if (rows.isEmpty()) {
            return;
        }
        ensureSchema();
        insertJsonEachRow("INSERT INTO %s.orders_cold_archive FORMAT JSONEachRow".formatted(database), rows);
    }

    public AnalyticsSummary fetchSummary() {
        ensureSchema();
        JsonNode eventsJson = queryJson("SELECT count() AS cnt FROM %s.order_events_log FORMAT JSON".formatted(database));
        long totalEvents = eventsJson.path("data").isArray() && !eventsJson.path("data").isEmpty()
            ? eventsJson.path("data").get(0).path("cnt").asLong(0) : 0;

        JsonNode archiveJson = queryJson("""
            SELECT
                count() AS total_orders,
                countIf(final_status = 'RESERVED') AS reserved_orders,
                countIf(final_status = 'REJECTED') AS rejected_orders,
                coalesce(sumIf(total_amount, final_status = 'RESERVED'), 0) AS reserved_revenue
            FROM %s.orders_cold_archive FINAL
            FORMAT JSON
            """.formatted(database));

        long totalOrders = 0;
        long reservedOrders = 0;
        long rejectedOrders = 0;
        BigDecimal reservedRevenue = BigDecimal.ZERO;
        if (archiveJson.path("data").isArray() && !archiveJson.path("data").isEmpty()) {
            JsonNode row = archiveJson.path("data").get(0);
            totalOrders = row.path("total_orders").asLong(0);
            reservedOrders = row.path("reserved_orders").asLong(0);
            rejectedOrders = row.path("rejected_orders").asLong(0);
            reservedRevenue = new BigDecimal(row.path("reserved_revenue").asText("0"));
        }

        JsonNode skuJson = queryJson("""
            SELECT
                sku,
                count() AS orders_count,
                coalesce(sum(total_amount), 0) AS total_amount
            FROM %s.orders_cold_archive FINAL
            WHERE final_status = 'RESERVED'
            GROUP BY sku
            ORDER BY orders_count DESC
            LIMIT 10
            FORMAT JSON
            """.formatted(database));

        List<SkuBreakdown> topSkus = new ArrayList<>();
        for (JsonNode row : skuJson.path("data")) {
            topSkus.add(new SkuBreakdown(
                row.path("sku").asText(),
                row.path("orders_count").asLong(0),
                new BigDecimal(row.path("total_amount").asText("0"))
            ));
        }

        return new AnalyticsSummary(totalEvents, totalOrders, reservedOrders, rejectedOrders, reservedRevenue, topSkus);
    }

    public List<EventLogRow> fetchOrderEvents(UUID orderId) {
        ensureSchema();
        JsonNode json = queryJson("""
            SELECT
                toString(event_id) AS event_id,
                toString(order_id) AS order_id,
                event_type,
                sku,
                quantity,
                total_amount,
                reason,
                toString(occurred_at) AS occurred_at
            FROM %s.order_events_log
            WHERE order_id = toUUID('%s')
            ORDER BY occurred_at ASC
            FORMAT JSON
            """.formatted(database, orderId.toString()));

        List<EventLogRow> result = new ArrayList<>();
        for (JsonNode row : json.path("data")) {
            result.add(new EventLogRow(
                row.path("event_id").asText(),
                row.path("order_id").asText(),
                row.path("event_type").asText(),
                row.path("sku").asText(),
                row.path("quantity").asInt(),
                new BigDecimal(row.path("total_amount").asText("0")),
                row.path("reason").asText(""),
                row.path("occurred_at").asText()
            ));
        }
        return result;
    }

    private void insertJsonEachRow(String query, List<?> rows) {
        StringBuilder ndjson = new StringBuilder();
        try {
            for (Object row : rows) {
                ndjson.append(objectMapper.writeValueAsString(row)).append('\n');
            }
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException("Failed to serialize ClickHouse payload", ex);
        }
        URI uri = buildUri(query, true);
        restClient.post()
            .uri(uri)
            .headers(this::applyAuth)
            .contentType(MediaType.TEXT_PLAIN)
            .body(ndjson.toString())
            .retrieve()
            .toBodilessEntity();
    }

    private JsonNode queryJson(String sql) {
        URI uri = buildUri(null, false);
        String body = restClient.post()
            .uri(uri)
            .headers(this::applyAuth)
            .contentType(MediaType.TEXT_PLAIN)
            .body(sql)
            .retrieve()
            .body(String.class);
        try {
            return objectMapper.readTree(body == null ? "{}" : body);
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException("Invalid JSON response from ClickHouse", ex);
        }
    }

    private void executeSql(String sql) {
        URI uri = buildUri(null, false);
        restClient.post()
            .uri(uri)
            .headers(this::applyAuth)
            .contentType(MediaType.TEXT_PLAIN)
            .body(sql)
            .retrieve()
            .toBodilessEntity();
    }

    private URI buildUri(String queryParam, boolean bestEffortDate) {
        UriComponentsBuilder builder = UriComponentsBuilder.fromUriString(baseUrl);
        if (queryParam != null) {
            builder.queryParam("query", queryParam);
        }
        if (bestEffortDate) {
            builder.queryParam("date_time_input_format", "best_effort");
        }
        return builder.build().encode().toUri();
    }

    private void applyAuth(org.springframework.http.HttpHeaders headers) {
        if (user != null && !user.isBlank()) {
            headers.set("X-ClickHouse-User", user);
        }
        if (password != null && !password.isEmpty()) {
            headers.set("X-ClickHouse-Key", password);
        }
    }
}
