import os
from dataclasses import dataclass


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    service_name: str
    payments_url: str
    payments_timeout_seconds: float
    startup_fail: bool
    ready_delay_seconds: float
    enable_debug_endpoints: bool
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            service_name=os.getenv("SERVICE_NAME", "orders-api"),
            payments_url=os.getenv("PAYMENTS_URL", "http://payments-svc:8081"),
            payments_timeout_seconds=float(os.getenv("PAYMENTS_TIMEOUT_SECONDS", "2")),
            # Incident simulation: crash at startup (CrashLoopBackOff)
            startup_fail=_bool("STARTUP_FAIL"),
            # Incident simulation: slow startup (readiness probe failures)
            ready_delay_seconds=float(os.getenv("READY_DELAY_SECONDS", "0")),
            # Incident simulation: memory leak endpoint (OOMKilled)
            enable_debug_endpoints=_bool("ENABLE_DEBUG_ENDPOINTS"),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )
