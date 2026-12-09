package dev.tradeflow;

import io.micrometer.core.instrument.MeterRegistry;

import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.config.TopicBuilder;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;

@Component
class Delivery {
    static final String TOPIC = "tradeflow.order-events.v1";
    private static final DefaultRedisScript<Long> UNLOCK =
            new DefaultRedisScript<>(
                    "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1])"
                        + " end return 0",
                    Long.class);
    private final JdbcTemplate db;
    private final StringRedisTemplate redis;
    private final KafkaTemplate<String, String> kafka;
    private final OrderService orders;
    private final MeterRegistry metrics;
    private final int reservationSeconds;

    Delivery(
            JdbcTemplate db,
            StringRedisTemplate redis,
            KafkaTemplate<String, String> kafka,
            OrderService orders,
            MeterRegistry metrics,
            @Value("${RESERVATION_SECONDS:900}") int seconds) {
        this.db = db;
        this.redis = redis;
        this.kafka = kafka;
        this.orders = orders;
        this.metrics = metrics;
        reservationSeconds = seconds;
    }

    @Bean
    NewTopic orderEvents() {
        return TopicBuilder.name(TOPIC).partitions(3).replicas(1).build();
    }

    @Scheduled(fixedDelay = 200)
    void relay() throws Exception {
        String owner = UUID.randomUUID().toString();
        if (!Boolean.TRUE.equals(
                redis.opsForValue().setIfAbsent("lease:outbox", owner, Duration.ofSeconds(20))))
            return;
        try {
            var batch =
                    db.queryForList(
                            "SELECT id,order_id FROM outbox WHERE sent_at IS NULL ORDER BY id LIMIT"
                                + " 100");
            if (batch.isEmpty()) return;
            var sends =
                    batch.stream()
                            .map(
                                    e ->
                                            kafka.send(
                                                    TOPIC,
                                                    e.get("order_id").toString(),
                                                    e.get("id").toString()))
                            .toArray(CompletableFuture[]::new);
            CompletableFuture.allOf(sends).get(12, TimeUnit.SECONDS);
            db.batchUpdate(
                    "UPDATE outbox SET sent_at=CURRENT_TIMESTAMP(6) WHERE id=? AND sent_at IS NULL",
                    batch.stream().map(e -> new Object[] {e.get("id")}).toList());
            metrics.counter("tradeflow.relay.acknowledged").increment(batch.size());
        } catch (Exception e) {
            metrics.counter("tradeflow.relay.failures").increment();
            throw e;
        } finally {
            redis.execute(UNLOCK, List.of("lease:outbox"), owner);
        }
    }

    @KafkaListener(topics = TOPIC)
    void consume(ConsumerRecord<String, String> record) {
        long id;
        try {
            id = Long.parseLong(record.value());
            if (id <= 0) throw new NumberFormatException();
        } catch (NumberFormatException invalidId) {
            // A bad reference can never become a valid outbox ID on redelivery.
            metrics.counter("tradeflow.consumer.invalid").increment();
            org.slf4j.LoggerFactory.getLogger(Delivery.class)
                    .warn("Invalid event ID at partition {} offset {}", record.partition(), record.offset());
            return;
        }
        // Kafka carries the durable event ID. Only committed outbox rows can create audit entries.
        db.update(
                """
                INSERT INTO audit_events(event_id,order_id,state)
                SELECT id,order_id,state FROM outbox WHERE id=?
                ON DUPLICATE KEY UPDATE event_id=audit_events.event_id
                """,
                id);
        metrics.counter("tradeflow.consumer.deliveries").increment();
    }

    @Bean
    org.springframework.kafka.listener.DefaultErrorHandler retryConsumer() {
        return new org.springframework.kafka.listener.DefaultErrorHandler(
                new org.springframework.util.backoff.FixedBackOff(1000, Long.MAX_VALUE));
    }

    @Scheduled(fixedDelay = 2000)
    void expireOrders() {
        var ids =
                db.queryForList(
                        "SELECT id FROM orders WHERE state='PENDING' AND"
                            + " created_at<TIMESTAMPADD(SECOND,-?,CURRENT_TIMESTAMP(6)) ORDER BY"
                            + " created_at LIMIT 100",
                        String.class,
                        reservationSeconds);
        for (String id : ids) {
            try {
                orders.transition(id, null, "cancel", null);
            } catch (Fault race) {
                if (race.status != 409) throw race;
            }
        }
    }
}
