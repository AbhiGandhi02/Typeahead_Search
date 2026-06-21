import os
import sqlite3
import time
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "queries.db")

# Persistent read connection — opened once and reused across requests.
# Safe because FastAPI's async handlers run in a single-threaded event loop.
_read_conn: sqlite3.Connection | None = None


def _get_read_conn() -> sqlite3.Connection:
    global _read_conn
    if _read_conn is None:
        _read_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _read_conn.row_factory = sqlite3.Row
        _read_conn.execute("PRAGMA journal_mode=WAL")
        _read_conn.execute("PRAGMA synchronous=NORMAL")
        _read_conn.execute("PRAGMA cache_size=-32000")  # 32 MB page cache
        _read_conn.execute("PRAGMA temp_store=MEMORY")
    return _read_conn


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-32000")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS queries (
                query            TEXT PRIMARY KEY,
                count            INTEGER NOT NULL DEFAULT 1,
                last_searched_at REAL    NOT NULL DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_count ON queries(count DESC)")
        # Prefix index — SQLite uses this for LIKE 'x%' queries, turning
        # full table scans into O(log n) b-tree lookups.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_query_prefix ON queries(query)")
        conn.commit()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def search_prefix(prefix: str, limit: int = 100) -> list[dict]:
    """Return rows whose query starts with prefix, ordered by count desc.
    Empty prefix returns overall top rows (used for trending)."""
    conn = _get_read_conn()
    if not prefix:
        rows = conn.execute(
            "SELECT query, count, last_searched_at FROM queries ORDER BY count DESC LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT query, count, last_searched_at FROM queries "
            "WHERE query LIKE ? ORDER BY count DESC LIMIT ?",
            (prefix + "%", limit),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_queries(updates: dict[str, int]) -> None:
    """Increment counts for multiple queries in a single transaction (batch write)."""
    if not updates:
        return
    now = time.time()
    # isolation_level=None = autocommit; we manage the transaction manually with
    # explicit BEGIN/COMMIT so there's no implicit rollback on connection close.
    conn = sqlite3.connect(DB_PATH, isolation_level=None, check_same_thread=False)
    try:
        conn.execute("BEGIN")
        for query, inc in updates.items():
            conn.execute(
                """
                INSERT INTO queries (query, count, last_searched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(query) DO UPDATE SET
                    count            = count + excluded.count,
                    last_searched_at = excluded.last_searched_at
                """,
                (query, inc, now),
            )
        conn.execute("COMMIT")
    except Exception as e:
        conn.execute("ROLLBACK")
        print(f"[DB] upsert FAILED: {e}")
        raise
    finally:
        conn.close()
