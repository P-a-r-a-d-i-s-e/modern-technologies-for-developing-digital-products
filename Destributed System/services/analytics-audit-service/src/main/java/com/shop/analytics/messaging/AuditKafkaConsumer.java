package com.shop.analytics.messaging;

import com.shop.analytics.service.AuditIngestionService;
import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import java.util.List;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class AuditKafkaConsumer {

    private final AuditIngestionService ingestionService;

    public AuditKafkaConsumer(AuditIngestionService ingestionService) {
        this.ingestionService = ingestionService;
    }

    @KafkaListener(
        topics = {KafkaTopics.ORDERS_EVENTS, KafkaTopics.INVENTORY_EVENTS},
        groupId = "analytics-audit-group"
    )
    public void onEvent(DomainEvent event) {
        ingestionService.ingestBatch(List.of(event));
    }
}
