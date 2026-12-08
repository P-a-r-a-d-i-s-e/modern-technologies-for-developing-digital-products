package com.shop.inventory.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.events.OrderCreatedEvent;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import com.shop.inventory.api.InventoryDtos.ItemResponse;
import com.shop.inventory.domain.InventoryItem;
import com.shop.inventory.repository.InventoryRepository;
import com.shop.inventory.repository.ProcessedEventRepository;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.kafka.core.KafkaTemplate;

class InventoryDomainServiceTest {

    private InventoryRepository inventoryRepository;
    private ProcessedEventRepository processedEventRepository;
    private InventoryCacheService cacheService;
    private KafkaTemplate<String, DomainEvent> kafkaTemplate;
    private InventoryDomainService service;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() {
        inventoryRepository = mock(InventoryRepository.class);
        processedEventRepository = mock(ProcessedEventRepository.class);
        cacheService = mock(InventoryCacheService.class);
        kafkaTemplate = mock(KafkaTemplate.class);
        service = new InventoryDomainService(inventoryRepository, processedEventRepository, cacheService, kafkaTemplate);
    }

    @Test
    void shouldServeFromCacheOnHitWithoutQueryingDb() {
        ItemResponse cached = new ItemResponse("SKU-1", "Mouse", new BigDecimal("25.00"), 10, Instant.now(), true);
        when(cacheService.get("SKU-1")).thenReturn(Optional.of(cached));

        Optional<ItemResponse> result = service.getItem("SKU-1");

        assertThat(result).isPresent();
        assertThat(result.get().cacheHit()).isTrue();
        verify(inventoryRepository, never()).findById(any());
    }

    @Test
    void shouldPopulateCacheOnMiss() {
        when(cacheService.get("SKU-1")).thenReturn(Optional.empty());
        when(inventoryRepository.findById("SKU-1"))
            .thenReturn(Optional.of(new InventoryItem("SKU-1", "Mouse", new BigDecimal("25.00"), 10, Instant.now())));

        Optional<ItemResponse> result = service.getItem("SKU-1");

        assertThat(result).isPresent();
        assertThat(result.get().cacheHit()).isFalse();
        verify(cacheService).put(any());
    }

    @Test
    void shouldEmitStockReservedAndEvictCacheWhenStockAvailable() {
        UUID eventId = UUID.randomUUID();
        UUID orderId = UUID.randomUUID();
        OrderCreatedEvent event = new OrderCreatedEvent(
            eventId, orderId, "SKU-1", 2, new BigDecimal("50.00"), Instant.now());
        when(processedEventRepository.existsById(eventId)).thenReturn(false);
        when(inventoryRepository.reserveStock(eq("SKU-1"), eq(2), any())).thenReturn(1);

        service.handleOrderCreated(event);

        verify(cacheService).evict("SKU-1");
        ArgumentCaptor<DomainEvent> captor = ArgumentCaptor.forClass(DomainEvent.class);
        verify(kafkaTemplate).send(eq(KafkaTopics.INVENTORY_EVENTS), eq(orderId.toString()), captor.capture());
        assertThat(captor.getValue()).isInstanceOf(StockReservedEvent.class);
    }

    @Test
    void shouldEmitStockRejectedWhenInsufficientStock() {
        UUID eventId = UUID.randomUUID();
        UUID orderId = UUID.randomUUID();
        OrderCreatedEvent event = new OrderCreatedEvent(
            eventId, orderId, "SKU-1", 99, new BigDecimal("990.00"), Instant.now());
        when(processedEventRepository.existsById(eventId)).thenReturn(false);
        when(inventoryRepository.reserveStock(eq("SKU-1"), eq(99), any())).thenReturn(0);
        when(inventoryRepository.existsById("SKU-1")).thenReturn(true);

        service.handleOrderCreated(event);

        ArgumentCaptor<DomainEvent> captor = ArgumentCaptor.forClass(DomainEvent.class);
        verify(kafkaTemplate).send(eq(KafkaTopics.INVENTORY_EVENTS), eq(orderId.toString()), captor.capture());
        assertThat(captor.getValue()).isInstanceOf(StockRejectedEvent.class);
        assertThat(((StockRejectedEvent) captor.getValue()).reason()).isEqualTo("INSUFFICIENT_STOCK");
    }

    @Test
    void shouldThrowWhenFaultModeEnabled() {
        service.setFaultMode(true);
        assertThatThrownBy(() -> service.getItem("SKU-1"))
            .isInstanceOf(IllegalStateException.class);
    }
}
