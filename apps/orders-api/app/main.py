import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import payments
from app.config import Settings
from app.logging_config import setup_logging
from app.metrics import HTTP_DURATION, HTTP_REQUESTS, ORDERS_CREATED, ORDERS_FAILED
from app.tracing import setup_tracing

settings = Settings.from_env()
setup_logging(settings.log_level)
log = logging.getLogger("orders-api")

state = {"started_at": None}
ORDERS: dict[str, dict] = {}  # In-memory for now; replaced by PostgreSQL in Phase 5
_LEAK: list[bytes] = []
PROBE_PATHS = {"/healthz", "/readyz", "/metrics"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.startup_fail:
        log.error("STARTUP_FAIL=true, refusing to start (simulated crash)")
        raise RuntimeError("simulated startup failure")
    state["started_at"] = time.monotonic()
    log.info("orders-api started", extra={"payments_url": settings.payments_url})
    yield
    log.info("orders-api shutting down")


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
    if started is None or time.monotonic() - started < settings.ready_delay_seconds:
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
    ORDERS[order_id] = record
    ORDERS_CREATED.inc()
    return record


@app.get("/orders")
async def list_orders():
    return list(ORDERS.values())


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    if order_id not in ORDERS:
        raise HTTPException(status_code=404, detail="order not found")
    return ORDERS[order_id]


@app.post("/debug/leak")
async def debug_leak(mb: int = 50):
    """Allocates memory on purpose to simulate a leak (OOMKilled incident)."""
    if not settings.enable_debug_endpoints:
        raise HTTPException(status_code=404, detail="not found")
    _LEAK.append(b"x" * (mb * 1024 * 1024))
    log.warning("leaked memory", extra={"total_mb": len(_LEAK) * mb})
    return {"leaked_mb_total": len(_LEAK) * mb}
