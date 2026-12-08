package dev.tradeflow;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@RestController
class TradeApi {
    record Purchase(@Min(1) long productId, @Min(1) @Max(1000) int quantity) {}

    record Callback(@NotNull @Positive Long amountCents) {}

    private final OrderService service;
    private final Accounts accounts;
    private final JdbcTemplate db;
    private final int orderRate;

    TradeApi(
            OrderService service,
            Accounts accounts,
            JdbcTemplate db,
            @Value("${ORDER_RATE:120}") int orderRate) {
        this.service = service;
        this.accounts = accounts;
        this.db = db;
        this.orderRate = orderRate;
    }

    @PostMapping("/api/orders")
    Map<String, Object> place(
            @Valid @RequestBody Purchase input,
            @RequestHeader("Idempotency-Key") String key,
            HttpServletRequest req) {
        var actor = accounts.actor(req);
        if (!key.matches("[a-zA-Z0-9_-]{1,96}")) throw new Fault(400, "INVALID_KEY");
        accounts.throttle("orders:" + actor.id(), orderRate, 1);
        return service.place(actor.id(), key, input.productId, input.quantity);
    }

    @PostMapping("/api/orders/{id}/{action:pay|cancel|refund}")
    Map<String, Object> action(
            @PathVariable String id, @PathVariable String action, HttpServletRequest req) {
        return service.transition(id, accounts.actor(req).id(), action, null);
    }

    @PostMapping("/api/admin/payments/{id}/callback")
    Map<String, Object> callback(
            @PathVariable String id, @Valid @RequestBody Callback body, HttpServletRequest req) {
        accounts.actor(req).admin();
        return service.transition(id, null, "pay", body.amountCents);
    }

    @GetMapping("/api/orders")
    List<Map<String, Object>> orders(HttpServletRequest req) {
        return db.queryForList(
                "SELECT * FROM orders WHERE account_id=? ORDER BY created_at DESC LIMIT 100",
                accounts.actor(req).id());
    }

    @GetMapping("/api/admin/desk")
    Map<String, Object> desk(HttpServletRequest req) {
        accounts.actor(req).admin();
        return Map.of(
                "orders",
                db.queryForList(
                        "SELECT id,account_id,product_id,quantity,total_cents,state,created_at FROM"
                            + " orders ORDER BY created_at DESC LIMIT 40"),
                "ordersTotal",
                count("SELECT COUNT(*) FROM orders"),
                "available",
                count("SELECT COALESCE(SUM(stock),0) FROM products"),
                "pendingEvents",
                count("SELECT COUNT(*) FROM outbox WHERE sent_at IS NULL"),
                "audited",
                count("SELECT COUNT(*) FROM audit_events"));
    }

    private long count(String sql) {
        return db.queryForObject(sql, Long.class);
    }
}
