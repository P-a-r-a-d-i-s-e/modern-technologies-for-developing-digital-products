package com.shop.inventory.api;

import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.math.BigDecimal;
import java.time.Instant;

public final class InventoryDtos {

    private InventoryDtos() {
    }

    public record UpsertItemRequest(
        @NotBlank String sku,
        @NotBlank String name,
        @NotNull @DecimalMin("0.01") BigDecimal price,
        @Min(0) int availableQty
    ) {
    }

    public record ItemResponse(
        String sku,
        String name,
        BigDecimal price,
        int availableQty,
        Instant updatedAt,
        boolean cacheHit
    ) {
        public ItemResponse withCacheHit(boolean hit) {
            return new ItemResponse(sku, name, price, availableQty, updatedAt, hit);
        }
    }
}
