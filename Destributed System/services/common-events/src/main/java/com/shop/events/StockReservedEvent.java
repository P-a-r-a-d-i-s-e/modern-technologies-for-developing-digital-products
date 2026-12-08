package com.shop.events;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record StockReservedEvent(
    UUID eventId,
    UUID orderId,
    String sku,
    int reservedQty,
    BigDecimal totalAmount,
    Instant occurredAt
) implements DomainEvent {
}
