package com.shop.inventory.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.shop.inventory.api.InventoryDtos.ItemResponse;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.util.Optional;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

@Service
public class InventoryCacheService {

    private static final Logger log = LoggerFactory.getLogger(InventoryCacheService.class);
    private static final String KEY_PREFIX = "inventory:item:";
    private static final Duration CACHE_TTL = Duration.ofSeconds(120);

    private final StringRedisTemplate redisTemplate;
    private final ObjectMapper objectMapper;
    private final Counter cacheHits;
    private final Counter cacheMisses;

    public InventoryCacheService(
            StringRedisTemplate redisTemplate,
            ObjectMapper objectMapper,
            MeterRegistry meterRegistry) {
        this.redisTemplate = redisTemplate;
        this.objectMapper = objectMapper;
        this.cacheHits = meterRegistry.counter("inventory.cache.requests", "result", "hit");
        this.cacheMisses = meterRegistry.counter("inventory.cache.requests", "result", "miss");
    }

    public Optional<ItemResponse> get(String sku) {
        try {
            String raw = redisTemplate.opsForValue().get(KEY_PREFIX + sku);
            if (raw == null) {
                cacheMisses.increment();
                return Optional.empty();
            }
            ItemResponse item = objectMapper.readValue(raw, ItemResponse.class).withCacheHit(true);
            cacheHits.increment();
            return Optional.of(item);
        } catch (Exception ex) {
            log.warn("Valkey read fallback to DB for sku={}: {}", sku, ex.getMessage());
            cacheMisses.increment();
            return Optional.empty();
        }
    }

    public void put(ItemResponse item) {
        try {
            String json = objectMapper.writeValueAsString(item.withCacheHit(false));
            redisTemplate.opsForValue().set(KEY_PREFIX + item.sku(), json, CACHE_TTL);
        } catch (JsonProcessingException | RuntimeException ex) {
            log.warn("Valkey write skipped for sku={}: {}", item.sku(), ex.getMessage());
        }
    }

    public void evict(String sku) {
        try {
            redisTemplate.delete(KEY_PREFIX + sku);
        } catch (RuntimeException ex) {
            log.warn("Valkey evict skipped for sku={}: {}", sku, ex.getMessage());
        }
    }
}
