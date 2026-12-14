import asyncio

from app.store import MemoryStore


def test_memory_store_roundtrip():
    async def run():
        s = MemoryStore()
        await s.save({"id": "1", "item": "book"})
        assert (await s.get("1"))["item"] == "book"
        assert await s.get("missing") is None
        assert len(await s.list()) == 1

    asyncio.run(run())
