package com.shop.order.service;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

@Service
public class IdempotencyService {

    private static final Logger log = LoggerFactory.getLogger(IdempotencyService.class);
    private static final String KEY_PREFIX = "idemp:order:";
    private static final Duration TTL = Duration.ofHours(24);

    private final StringRedisTemplate redisTemplate;

    public IdempotencyService(StringRedisTemplate redisTemplate) {
        this.redisTemplate = redisTemplate;
    }

    public Optional<UUID> findExistingOrderId(String idempotencyKey) {
        if (idempotencyKey == null || idempotencyKey.isBlank()) {
            return Optional.empty();
        }
        try {
            String value = redisTemplate.opsForValue().get(KEY_PREFIX + idempotencyKey);
            return value == null ? Optional.empty() : Optional.of(UUID.fromString(value));
        } catch (Exception ex) {
            log.warn("Valkey idempotency read failed for key={}: {}", idempotencyKey, ex.getMessage());
            return Optional.empty();
        }
    }

    public void recordOrderId(String idempotencyKey, UUID orderId) {
        if (idempotencyKey == null || idempotencyKey.isBlank()) {
            return;
        }
        try {
            redisTemplate.opsForValue().setIfAbsent(KEY_PREFIX + idempotencyKey, orderId.toString(), TTL);
        } catch (Exception ex) {
            log.warn("Valkey idempotency write skipped for key={}: {}", idempotencyKey, ex.getMessage());
        }
    }
}
