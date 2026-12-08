package com.shop.inventory.api;

import com.shop.inventory.api.InventoryDtos.ItemResponse;
import com.shop.inventory.api.InventoryDtos.UpsertItemRequest;
import com.shop.inventory.service.InventoryDomainService;
import jakarta.validation.Valid;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/inventory")
public class InventoryController {

    private final InventoryDomainService domainService;

    public InventoryController(InventoryDomainService domainService) {
        this.domainService = domainService;
    }

    @PostMapping("/items")
    public ResponseEntity<ItemResponse> upsertItem(@Valid @RequestBody UpsertItemRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(domainService.upsertItem(request));
    }

    @GetMapping("/items/{sku}")
    public ResponseEntity<ItemResponse> getItem(@PathVariable("sku") String sku) {
        return domainService.getItem(sku)
            .map(item -> ResponseEntity.ok()
                .header("X-Cache", item.cacheHit() ? "HIT" : "MISS")
                .body(item))
            .orElseGet(() -> ResponseEntity.notFound().build());
    }

    @GetMapping("/items")
    public List<ItemResponse> listItems() {
        return domainService.listItems();
    }

    @PostMapping("/admin/fault")
    public Map<String, Object> toggleFault(@RequestParam("enabled") boolean enabled) {
        domainService.setFaultMode(enabled);
        return Map.of("faultMode", domainService.isFaultMode());
    }
}
