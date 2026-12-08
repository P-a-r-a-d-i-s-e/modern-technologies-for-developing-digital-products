package com.shop.inventory.service;

import com.shop.events.DomainEvent;
import com.shop.events.KafkaTopics;
import com.shop.events.OrderCreatedEvent;
import com.shop.events.StockRejectedEvent;
import com.shop.events.StockReservedEvent;
import com.shop.inventory.api.InventoryDtos.ItemResponse;
import com.shop.inventory.api.InventoryDtos.UpsertItemRequest;
import com.shop.inventory.domain.InventoryItem;
import com.shop.inventory.domain.ProcessedEvent;
import com.shop.inventory.repository.InventoryRepository;
import com.shop.inventory.repository.ProcessedEventRepository;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class InventoryDomainService {

    private static final Logger log = LoggerFactory.getLogger(InventoryDomainService.class);

    private final InventoryRepository inventoryRepository;
    private final ProcessedEventRepository processedEventRepository;
    private final InventoryCacheService cacheService;
    private final KafkaTemplate<String, DomainEvent> kafkaTemplate;
    private final AtomicBoolean faultMode = new AtomicBoolean(false);

    public InventoryDomainService(
            InventoryRepository inventoryRepository,
            ProcessedEventRepository processedEventRepository,
            InventoryCacheService cacheService,
            KafkaTemplate<String, DomainEvent> kafkaTemplate) {
        this.inventoryRepository = inventoryRepository;
        this.processedEventRepository = processedEventRepository;
        this.cacheService = cacheService;
        this.kafkaTemplate = kafkaTemplate;
    }

    public void setFaultMode(boolean enabled) {
        faultMode.set(enabled);
        log.warn("Inventory faultMode set to {}", enabled);
    }

    public boolean isFaultMode() {
        return faultMode.get();
    }

    @Transactional
    public ItemResponse upsertItem(UpsertItemRequest request) {
        Instant now = Instant.now();
        InventoryItem entity = inventoryRepository.findById(request.sku())
            .map(existing -> {
                existing.setName(request.name());
                existing.setPrice(request.price());
                existing.setAvailableQty(request.availableQty());
                existing.setUpdatedAt(now);
                return existing;
            })
            .orElseGet(() -> new InventoryItem(
                request.sku(),
                request.name(),
                request.price(),
                request.availableQty(),
                now
            ));

        InventoryItem saved = inventoryRepository.save(entity);
        cacheService.evict(saved.getSku());
        return toResponse(saved, false);
    }

    @Transactional(readOnly = true)
    public Optional<ItemResponse> getItem(String sku) {
        if (faultMode.get()) {
            throw new IllegalStateException("Injected fault in inventory-service");
        }
        Optional<ItemResponse> cached = cacheService.get(sku);
        if (cached.isPresent()) {
            return cached;
        }
        return inventoryRepository.findById(sku).map(entity -> {
            ItemResponse response = toResponse(entity, false);
            cacheService.put(response);
            return response;
        });
    }

    @Transactional(readOnly = true)
    public List<ItemResponse> listItems() {
        return inventoryRepository.findAll().stream()
            .map(e -> toResponse(e, false))
            .toList();
    }

    @Transactional
    public void handleOrderCreated(OrderCreatedEvent event) {
        if (processedEventRepository.existsById(event.eventId())) {
            log.info("Skipping duplicate OrderCreatedEvent eventId={}", event.eventId());
            return;
        }
        processedEventRepository.save(new ProcessedEvent(event.eventId(), Instant.now()));

        int updatedRows = inventoryRepository.reserveStock(event.sku(), event.quantity(), Instant.now());
        if (updatedRows > 0) {
            cacheService.evict(event.sku());
            StockReservedEvent reserved = new StockReservedEvent(
                UUID.randomUUID(),
                event.orderId(),
                event.sku(),
                event.quantity(),
                event.totalAmount(),
                Instant.now()
            );
            kafkaTemplate.send(KafkaTopics.INVENTORY_EVENTS, event.orderId().toString(), reserved);
            log.info("Reserved stock orderId={} sku={} qty={}", event.orderId(), event.sku(), event.quantity());
        } else {
            String reason = inventoryRepository.existsById(event.sku())
                ? "INSUFFICIENT_STOCK"
                : "ITEM_NOT_FOUND";
            StockRejectedEvent rejected = new StockRejectedEvent(
                UUID.randomUUID(),
                event.orderId(),
                event.sku(),
                event.quantity(),
                event.totalAmount(),
                reason,
                Instant.now()
            );
            kafkaTemplate.send(KafkaTopics.INVENTORY_EVENTS, event.orderId().toString(), rejected);
            log.warn("Rejected stock orderId={} sku={} reason={}", event.orderId(), event.sku(), reason);
        }
    }

    private ItemResponse toResponse(InventoryItem item, boolean cacheHit) {
        return new ItemResponse(
            item.getSku(),
            item.getName(),
            item.getPrice(),
            item.getAvailableQty(),
            item.getUpdatedAt(),
            cacheHit
        );
    }
}
