import asyncio
from collections import defaultdict
from typing import Callable

from database import upsert_queries
from metrics import metrics

FLUSH_INTERVAL_SECONDS = 10
FLUSH_SIZE = 100  # also flush when buffer reaches this many unique queries


class BatchWriter:
    """
    Buffers search-count increments in memory and flushes to SQLite in batches.

    This decouples every search request from a synchronous DB write.
    100 searches for "iphone 15" in a 10-second window produce 1 DB write
    instead of 100, reducing write pressure by up to FLUSH_SIZE×.

    Failure trade-off: if the process crashes before a flush, the buffered
    counts are lost. Mitigation in production: append to a WAL file on each
    add() so the buffer survives restarts.
    """

    def __init__(self) -> None:
        self._buffer: dict[str, int] = defaultdict(int)
        self._lock = asyncio.Lock()
        self._total_searches = 0
        self._total_db_writes = 0
        self._invalidate_callback: Callable[[str], None] | None = None

    def set_invalidate_callback(self, fn: Callable[[str], None]) -> None:
        self._invalidate_callback = fn

    async def add(self, query: str) -> None:
        async with self._lock:
            self._buffer[query] += 1
            self._total_searches += 1
            should_flush = len(self._buffer) >= FLUSH_SIZE

        if should_flush:
            await self.flush()

    async def flush(self) -> None:
        async with self._lock:
            if not self._buffer:
                return
            batch = dict(self._buffer)
            self._buffer.clear()

        # One DB transaction for the entire batch
        upsert_queries(batch)
        self._total_db_writes += 1
        metrics.record_db_write()

        searches_flushed = sum(batch.values())
        print(
            f"[BatchWriter] Flushed {searches_flushed} searches "
            f"({len(batch)} unique queries) → 1 DB write "
            f"(ratio {searches_flushed}:1)"
        )

        if self._invalidate_callback:
            for query in batch:
                self._invalidate_callback(query)

    async def run_background(self) -> None:
        """Periodic flush task — runs for the lifetime of the server."""
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_SECONDS)
            await self.flush()

    def stats(self) -> dict:
        return {
            "buffer_size": len(self._buffer),
            "total_searches_buffered": self._total_searches,
            "total_batch_flushes": self._total_db_writes,
            "write_reduction_ratio": round(
                self._total_searches / max(self._total_db_writes, 1), 1
            ),
        }


batch_writer = BatchWriter()
