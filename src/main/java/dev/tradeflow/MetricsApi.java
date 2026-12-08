package dev.tradeflow;

import io.micrometer.prometheusmetrics.PrometheusMeterRegistry;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class MetricsApi {
    private final Accounts accounts;
    private final PrometheusMeterRegistry registry;

    MetricsApi(Accounts accounts, PrometheusMeterRegistry registry) {
        this.accounts = accounts;
        this.registry = registry;
    }

    @GetMapping(value = "/actuator/prometheus", produces = "text/plain;version=0.0.4;charset=UTF-8")
    String scrape(HttpServletRequest request) {
        accounts.actor(request).admin();
        return registry.scrape();
    }
}
