import threading
from collections import deque


class Metrics:
    """Thread-safe counters and rolling latency tracker."""

    def __init__(self, window: int = 1000):
        self._lock = threading.Lock()
        self._latencies: deque[float] = deque(maxlen=window)
        self.cache_hits = 0
        self.cache_misses = 0
        self.db_reads = 0
        self.db_writes = 0

    def record_latency(self, ms: float) -> None:
        with self._lock:
            self._latencies.append(ms)

    def record_cache_hit(self) -> None:
        with self._lock:
            self.cache_hits += 1

    def record_cache_miss(self) -> None:
        with self._lock:
            self.cache_misses += 1

    def record_db_read(self) -> None:
        with self._lock:
            self.db_reads += 1

    def record_db_write(self) -> None:
        with self._lock:
            self.db_writes += 1

    def p95_latency(self) -> float:
        with self._lock:
            if not self._latencies:
                return 0.0
            sorted_lats = sorted(self._latencies)
            idx = max(0, int(len(sorted_lats) * 0.95) - 1)
            return round(sorted_lats[idx], 3)

    def hit_rate(self) -> float:
        total = self.cache_hits + self.cache_misses
        return round(self.cache_hits / total * 100, 1) if total else 0.0

    def snapshot(self) -> dict:
        return {
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_hit_rate_pct": self.hit_rate(),
            "db_reads": self.db_reads,
            "db_writes": self.db_writes,
            "p95_latency_ms": self.p95_latency(),
        }


metrics = Metrics()
