# Service Catalog (Reference Baseline)

| Service | Tier | Critical Dependencies | Typical Failure Modes |
|---|---|---|---|
| `api-gateway` | Tier-1 | `auth-service`, `checkout-service`, `redis-cache` | Upstream timeout, TLS/rate-limit saturation |
| `checkout-service` | Tier-1 | `orders-db`, `payment-gateway`, `inventory-service` | Connection pool exhaustion, bad release config |
| `orders-db` | Tier-0 | Host storage, connection pooler | Lock contention, slow queries, max_connections |
| `auth-service` | Tier-1 | `identity-db`, `idp-external` | Token verification timeout, JWKS fetch error |
| `worker-billing` | Tier-2 | `orders-db`, `payment-gateway`, `queue-broker` | Memory leak, OOMKilled, retry storm |
| `search-service` | Tier-2 | `search-index`, `object-storage` | Heap pressure, GC pause, index corruption |
