package com.shop.order.messaging;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.order.service.OrderSagaService;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class InventoryEventListener {

    private final OrderSagaService orderSagaService;

    public InventoryEventListener(OrderSagaService orderSagaService) {
        this.orderSagaService = orderSagaService;
    }

    @KafkaListener(topics = KafkaTopics.INVENTORY_EVENTS, groupId = "order-service-group")
    public void onEvent(DomainEvent event) {
        orderSagaService.handleInventoryEvent(event);
    }
}
