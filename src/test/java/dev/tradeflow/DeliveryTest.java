package dev.tradeflow;

import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.jdbc.core.JdbcTemplate;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class DeliveryTest {
    private final JdbcTemplate db = mock(JdbcTemplate.class);
    private final SimpleMeterRegistry metrics = new SimpleMeterRegistry();
    private final Delivery delivery = new Delivery(db, null, null, null, metrics, 900);

    private void consume(String value) {
        delivery.consume(new ConsumerRecord<>(Delivery.TOPIC, 0, 1, "order", value));
    }

    @ParameterizedTest
    @NullSource
    @ValueSource(strings = {"", "bad", "0", "-1", "9223372036854775808"})
    void invalidReferenceIsCountedWithoutWritingAnAudit(String value) {
        consume(value);
        assertEquals(1, metrics.get("tradeflow.consumer.invalid").counter().count());
        verifyNoInteractions(db);
    }

    @Test
    void databaseFailurePropagatesForContainerRetry() {
        when(db.update(anyString(), eq(1L))).thenThrow(new DataAccessResourceFailureException("offline"));
        assertThrows(DataAccessResourceFailureException.class, () -> consume("1"));
        assertNull(metrics.find("tradeflow.consumer.deliveries").counter());
    }
}
