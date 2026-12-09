package dev.tradeflow;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;

import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.time.Duration;
import java.util.*;

@RestController
class Catalog {
    record Item(
            @NotBlank @Size(max = 80) String name,
            @Min(1) @Max(100000000) long priceCents,
            @Min(0) @Max(1000000) int stock) {}

    record Price(@Min(1) @Max(100000000) long priceCents) {}

    private final JdbcTemplate db;
    private final Accounts accounts;
    private final StringRedisTemplate redis;

    Catalog(JdbcTemplate db, Accounts accounts, StringRedisTemplate redis) {
        this.db = db;
        this.accounts = accounts;
        this.redis = redis;
    }

    @GetMapping("/api/products")
    List<Map<String, Object>> list() {
        return db.queryForList(
                "SELECT id,name,price_cents,stock,revision FROM products ORDER BY id DESC LIMIT"
                    + " 200");
    }

    @GetMapping("/api/products/{id}")
    Map<String, Object> detail(@PathVariable long id) {
        var rows = db.queryForList("SELECT stock,revision FROM products WHERE id=?", id);
        if (rows.isEmpty()) throw new Fault(404, "PRODUCT_MISSING");
        var item = rows.getFirst();
        String key = "item:" + id + ":" + item.get("revision");
        String cached = redis.opsForValue().get(key);
        if (cached == null) {
            var fresh =
                    db.queryForMap(
                            "SELECT id,name,price_cents,stock,revision FROM products WHERE id=?",
                            id);
            key = "item:" + id + ":" + fresh.get("revision");
            redis.opsForValue()
                    .set(
                            key,
                            fresh.get("price_cents") + "|" + fresh.get("name"),
                            Duration.ofMinutes(2));
            return fresh;
        }
        int sep = cached.indexOf('|');
        item.put("id", id);
        item.put("name", cached.substring(sep + 1));
        item.put("price_cents", Long.parseLong(cached.substring(0, sep)));
        return item;
    }

    @PostMapping("/api/admin/products")
    Map<String, Object> create(@Valid @RequestBody Item input, HttpServletRequest req) {
        accounts.actor(req).admin();
        var keys = new org.springframework.jdbc.support.GeneratedKeyHolder();
        db.update(
                conn -> {
                    var ps =
                            conn.prepareStatement(
                                    "INSERT INTO products(name,price_cents,stock) VALUES(?,?,?)",
                                    java.sql.Statement.RETURN_GENERATED_KEYS);
                    ps.setString(1, input.name);
                    ps.setLong(2, input.priceCents);
                    ps.setInt(3, input.stock);
                    return ps;
                },
                keys);
        return Map.of("id", keys.getKey().longValue());
    }

    @PatchMapping("/api/admin/products/{id}")
    void price(@PathVariable long id, @Valid @RequestBody Price input, HttpServletRequest req) {
        accounts.actor(req).admin();
        if (db.update(
                        "UPDATE products SET price_cents=?, revision=revision+1 WHERE id=?",
                        input.priceCents,
                        id)
                == 0) throw new Fault(404, "PRODUCT_MISSING");
    }
}
