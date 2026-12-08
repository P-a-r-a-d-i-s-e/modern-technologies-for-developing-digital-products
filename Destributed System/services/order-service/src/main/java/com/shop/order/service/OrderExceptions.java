package com.shop.order.service;

public final class OrderExceptions {

    private OrderExceptions() {
    }

    public static class ItemNotFoundException extends RuntimeException {
        public ItemNotFoundException(String sku) {
            super("Item not found in inventory: " + sku);
        }
    }

    public static class InventoryUnavailableException extends RuntimeException {
        public InventoryUnavailableException(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
