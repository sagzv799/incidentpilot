SERVICES = {
    "checkout-api": {
        "status": "degraded",
        "error_rate": 8.2,
        "latency_p95_ms": 1900,
        "cpu_percent": 82
    },
    "payment-api": {
        "status": "healthy",
        "error_rate": 0.2,
        "latency_p95_ms": 120,
        "cpu_percent": 31
    },
    "inventory-api": {
        "status": "healthy",
        "error_rate": 0.1,
        "latency_p95_ms": 95,
        "cpu_percent": 25
    }
}

LOGS = {
    "checkout-api": [
        "ERROR Database connection timeout",
        "ERROR Connection pool exhausted",
        "WARN Request latency above threshold"
    ],
    "payment-api": [
        "INFO Payment processed successfully"
    ],
    "inventory-api": [
        "INFO Inventory lookup successful"
    ]
}
