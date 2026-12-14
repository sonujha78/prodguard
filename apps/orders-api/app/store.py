from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id             TEXT PRIMARY KEY,
    item           TEXT NOT NULL,
    quantity       INTEGER NOT NULL,
    amount         DOUBLE PRECISION NOT NULL,
    transaction_id TEXT NOT NULL,
    status         TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

COLUMNS = "id, transaction_id, status, item, quantity, amount"


class MemoryStore:
    """Used when DATABASE_URL is not set (unit tests, docker compose)."""

    def __init__(self) -> None:
        self._orders: dict[str, dict] = {}

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def ready(self) -> bool:
        return True

    async def save(self, order: dict) -> None:
        self._orders[order["id"]] = order

    async def get(self, order_id: str) -> dict | None:
        return self._orders.get(order_id)

    async def list(self, limit: int = 100) -> list[dict]:
        return list(self._orders.values())[-limit:]


class PostgresStore:
    def __init__(self, dsn: str, max_size: int, timeout: float) -> None:
        self._pool = AsyncConnectionPool(
            dsn,
            min_size=1,
            max_size=max_size,
            timeout=timeout,
            open=False,
            kwargs={"row_factory": dict_row},
        )

    async def start(self) -> None:
        await self._pool.open(wait=True, timeout=30)
        async with self._pool.connection() as conn:
            # Advisory lock: two replicas starting together must not race on CREATE TABLE
            await conn.execute("SELECT pg_advisory_xact_lock(424242)")
            await conn.execute(SCHEMA)

    async def stop(self) -> None:
        await self._pool.close()

    async def ready(self) -> bool:
        try:
            async with self._pool.connection(timeout=2) as conn:
                await conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    async def save(self, order: dict) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO orders (id, item, quantity, amount, transaction_id, status) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    order["id"],
                    order["item"],
                    order["quantity"],
                    order["amount"],
                    order["transaction_id"],
                    order["status"],
                ),
            )

    async def get(self, order_id: str) -> dict | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(f"SELECT {COLUMNS} FROM orders WHERE id = %s", (order_id,))
            return await cur.fetchone()

    async def list(self, limit: int = 100) -> list[dict]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"SELECT {COLUMNS} FROM orders ORDER BY created_at DESC LIMIT %s", (limit,)
            )
            return await cur.fetchall()
