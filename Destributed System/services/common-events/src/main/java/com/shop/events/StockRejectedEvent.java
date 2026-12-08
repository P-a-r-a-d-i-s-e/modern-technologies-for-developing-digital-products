package com.shop.events;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record StockRejectedEvent(
    UUID eventId,
    UUID orderId,
    String sku,
    int requestedQty,
    BigDecimal totalAmount,
    String reason,
    Instant occurredAt
) implements DomainEvent {
}
