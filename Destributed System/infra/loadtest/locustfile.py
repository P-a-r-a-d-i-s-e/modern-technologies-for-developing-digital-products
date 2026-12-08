import random
import uuid
from locust import HttpUser, between, task


class ShopUser(HttpUser):
    wait_time = between(0.8, 1.8)
    skus = ["SKU-101", "SKU-102", "SKU-103"]

    def on_start(self):
        for idx, sku in enumerate(self.skus, start=1):
            self.client.post(
                "/api/v1/inventory/items",
                json={
                    "sku": sku,
                    "name": f"LoadTest Item {idx}",
                    "price": 10.0 * idx,
                    "availableQty": 500000,
                },
                name="POST /api/v1/inventory/items (seed)",
            )

    @task(5)
    def read_inventory_cached(self):
        sku = random.choice(self.skus)
        self.client.get(
            f"/api/v1/inventory/items/{sku}",
            name="GET /api/v1/inventory/items/{sku}",
        )

    @task(4)
    def create_order_eda(self):
        sku = random.choice(self.skus)
        self.client.post(
            "/api/v1/orders",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            json={"sku": sku, "quantity": 1},
            name="POST /api/v1/orders",
        )

    @task(1)
    def read_analytics_clickhouse(self):
        self.client.get(
            "/api/v1/analytics/summary",
            name="GET /api/v1/analytics/summary",
        )
