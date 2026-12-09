package dev.tradeflow;

import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class TradeFlow {
    public static void main(String[] args) {
        SpringApplication.run(TradeFlow.class, args);
    }
}
