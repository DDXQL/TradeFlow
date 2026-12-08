package dev.tradeflow;

import jakarta.servlet.*;
import jakarta.servlet.http.*;

import org.slf4j.*;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.UUID;

@Component
class RequestLog extends OncePerRequestFilter {
    private static final Logger LOG = LoggerFactory.getLogger(RequestLog.class);
    private final Accounts accounts;

    RequestLog(Accounts accounts) {
        this.accounts = accounts;
    }

    protected void doFilterInternal(
            HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        if (req.getRequestURI().equals("/actuator/prometheus")) {
            try {
                accounts.actor(req).admin();
            } catch (Fault e) {
                res.sendError(e.status);
                return;
            }
        }
        String trace = UUID.randomUUID().toString();
        res.setHeader("X-Request-Id", trace);
        long start = System.nanoTime();
        try {
            chain.doFilter(req, res);
        } finally {
            if (req.getRequestURI().startsWith("/api/"))
                LOG.atInfo()
                        .addKeyValue("request_id", trace)
                        .addKeyValue("method", req.getMethod())
                        .addKeyValue("path", req.getRequestURI())
                        .addKeyValue("status", res.getStatus())
                        .addKeyValue("elapsed_us", (System.nanoTime() - start) / 1000)
                        .log("http_request");
        }
    }
}
