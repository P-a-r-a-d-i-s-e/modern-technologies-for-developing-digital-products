package com.shop.analytics.service;

import com.shop.analytics.api.AnalyticsDtos.ColdArchiveRow;
import com.shop.analytics.api.AnalyticsDtos.EventLogRow;
import com.shop.analytics.storage.ClickHouseHttpClient;
import com.shop.events.DomainEvent;
import com.shop.events.OrderCreatedEvent;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

@Service
public class AuditIngestionService {

    private static final Logger log = LoggerFactory.getLogger(AuditIngestionService.class);

    private final ClickHouseHttpClient clickHouse;
    private final Counter ingestedEventsCounter;
    private final Timer e2eLatencyTimer;

    public AuditIngestionService(ClickHouseHttpClient clickHouse, MeterRegistry meterRegistry) {
        this.clickHouse = clickHouse;
        this.ingestedEventsCounter = meterRegistry.counter("analytics.clickhouse.events.ingested");
        this.e2eLatencyTimer = Timer.builder("eda.event.e2e.latency")
            .description("End-to-end latency from event creation to ClickHouse audit ingestion")
            .publishPercentileHistogram()
            .register(meterRegistry);
    }

    public void ingestBatch(List<DomainEvent> events) {
        if (events == null || events.isEmpty()) {
            return;
        }
        List<EventLogRow> eventRows = new ArrayList<>(events.size());
        List<ColdArchiveRow> archiveRows = new ArrayList<>(events.size());
        Instant now = Instant.now();

        for (DomainEvent event : events) {
            switch (event) {
                case OrderCreatedEvent e -> {
                    eventRows.add(new EventLogRow(
                        e.eventId().toString(),
                        e.orderId().toString(),
                        "ORDER_CREATED",
                        e.sku(),
                        e.quantity(),
                        e.totalAmount(),
                        "",
                        e.occurredAt().toString()
                    ));
                    archiveRows.add(new ColdArchiveRow(
                        e.orderId().toString(),
                        e.sku(),
                        e.quantity(),
                        e.totalAmount(),
                        "PENDING",
                        "",
                        e.occurredAt().toString()
                    ));
                }
                case StockReservedEvent e -> {
                    eventRows.add(new EventLogRow(
                        e.eventId().toString(),
                        e.orderId().toString(),
                        "STOCK_RESERVED",
                        e.sku(),
                        e.reservedQty(),
                        e.totalAmount(),
                        "",
                        e.occurredAt().toString()
                    ));
                    archiveRows.add(new ColdArchiveRow(
                        e.orderId().toString(),
                        e.sku(),
                        e.reservedQty(),
                        e.totalAmount(),
                        "RESERVED",
                        "",
                        e.occurredAt().toString()
                    ));
                }
                case StockRejectedEvent e -> {
                    eventRows.add(new EventLogRow(
                        e.eventId().toString(),
                        e.orderId().toString(),
                        "STOCK_REJECTED",
                        e.sku(),
                        e.requestedQty(),
                        e.totalAmount(),
                        e.reason(),
                        e.occurredAt().toString()
                    ));
                    archiveRows.add(new ColdArchiveRow(
                        e.orderId().toString(),
                        e.sku(),
                        e.requestedQty(),
                        e.totalAmount(),
                        "REJECTED",
                        e.reason(),
                        e.occurredAt().toString()
                    ));
                }
            }

            Duration latency = Duration.between(event.occurredAt(), now);
            if (!latency.isNegative()) {
                e2eLatencyTimer.record(latency);
            }
        }

        clickHouse.insertEventLogs(eventRows);
        clickHouse.insertColdArchives(archiveRows);
        ingestedEventsCounter.increment(eventRows.size());
        log.info("Persisted {} event(s) to ClickHouse", eventRows.size());
    }
}
