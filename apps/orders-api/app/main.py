import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import payments
from app.cache import Cache
from app.config import Settings
from app.logging_config import setup_logging
from app.metrics import HTTP_DURATION, HTTP_REQUESTS, ORDERS_CREATED, ORDERS_FAILED
from app.store import MemoryStore, PostgresStore
from app.tracing import setup_tracing

settings = Settings.from_env()
setup_logging(settings.log_level)
log = logging.getLogger("orders-api")

state = {"started_at": None}
_LEAK: list[bytes] = []
PROBE_PATHS = {"/healthz", "/readyz", "/metrics"}

if settings.database_url:
    store = PostgresStore(settings.database_url, settings.db_pool_max, settings.db_pool_timeout_seconds)
else:
    store = MemoryStore()
cache = Cache(settings.redis_url, settings.cache_ttl_seconds)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.startup_fail:
        log.error("STARTUP_FAIL=true, refusing to start (simulated crash)")
        raise RuntimeError("simulated startup failure")
    await store.start()
    state["started_at"] = time.monotonic()
    log.info(
        "orders-api started",
        extra={"payments_url": settings.payments_url, "store": store.__class__.__name__},
    )
    yield
    log.info("orders-api shutting down")
    await cache.close()
    await store.stop()


app = FastAPI(title="orders-api", lifespan=lifespan)
setup_tracing(app, settings.service_name)


class OrderIn(BaseModel):
    item: str = Field(min_length=1)
    quantity: int = Field(ge=1)
    amount: float = Field(gt=0)


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        duration = time.perf_counter() - start
        HTTP_REQUESTS.labels(request.method, path, str(status)).inc()
        HTTP_DURATION.labels(request.method, path).observe(duration)
        if request.url.path not in PROBE_PATHS:
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": round(duration * 1000, 1),
                },
            )


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(response: Response):
    started = state["started_at"]
    warming_up = started is None or time.monotonic() - started < settings.ready_delay_seconds
    if warming_up or not await store.ready():
        response.status_code = 503
        return {"status": "not ready"}
    return {"status": "ready"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/orders", status_code=201)
async def create_order(order: OrderIn):
    order_id = str(uuid.uuid4())
    try:
        txn = await payments.charge(
            settings.payments_url, settings.payments_timeout_seconds, order_id, order.amount
        )
    except payments.PaymentError as exc:
        ORDERS_FAILED.labels("payment").inc()
        log.error("payment failed", extra={"order_id": order_id, "error": str(exc)})
        raise HTTPException(status_code=502, detail="payment failed") from exc

    record = {"id": order_id, "transaction_id": txn, "status": "confirmed", **order.model_dump()}
    try:
        await store.save(record)
    except Exception as exc:
        ORDERS_FAILED.labels("database").inc()
        log.error("database error", extra={"order_id": order_id, "error": exc.__class__.__name__})
        raise HTTPException(status_code=503, detail="database unavailable") from exc

    ORDERS_CREATED.inc()
    return record


@app.get("/orders")
async def list_orders():
    try:
        return await store.list()
    except Exception as exc:
        log.error("database error", extra={"error": exc.__class__.__name__})
        raise HTTPException(status_code=503, detail="database unavailable") from exc


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    cached = await cache.get(order_id)
    if cached:
        return cached
    try:
        record = await store.get(order_id)
    except Exception as exc:
        log.error("database error", extra={"error": exc.__class__.__name__})
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="order not found")
    await cache.set(order_id, record)
    return record


@app.post("/debug/leak")
async def debug_leak(mb: int = 50):
    """Allocates memory on purpose to simulate a leak (OOMKilled incident)."""
    if not settings.enable_debug_endpoints:
        raise HTTPException(status_code=404, detail="not found")
    _LEAK.append(b"x" * (mb * 1024 * 1024))
    log.warning("leaked memory", extra={"total_mb": len(_LEAK) * mb})
    return {"leaked_mb_total": len(_LEAK) * mb}
