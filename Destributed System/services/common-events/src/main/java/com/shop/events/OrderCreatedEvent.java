package com.shop.events;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record OrderCreatedEvent(
    UUID eventId,
    UUID orderId,
    String sku,
    int quantity,
    BigDecimal totalAmount,
    Instant occurredAt
) implements DomainEvent {
}
