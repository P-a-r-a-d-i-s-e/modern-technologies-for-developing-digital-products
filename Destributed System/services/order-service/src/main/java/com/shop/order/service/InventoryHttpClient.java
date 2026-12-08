package com.shop.order.service;

import com.shop.order.api.OrderDtos.InventoryItemSnapshot;
import com.shop.order.service.OrderExceptions.InventoryUnavailableException;
import com.shop.order.service.OrderExceptions.ItemNotFoundException;
import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class InventoryHttpClient {

    private final RestClient restClient;

    public InventoryHttpClient(
            RestClient.Builder restClientBuilder,
            @Value("${app.inventory.base-url}") String baseUrl) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(Duration.ofMillis(1000));
        requestFactory.setReadTimeout(Duration.ofMillis(1500));
        this.restClient = restClientBuilder
            .baseUrl(baseUrl)
            .requestFactory(requestFactory)
            .build();
    }

    public InventoryItemSnapshot fetchItem(String sku) {
        try {
            InventoryItemSnapshot item = restClient.get()
                .uri("/api/v1/inventory/items/{sku}", sku)
                .retrieve()
                .body(InventoryItemSnapshot.class);
            if (item == null) {
                throw new ItemNotFoundException(sku);
            }
            return item;
        } catch (HttpClientErrorException.NotFound ex) {
            throw new ItemNotFoundException(sku);
        } catch (RestClientException ex) {
            throw new InventoryUnavailableException("inventory-service call failed (possible Circuit Breaker open)", ex);
        }
    }
}
