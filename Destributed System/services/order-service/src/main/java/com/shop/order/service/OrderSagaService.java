package com.shop.order.service;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.events.OrderCreatedEvent;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import com.shop.order.api.OrderDtos.CreateOrderRequest;
import com.shop.order.api.OrderDtos.InventoryItemSnapshot;
import com.shop.order.api.OrderDtos.OrderResponse;
import com.shop.order.domain.OrderEntity;
import com.shop.order.domain.OrderStatus;
import com.shop.order.repository.OrderRepository;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class OrderSagaService {

    private static final Logger log = LoggerFactory.getLogger(OrderSagaService.class);

    private final OrderRepository orderRepository;
    private final IdempotencyService idempotencyService;
    private final InventoryHttpClient inventoryHttpClient;
    private final KafkaTemplate<String, DomainEvent> kafkaTemplate;
    private final Counter ordersCreatedCounter;
    private final Counter ordersReservedCounter;
    private final Counter ordersRejectedCounter;

    public OrderSagaService(
            OrderRepository orderRepository,
            IdempotencyService idempotencyService,
            InventoryHttpClient inventoryHttpClient,
            KafkaTemplate<String, DomainEvent> kafkaTemplate,
            MeterRegistry meterRegistry) {
        this.orderRepository = orderRepository;
        this.idempotencyService = idempotencyService;
        this.inventoryHttpClient = inventoryHttpClient;
        this.kafkaTemplate = kafkaTemplate;
        this.ordersCreatedCounter = meterRegistry.counter("shop.orders.total", "stage", "created");
        this.ordersReservedCounter = meterRegistry.counter("shop.orders.total", "stage", "reserved");
        this.ordersRejectedCounter = meterRegistry.counter("shop.orders.total", "stage", "rejected");
    }

    @Transactional
    public OrderResponse createOrder(CreateOrderRequest request, String idempotencyKey) {
        Optional<UUID> existingOrderId = idempotencyService.findExistingOrderId(idempotencyKey);
        if (existingOrderId.isPresent()) {
            Optional<OrderEntity> existing = orderRepository.findById(existingOrderId.get());
            if (existing.isPresent()) {
                log.info("Idempotent replay for key={} orderId={}", idempotencyKey, existingOrderId.get());
                return toResponse(existing.get(), true);
            }
        }

        InventoryItemSnapshot item = inventoryHttpClient.fetchItem(request.sku());
        BigDecimal totalAmount = item.price().multiply(BigDecimal.valueOf(request.quantity()));
        UUID orderId = UUID.randomUUID();
        Instant now = Instant.now();

        OrderEntity order = new OrderEntity(
            orderId,
            request.sku(),
            request.quantity(),
            item.price(),
            totalAmount,
            OrderStatus.PENDING,
            now
        );
        orderRepository.save(order);
        idempotencyService.recordOrderId(idempotencyKey, orderId);

        OrderCreatedEvent event = new OrderCreatedEvent(
            UUID.randomUUID(),
            orderId,
            request.sku(),
            request.quantity(),
            totalAmount,
            now
        );
        kafkaTemplate.send(KafkaTopics.ORDERS_EVENTS, orderId.toString(), event);
        ordersCreatedCounter.increment();
        log.info("Created orderId={} sku={} qty={} total={}", orderId, request.sku(), request.quantity(), totalAmount);

        return toResponse(order, false);
    }

    @Transactional(readOnly = true)
    public Optional<OrderResponse> getOrder(UUID orderId) {
        return orderRepository.findById(orderId).map(o -> toResponse(o, false));
    }

    @Transactional(readOnly = true)
    public List<OrderResponse> listOrders() {
        return orderRepository.findAll().stream()
            .map(o -> toResponse(o, false))
            .toList();
    }

    @Transactional
    public void handleInventoryEvent(DomainEvent event) {
        switch (event) {
            case StockReservedEvent reserved -> orderRepository.findById(reserved.orderId()).ifPresent(order -> {
                if (order.getStatus() == OrderStatus.PENDING) {
                    order.setStatus(OrderStatus.RESERVED);
                    order.setUpdatedAt(Instant.now());
                    orderRepository.save(order);
                    ordersReservedCounter.increment();
                    log.info("Order RESERVED orderId={}", order.getId());
                }
            });
            case StockRejectedEvent rejected -> orderRepository.findById(rejected.orderId()).ifPresent(order -> {
                if (order.getStatus() == OrderStatus.PENDING) {
                    order.setStatus(OrderStatus.REJECTED);
                    order.setRejectionReason(rejected.reason());
                    order.setUpdatedAt(Instant.now());
                    orderRepository.save(order);
                    ordersRejectedCounter.increment();
                    log.warn("Order REJECTED orderId={} reason={}", order.getId(), rejected.reason());
                }
            });
            case OrderCreatedEvent _ -> log.debug("Ignoring OrderCreatedEvent in order-service");
        }
    }

    private OrderResponse toResponse(OrderEntity order, boolean replay) {
        return new OrderResponse(
            order.getId(),
            order.getSku(),
            order.getQuantity(),
            order.getUnitPrice(),
            order.getTotalAmount(),
            order.getStatus(),
            order.getRejectionReason(),
            order.getCreatedAt(),
            order.getUpdatedAt(),
            replay
        );
    }
}
