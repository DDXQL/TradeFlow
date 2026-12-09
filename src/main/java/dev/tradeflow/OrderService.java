package dev.tradeflow;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;

@Service
class OrderService {
    private final JdbcTemplate db;
    private final boolean baseline;

    OrderService(JdbcTemplate db, @Value("${ORDER_STRATEGY:conditional}") String strategy) {
        this.db = db;
        if (!Set.of("baseline", "conditional").contains(strategy))
            throw new IllegalArgumentException("ORDER_STRATEGY");
        baseline = strategy.equals("baseline");
    }

    static String next(String state, String action) {
        return switch (action) {
            case "pay" ->
                    switch (state) {
                        case "PENDING", "PAID" -> "PAID";
                        case "REFUNDED" -> "REFUNDED";
                        default -> throw new Fault(409, "ORDER_CLOSED");
                    };
            case "cancel" ->
                    switch (state) {
                        case "PENDING", "CANCELLED" -> "CANCELLED";
                        default -> throw new Fault(409, "CANNOT_CANCEL");
                    };
            case "refund" ->
                    switch (state) {
                        case "PAID", "REFUNDED" -> "REFUNDED";
                        default -> throw new Fault(409, "CANNOT_REFUND");
                    };
            default -> throw new Fault(404, "ACTION_MISSING");
        };
    }

    @Transactional
    public Map<String, Object> place(long buyer, String key, long product, int quantity) {
        String id = UUID.randomUUID().toString();
        db.update(
                """
                INSERT INTO orders(id,account_id,request_key,product_id,quantity,total_cents,state)
                VALUES(?,?,?,?,?,0,'PENDING') ON DUPLICATE KEY UPDATE id=orders.id
                """,
                id,
                buyer,
                key,
                product,
                quantity);
        var order =
                db.queryForMap(
                        "SELECT * FROM orders WHERE account_id=? AND request_key=?", buyer, key);
        if (!id.equals(order.get("id"))) {
            if (((Number) order.get("product_id")).longValue() != product
                    || ((Number) order.get("quantity")).intValue() != quantity)
                throw new Fault(409, "KEY_REUSED");
            return order;
        }
        if (baseline) {
            var stocks =
                    db.queryForList(
                            "SELECT stock FROM products WHERE id=? FOR UPDATE",
                            Integer.class,
                            product);
            if (stocks.isEmpty() || stocks.getFirst() < quantity)
                throw new Fault(409, "STOCK_UNAVAILABLE");
        }
        if (db.update(
                        "UPDATE products SET stock=stock-? WHERE id=? AND stock>=?",
                        quantity,
                        product,
                        quantity)
                == 0) throw new Fault(409, "STOCK_UNAVAILABLE");
        long total =
                db.queryForObject(
                                "SELECT price_cents FROM products WHERE id=?", Long.class, product)
                        * quantity;
        db.update("UPDATE orders SET total_cents=? WHERE id=?", total, id);
        order.put("total_cents", total);
        event(id, "PENDING");
        return order;
    }

    private void event(String id, String state) {
        db.update("INSERT INTO outbox(order_id,state) VALUES(?,?)", id, state);
    }

    @Transactional
    public Map<String, Object> transition(String id, Long buyer, String action, Long amount) {
        var rows = db.queryForList("SELECT * FROM orders WHERE id=? FOR UPDATE", id);
        if (rows.isEmpty()
                || (buyer != null
                        && buyer.longValue()
                                != ((Number) rows.getFirst().get("account_id")).longValue()))
            throw new Fault(404, "ORDER_MISSING");
        var order = rows.getFirst();
        if (amount != null && amount.longValue() != ((Number) order.get("total_cents")).longValue())
            throw new Fault(409, "AMOUNT_MISMATCH");
        String old = (String) order.get("state"), state = next(old, action);
        if (!old.equals(state)) {
            if (Set.of("CANCELLED", "REFUNDED").contains(state))
                db.update(
                        "UPDATE products SET stock=stock+? WHERE id=?",
                        order.get("quantity"),
                        order.get("product_id"));
            db.update("UPDATE orders SET state=? WHERE id=?", state, id);
            event(id, state);
            order.put("state", state);
        }
        return order;
    }
}
