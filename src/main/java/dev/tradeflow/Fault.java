package dev.tradeflow;

import org.springframework.http.*;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

class Fault extends RuntimeException {
    final int status;

    Fault(int status, String code) {
        super(code);
        this.status = status;
    }
}

@RestControllerAdvice
class Errors {
    @ExceptionHandler(Fault.class)
    ResponseEntity<?> business(Fault e) {
        return ResponseEntity.status(e.status).body(Map.of("error", e.getMessage()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    Map<String, String> invalid() {
        return Map.of("error", "INVALID_INPUT");
    }
}
