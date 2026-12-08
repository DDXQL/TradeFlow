package dev.tradeflow;

import jakarta.servlet.http.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.web.bind.annotation.*;

import java.time.Duration;
import java.util.*;

@RestController
class Accounts {
    record Credentials(
            @Pattern(regexp = "[a-zA-Z0-9_]{3,48}") @NotNull String username,
            @Size(min = 8, max = 64) @Pattern(regexp = "[ -~]+") @NotNull String password) {}

    record Actor(long id, String role) {
        void admin() {
            if (!"ADMIN".equals(role)) throw new Fault(403, "ADMIN_REQUIRED");
        }
    }

    private final JdbcTemplate db;
    private final StringRedisTemplate redis;
    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder();
    private static final DefaultRedisScript<Long> LIMIT =
            new DefaultRedisScript<>(
                    "local n=redis.call('incr',KEYS[1]); if n==1 then"
                        + " redis.call('expire',KEYS[1],ARGV[1]) end; return n",
                    Long.class);

    Accounts(JdbcTemplate db, StringRedisTemplate redis) {
        this.db = db;
        this.redis = redis;
    }

    @Bean
    ApplicationRunner seedOperator(@Value("${ADMIN_PASSWORD}") String password) {
        return args ->
                db.update(
                        "INSERT INTO accounts(username,password_hash,role)"
                            + " VALUES('operator',?,'ADMIN') ON DUPLICATE KEY UPDATE id=id",
                        encoder.encode(password));
    }

    void throttle(String key, int max, int seconds) {
        Long count = redis.execute(LIMIT, List.of("limit:" + key), String.valueOf(seconds));
        if (count != null && count > max) throw new Fault(429, "RATE_LIMITED");
    }

    @PostMapping("/api/register")
    Map<String, String> register(@Valid @RequestBody Credentials input, HttpServletRequest req) {
        if (input.username.equals("operator")) throw new Fault(409, "NAME_TAKEN");
        throttle("signup:" + req.getRemoteAddr(), 30, 60);
        try {
            db.update(
                    "INSERT INTO accounts(username,password_hash,role) VALUES(?,?,'BUYER')",
                    input.username,
                    encoder.encode(input.password));
        } catch (org.springframework.dao.DuplicateKeyException duplicate) {
            throw new Fault(409, "NAME_TAKEN");
        }
        return Map.of("username", input.username);
    }

    @PostMapping("/api/login")
    Map<String, Object> login(@Valid @RequestBody Credentials input, HttpServletRequest req) {
        throttle("login:" + req.getRemoteAddr(), 80, 60);
        var rows =
                db.queryForList(
                        "SELECT id,password_hash,role FROM accounts WHERE username=?",
                        input.username);
        if (rows.isEmpty()
                || !encoder.matches(input.password, (String) rows.getFirst().get("password_hash")))
            throw new Fault(401, "BAD_CREDENTIALS");
        var row = rows.getFirst();
        String token = UUID.randomUUID().toString();
        redis.opsForValue()
                .set(
                        "session:" + token,
                        row.get("id") + ":" + row.get("role"),
                        Duration.ofHours(4));
        return Map.of("token", token, "role", row.get("role"), "username", input.username);
    }

    private String sessionKey(HttpServletRequest req) {
        String header = req.getHeader("Authorization");
        if (header == null || !header.startsWith("Bearer ") || header.length() != 43)
            throw new Fault(401, "LOGIN_REQUIRED");
        return "session:" + header.substring(7);
    }

    Actor actor(HttpServletRequest req) {
        String value = redis.opsForValue().get(sessionKey(req));
        if (value == null) throw new Fault(401, "LOGIN_REQUIRED");
        String[] parts = value.split(":");
        return new Actor(Long.parseLong(parts[0]), parts[1]);
    }

    @PostMapping("/api/logout")
    void logout(HttpServletRequest req) {
        redis.delete(sessionKey(req));
    }
}
