package com.shop.events;

import com.fasterxml.jackson.annotation.JsonSubTypes;
import com.fasterxml.jackson.annotation.JsonTypeInfo;
import java.time.Instant;
import java.util.UUID;

@JsonTypeInfo(use = JsonTypeInfo.Id.NAME, include = JsonTypeInfo.As.PROPERTY, property = "eventType")
@JsonSubTypes({
    @JsonSubTypes.Type(value = OrderCreatedEvent.class, name = "ORDER_CREATED"),
    @JsonSubTypes.Type(value = StockReservedEvent.class, name = "STOCK_RESERVED"),
    @JsonSubTypes.Type(value = StockRejectedEvent.class, name = "STOCK_REJECTED")
})
public sealed interface DomainEvent permits OrderCreatedEvent, StockReservedEvent, StockRejectedEvent {
    UUID eventId();
    UUID orderId();
    String sku();
    Instant occurredAt();

    default String eventTypeName() {
        return switch (this) {
            case OrderCreatedEvent _ -> "ORDER_CREATED";
            case StockReservedEvent _ -> "STOCK_RESERVED";
            case StockRejectedEvent _ -> "STOCK_REJECTED";
        };
    }
}
