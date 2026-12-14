from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total number of HTTP requests.",
    ["method", "path", "status"],
)

HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "path"],
)

ORDERS_CREATED = Counter("orders_created_total", "Orders successfully created.")
ORDERS_FAILED = Counter("orders_failed_total", "Orders that failed.", ["reason"])

CACHE_REQUESTS = Counter("cache_requests_total", "Cache lookups by result.", ["result"])
