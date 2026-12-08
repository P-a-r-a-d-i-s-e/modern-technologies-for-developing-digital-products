package com.shop.analytics.api;

import com.shop.analytics.api.AnalyticsDtos.AnalyticsSummary;
import com.shop.analytics.api.AnalyticsDtos.EventLogRow;
import com.shop.analytics.storage.ClickHouseHttpClient;
import java.util.List;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/analytics")
public class AnalyticsController {

    private final ClickHouseHttpClient clickHouse;

    public AnalyticsController(ClickHouseHttpClient clickHouse) {
        this.clickHouse = clickHouse;
    }

    @GetMapping("/summary")
    public AnalyticsSummary summary() {
        return clickHouse.fetchSummary();
    }

    @GetMapping("/orders/{orderId}")
    public List<EventLogRow> orderTimeline(@PathVariable("orderId") UUID orderId) {
        return clickHouse.fetchOrderEvents(orderId);
    }
}
