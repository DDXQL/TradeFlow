package dev.tradeflow;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@RestController
class StockReceipts {
    record Receipt(@Min(1) @Max(1000000) int quantity) {}

    private final Accounts accounts;
    private final JdbcTemplate db;

    StockReceipts(Accounts accounts, JdbcTemplate db) {
        this.accounts = accounts;
        this.db = db;
    }

    @Transactional
    @PostMapping("/api/admin/products/{sku}/receipts")
    Map<String, Object> receive(
            @PathVariable long sku,
            @RequestHeader("Idempotency-Key") String key,
            @Valid @RequestBody Receipt input,
            HttpServletRequest request) {
        var actor = accounts.actor(request);
        actor.admin();
        if (!key.matches("[a-zA-Z0-9_-]{1,96}")) throw new Fault(400, "INVALID_KEY");
        String id = UUID.randomUUID().toString();
        db.update(
                """
                INSERT INTO stock_receipts(id,operator_id,request_key,product_id,quantity) VALUES(?,?,?,?,?)
                ON DUPLICATE KEY UPDATE id=stock_receipts.id
                """,
                id,
                actor.id(),
                key,
                sku,
                input.quantity);
        var receipt =
                db.queryForMap(
                        "SELECT * FROM stock_receipts WHERE operator_id=? AND request_key=?",
                        actor.id(),
                        key);
        if (((Number) receipt.get("product_id")).longValue() != sku
                || ((Number) receipt.get("quantity")).intValue() != input.quantity)
            throw new Fault(409, "KEY_REUSED");
        if (id.equals(receipt.get("id"))) {
            // Reserve headroom for every unit that a later cancellation/refund can release.
            var stock =
                    db.queryForList(
                            "SELECT stock FROM products WHERE id=? FOR UPDATE", Long.class, sku);
            if (stock.isEmpty()) throw new Fault(404, "PRODUCT_MISSING");
            long held =
                    db.queryForObject(
                            "SELECT COALESCE(SUM(quantity),0) FROM orders WHERE product_id=? AND"
                                + " state IN ('PENDING','PAID')",
                            Long.class,
                            sku);
            if (stock.getFirst() + held + input.quantity > Integer.MAX_VALUE)
                throw new Fault(409, "STOCK_CAPACITY");
            db.update("UPDATE products SET stock=stock+? WHERE id=?", input.quantity, sku);
        }
        return receipt;
    }
}
