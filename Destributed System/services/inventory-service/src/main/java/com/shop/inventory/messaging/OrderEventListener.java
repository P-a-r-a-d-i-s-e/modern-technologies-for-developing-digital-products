package com.shop.inventory.messaging;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.events.OrderCreatedEvent;
import com.shop.inventory.service.InventoryDomainService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class OrderEventListener {

    private static final Logger log = LoggerFactory.getLogger(OrderEventListener.class);
    private final InventoryDomainService inventoryDomainService;

    public OrderEventListener(InventoryDomainService inventoryDomainService) {
        this.inventoryDomainService = inventoryDomainService;
    }

    @KafkaListener(topics = KafkaTopics.ORDERS_EVENTS, groupId = "inventory-service-group")
    public void onEvent(DomainEvent event) {
        if (event instanceof OrderCreatedEvent orderCreated) {
            inventoryDomainService.handleOrderCreated(orderCreated);
        } else {
            log.debug("Ignoring non-OrderCreatedEvent type={}", event.eventTypeName());
        }
    }
}
