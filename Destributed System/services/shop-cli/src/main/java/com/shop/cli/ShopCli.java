package com.shop.cli;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import java.math.BigDecimal;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
import picocli.CommandLine;
import picocli.CommandLine.Command;
import picocli.CommandLine.Option;
import picocli.CommandLine.ParentCommand;

@Command(
    name = "shop-cli",
    mixinStandardHelpOptions = true,
    version = "1.0.0",
    description = "CLI-клиент для Distributed Order & Inventory Platform",
    subcommands = {
        ShopCli.ItemCommand.class,
        ShopCli.OrderCommand.class,
        ShopCli.AnalyticsCommand.class,
        ShopCli.FaultCommand.class,
        ShopCli.BurstCommand.class
    }
)
public class ShopCli implements Callable<Integer> {

    @Option(names = {"-g", "--gateway"}, description = "URL Gateway/HAProxy (по умолчанию http://localhost:8080)")
    String gatewayUrl = System.getenv().getOrDefault("SHOP_GATEWAY_URL", "http://localhost:8080");

    @Option(names = {"-c", "--compose"}, description = "Прямой режим docker-compose (порты 8081/8082/8083 без Gateway)")
    boolean composeMode = false;

    final HttpClient http = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(3))
        .build();

    final ObjectMapper mapper = new ObjectMapper()
        .enable(SerializationFeature.INDENT_OUTPUT);

    public static void main(String[] args) {
        int exitCode = new CommandLine(new ShopCli()).execute(args);
        System.exit(exitCode);
    }

    @Override
    public Integer call() {
        CommandLine.usage(this, System.out);
        return 0;
    }

    String resolveUrl(String path) {
        if (!composeMode) {
            return gatewayUrl.replaceAll("/+$", "") + path;
        }
        if (path.startsWith("/api/v1/orders")) {
            return "http://localhost:8081" + path;
        }
        if (path.startsWith("/api/v1/inventory")) {
            return "http://localhost:8082" + path;
        }
        if (path.startsWith("/api/v1/analytics")) {
            return "http://localhost:8083" + path;
        }
        return gatewayUrl + path;
    }

    int sendAndPrint(HttpRequest request) throws Exception {
        HttpResponse<String> resp = http.send(request, HttpResponse.BodyHandlers.ofString());
        System.out.println("HTTP " + resp.statusCode());
        resp.headers().firstValue("X-Cache").ifPresent(v -> System.out.println("X-Cache: " + v));
        resp.headers().firstValue("x-envoy-ratelimited").ifPresent(v -> System.out.println("RateLimited: " + v));
        String body = resp.body();
        if (body != null && !body.isBlank()) {
            try {
                JsonNode tree = mapper.readTree(body);
                System.out.println(mapper.writeValueAsString(tree));
            } catch (Exception ignored) {
                System.out.println(body);
            }
        }
        return resp.statusCode() >= 400 ? 1 : 0;
    }

    @Command(name = "item", description = "Управление каталогом и остатками", subcommands = {
        ItemCreate.class, ItemGet.class, ItemList.class
    })
    static class ItemCommand {
        @ParentCommand ShopCli root;
    }

    @Command(name = "create", description = "Создать или обновить товар")
    static class ItemCreate implements Callable<Integer> {
        @ParentCommand ItemCommand parent;
        @Option(names = "--sku", required = true) String sku;
        @Option(names = "--name", required = true) String name;
        @Option(names = "--price", required = true) BigDecimal price;
        @Option(names = "--qty", required = true) int qty;

        @Override
        public Integer call() throws Exception {
            String json = parent.root.mapper.writeValueAsString(Map.of(
                "sku", sku,
                "name", name,
                "price", price,
                "availableQty", qty
            ));
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/inventory/items")))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json))
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "get", description = "Получить товар по SKU (проверка Valkey HIT/MISS)")
    static class ItemGet implements Callable<Integer> {
        @ParentCommand ItemCommand parent;
        @Option(names = "--sku", required = true) String sku;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/inventory/items/" + sku)))
                .GET()
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "list", description = "Список всех товаров")
    static class ItemList implements Callable<Integer> {
        @ParentCommand ItemCommand parent;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/inventory/items")))
                .GET()
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "order", description = "Работа с заказами", subcommands = {
        OrderCreate.class, OrderGet.class
    })
    static class OrderCommand {
        @ParentCommand ShopCli root;
    }

    @Command(name = "create", description = "Создать заказ")
    static class OrderCreate implements Callable<Integer> {
        @ParentCommand OrderCommand parent;
        @Option(names = "--sku", required = true) String sku;
        @Option(names = "--qty", required = true) int qty;
        @Option(names = {"-k", "--idempotency-key"}, description = "Ключ идемпотентности")
        String idempotencyKey = UUID.randomUUID().toString();

        @Override
        public Integer call() throws Exception {
            System.out.println("Idempotency-Key: " + idempotencyKey);
            String json = parent.root.mapper.writeValueAsString(Map.of(
                "sku", sku,
                "quantity", qty
            ));
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/orders")))
                .header("Content-Type", "application/json")
                .header("Idempotency-Key", idempotencyKey)
                .POST(HttpRequest.BodyPublishers.ofString(json))
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "get", description = "Получить статус заказа по ID")
    static class OrderGet implements Callable<Integer> {
        @ParentCommand OrderCommand parent;
        @Option(names = "--id", required = true) String id;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/orders/" + id)))
                .GET()
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "analytics", description = "Аналитика и холодный аудит (ClickHouse)", subcommands = {
        AnalyticsSummaryCmd.class, AnalyticsEventsCmd.class
    })
    static class AnalyticsCommand {
        @ParentCommand ShopCli root;
    }

    @Command(name = "summary", description = "Сводная аналитика по заказам из ClickHouse")
    static class AnalyticsSummaryCmd implements Callable<Integer> {
        @ParentCommand AnalyticsCommand parent;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/analytics/summary")))
                .GET()
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "events", description = "История событий заказа из ClickHouse")
    static class AnalyticsEventsCmd implements Callable<Integer> {
        @ParentCommand AnalyticsCommand parent;
        @Option(names = "--order-id", required = true) String orderId;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(parent.root.resolveUrl("/api/v1/analytics/orders/" + orderId)))
                .GET()
                .build();
            return parent.root.sendAndPrint(req);
        }
    }

    @Command(name = "fault", description = "Включить/выключить chaos-режим 500 в inventory-service")
    static class FaultCommand implements Callable<Integer> {
        @ParentCommand ShopCli root;
        @Option(names = "--enabled", required = true) boolean enabled;

        @Override
        public Integer call() throws Exception {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(root.resolveUrl("/api/v1/inventory/admin/fault?enabled=" + enabled)))
                .POST(HttpRequest.BodyPublishers.noBody())
                .build();
            return root.sendAndPrint(req);
        }
    }

    @Command(name = "burst", description = "Серия быстрых запросов для проверки Rate Limiter (429)")
    static class BurstCommand implements Callable<Integer> {
        @ParentCommand ShopCli root;
        @Option(names = "--sku", defaultValue = "SKU-101") String sku;
        @Option(names = "--count", defaultValue = "12") int count;

        @Override
        public Integer call() throws Exception {
            int ok = 0;
            int limited = 0;
            int other = 0;
            for (int i = 1; i <= count; i++) {
                String json = root.mapper.writeValueAsString(Map.of("sku", sku, "quantity", 1));
                HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create(root.resolveUrl("/api/v1/orders")))
                    .header("Content-Type", "application/json")
                    .header("Idempotency-Key", UUID.randomUUID().toString())
                    .POST(HttpRequest.BodyPublishers.ofString(json))
                    .build();
                HttpResponse<String> resp = root.http.send(req, HttpResponse.BodyHandlers.ofString());
                System.out.printf("Req #%02d -> HTTP %d%n", i, resp.statusCode());
                if (resp.statusCode() == 429) {
                    limited++;
                } else if (resp.statusCode() >= 200 && resp.statusCode() < 300) {
                    ok++;
                } else {
                    other++;
                }
            }
            System.out.printf("Итог burst: 2xx=%d, 429(RateLimited)=%d, other=%d%n", ok, limited, other);
            return 0;
        }
    }
}
