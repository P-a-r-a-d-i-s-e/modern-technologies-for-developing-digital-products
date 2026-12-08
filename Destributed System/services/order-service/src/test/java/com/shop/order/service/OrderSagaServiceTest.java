package com.shop.order.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import com.shop.order.api.OrderDtos.CreateOrderRequest;
import com.shop.order.api.OrderDtos.InventoryItemSnapshot;
import com.shop.order.api.OrderDtos.OrderResponse;
import com.shop.order.domain.OrderEntity;
import com.shop.order.domain.OrderStatus;
import com.shop.order.repository.OrderRepository;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.kafka.core.KafkaTemplate;

class OrderSagaServiceTest {

    private OrderRepository orderRepository;
    private IdempotencyService idempotencyService;
    private InventoryHttpClient inventoryHttpClient;
    private KafkaTemplate<String, DomainEvent> kafkaTemplate;
    private OrderSagaService service;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() {
        orderRepository = mock(OrderRepository.class);
        idempotencyService = mock(IdempotencyService.class);
        inventoryHttpClient = mock(InventoryHttpClient.class);
        kafkaTemplate = mock(KafkaTemplate.class);
        service = new OrderSagaService(
            orderRepository,
            idempotencyService,
            inventoryHttpClient,
            kafkaTemplate,
            new SimpleMeterRegistry()
        );
    }

    @Test
    void shouldReturnExistingOrderOnIdempotentReplay() {
        UUID existingId = UUID.randomUUID();
        OrderEntity entity = new OrderEntity(
            existingId, "SKU-1", 2, new BigDecimal("10.00"), new BigDecimal("20.00"),
            OrderStatus.RESERVED, Instant.now());
        when(idempotencyService.findExistingOrderId("key-123")).thenReturn(Optional.of(existingId));
        when(orderRepository.findById(existingId)).thenReturn(Optional.of(entity));

        OrderResponse response = service.createOrder(new CreateOrderRequest("SKU-1", 2), "key-123");

        assertThat(response.id()).isEqualTo(existingId);
        assertThat(response.idempotentReplay()).isTrue();
        verify(inventoryHttpClient, never()).fetchItem(any());
        verify(kafkaTemplate, never()).send(any(), any(), any());
    }

    @Test
    void shouldCreatePendingOrderAndPublishEvent() {
        when(idempotencyService.findExistingOrderId("key-new")).thenReturn(Optional.empty());
        when(inventoryHttpClient.fetchItem("SKU-1"))
            .thenReturn(new InventoryItemSnapshot("SKU-1", "Mouse", new BigDecimal("15.50"), 10));
        when(orderRepository.save(any())).thenAnswer(inv -> inv.getArgument(0));

        OrderResponse response = service.createOrder(new CreateOrderRequest("SKU-1", 3), "key-new");

        assertThat(response.status()).isEqualTo(OrderStatus.PENDING);
        assertThat(response.totalAmount()).isEqualByComparingTo("46.50");
        verify(idempotencyService).recordOrderId(eq("key-new"), eq(response.id()));
        verify(kafkaTemplate).send(eq(KafkaTopics.ORDERS_EVENTS), eq(response.id().toString()), any());
    }

    @Test
    void shouldUpdateOrderStatusOnSagaEvents() {
        UUID orderId = UUID.randomUUID();
        OrderEntity order = new OrderEntity(
            orderId, "SKU-1", 1, new BigDecimal("10.00"), new BigDecimal("10.00"),
            OrderStatus.PENDING, Instant.now());
        when(orderRepository.findById(orderId)).thenReturn(Optional.of(order));

        service.handleInventoryEvent(new StockReservedEvent(
            UUID.randomUUID(), orderId, "SKU-1", 1, new BigDecimal("10.00"), Instant.now()));
        assertThat(order.getStatus()).isEqualTo(OrderStatus.RESERVED);

        OrderEntity order2 = new OrderEntity(
            orderId, "SKU-1", 99, new BigDecimal("10.00"), new BigDecimal("990.00"),
            OrderStatus.PENDING, Instant.now());
        when(orderRepository.findById(orderId)).thenReturn(Optional.of(order2));
        service.handleInventoryEvent(new StockRejectedEvent(
            UUID.randomUUID(), orderId, "SKU-1", 99, new BigDecimal("990.00"), "INSUFFICIENT_STOCK", Instant.now()));
        assertThat(order2.getStatus()).isEqualTo(OrderStatus.REJECTED);
        assertThat(order2.getRejectionReason()).isEqualTo("INSUFFICIENT_STOCK");
    }
}
