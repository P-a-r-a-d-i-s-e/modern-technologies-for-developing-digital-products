package com.shop.order.api;

import com.shop.order.domain.OrderStatus;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public final class OrderDtos {

    private OrderDtos() {
    }

    public record CreateOrderRequest(
        @NotBlank String sku,
        @Min(1) int quantity
    ) {
    }

    public record OrderResponse(
        UUID id,
        String sku,
        int quantity,
        BigDecimal unitPrice,
        BigDecimal totalAmount,
        OrderStatus status,
        String rejectionReason,
        Instant createdAt,
        Instant updatedAt,
        boolean idempotentReplay
    ) {
        public OrderResponse withIdempotentReplay(boolean replay) {
            return new OrderResponse(
                id, sku, quantity, unitPrice, totalAmount,
                status, rejectionReason, createdAt, updatedAt, replay
            );
        }
    }

    public record InventoryItemSnapshot(
        String sku,
        String name,
        BigDecimal price,
        int availableQty
    ) {
    }
}
