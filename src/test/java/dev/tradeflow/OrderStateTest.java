package dev.tradeflow;

import static org.junit.jupiter.api.Assertions.*;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class OrderStateTest {
    @ParameterizedTest
    @CsvSource({
        "PENDING,pay,PAID", "PENDING,cancel,CANCELLED", "PENDING,refund,ERROR",
        "PAID,pay,PAID", "PAID,cancel,ERROR", "PAID,refund,REFUNDED",
        "CANCELLED,pay,ERROR", "CANCELLED,cancel,CANCELLED", "CANCELLED,refund,ERROR",
        "REFUNDED,pay,REFUNDED", "REFUNDED,cancel,ERROR", "REFUNDED,refund,REFUNDED"
    })
    void transitionMatrix(String old, String action, String expected) {
        if (expected.equals("ERROR"))
            assertEquals(
                    409, assertThrows(Fault.class, () -> OrderService.next(old, action)).status);
        else assertEquals(expected, OrderService.next(old, action));
    }
}
