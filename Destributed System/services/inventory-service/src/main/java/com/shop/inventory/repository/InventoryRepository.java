package com.shop.inventory.repository;

import com.shop.inventory.domain.InventoryItem;
import java.time.Instant;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface InventoryRepository extends JpaRepository<InventoryItem, String> {

    @Modifying
    @Query("""
        UPDATE InventoryItem i
        SET i.availableQty = i.availableQty - :qty,
            i.updatedAt = :now
        WHERE i.sku = :sku AND i.availableQty >= :qty
        """)
    int reserveStock(@Param("sku") String sku, @Param("qty") int qty, @Param("now") Instant now);
}
