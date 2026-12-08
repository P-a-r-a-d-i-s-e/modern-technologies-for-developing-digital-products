package com.shop.analytics.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

import com.shop.analytics.storage.ClickHouseHttpClient;
import com.shop.events.DomainEvent;
import com.shop.events.OrderCreatedEvent;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class AuditIngestionServiceTest {

    @Test
    void shouldTransformAndBatchInsertAllDomainEventTypes() {
        ClickHouseHttpClient ch = mock(ClickHouseHttpClient.class);
        SimpleMeterRegistry registry = new SimpleMeterRegistry();
        AuditIngestionService service = new AuditIngestionService(ch, registry);

        UUID order1 = UUID.randomUUID();
        UUID order2 = UUID.randomUUID();
        List<DomainEvent> batch = List.of(
            new OrderCreatedEvent(UUID.randomUUID(), order1, "SKU-1", 2, new BigDecimal("20.00"), Instant.now().minusMillis(15)),
            new StockReservedEvent(UUID.randomUUID(), order1, "SKU-1", 2, new BigDecimal("20.00"), Instant.now().minusMillis(5)),
            new StockRejectedEvent(UUID.randomUUID(), order2, "SKU-2", 50, new BigDecimal("500.00"), "INSUFFICIENT_STOCK", Instant.now())
        );

        service.ingestBatch(batch);

        verify(ch).insertEventLogs(argThat(rows -> rows.size() == 3 && rows.get(2).reason().equals("INSUFFICIENT_STOCK")));
        verify(ch).insertColdArchives(argThat(rows -> rows.size() == 3 && rows.get(1).final_status().equals("RESERVED")));
        assertThat(registry.counter("analytics.clickhouse.events.ingested").count()).isEqualTo(3.0);
        assertThat(registry.timer("eda.event.e2e.latency").count()).isEqualTo(3L);
    }
}
