package com.shop.analytics.api;

import java.math.BigDecimal;
import java.util.List;

public final class AnalyticsDtos {

    private AnalyticsDtos() {
    }

    public record EventLogRow(
        String event_id,
        String order_id,
        String event_type,
        String sku,
        int quantity,
        BigDecimal total_amount,
        String reason,
        String occurred_at
    ) {
    }

    public record ColdArchiveRow(
        String order_id,
        String sku,
        int quantity,
        BigDecimal total_amount,
        String final_status,
        String reason,
        String updated_at
    ) {
    }

    public record AnalyticsSummary(
        long totalEvents,
        long totalOrders,
        long reservedOrders,
        long rejectedOrders,
        BigDecimal reservedRevenue,
        List<SkuBreakdown> topSkus
    ) {
    }

    public record SkuBreakdown(
        String sku,
        long ordersCount,
        BigDecimal totalAmount
    ) {
    }
}
