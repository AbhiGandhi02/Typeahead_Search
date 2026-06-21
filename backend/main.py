import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import init_db
from cache import cache_ring
from batch_writer import batch_writer
from suggestion_service import get_suggestions, invalidate_prefixes
from metrics import metrics


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    batch_writer.set_invalidate_callback(invalidate_prefixes)
    asyncio.create_task(batch_writer.run_background())
    print("[Server] Started. DB initialised, batch writer running.")
    yield
    # Graceful shutdown: flush any pending searches
    await batch_writer.flush()
    print("[Server] Shutdown flush complete.")


app = FastAPI(title="Search Typeahead API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SearchRequest(BaseModel):
    query: str


@app.get("/suggest")
async def suggest(q: str = Query(default="")):
    """
    Return up to 10 prefix-matching suggestions sorted by recency-aware score.
    Checks the distributed cache first; falls back to SQLite on a miss.
    """
    start = time.perf_counter()
    suggestions, node_name, cache_hit = get_suggestions(q)
    latency_ms = (time.perf_counter() - start) * 1000
    metrics.record_latency(latency_ms)

    return {
        "suggestions": suggestions,
        "cache_hit": cache_hit,
        "cache_node": node_name,
        "latency_ms": round(latency_ms, 3),
    }


@app.post("/search")
async def search(req: SearchRequest):
    """
    Record a search submission.
    - Immediately invalidates cache prefixes so the next suggestion is fresh.
    - Writes to the batch buffer (not directly to DB) to reduce write pressure.
    """
    query = req.query.strip()
    if not query:
        return {"message": "Searched", "query": req.query}

    invalidate_prefixes(query)
    await batch_writer.add(query.lower())

    return {"message": "Searched", "query": query}


@app.get("/cache/debug")
async def cache_debug(prefix: str = Query(default="")):
    """Show which cache node owns a prefix key and whether it is currently a hit."""
    key = prefix.lower().strip()
    node_name, node = cache_ring.get_node(key)
    cached = node.get(key)

    return {
        "prefix": prefix,
        "cache_key": key,
        "cache_node": node_name,
        "cache_hit": cached is not None,
        "cached_suggestions_count": len(cached) if cached else 0,
        "node_stats": cache_ring.node_stats(),
    }


@app.get("/trending")
async def trending():
    """Return top 10 trending queries (recency-boosted), same logic as /suggest with empty prefix."""
    start = time.perf_counter()
    suggestions, node_name, cache_hit = get_suggestions("")
    latency_ms = (time.perf_counter() - start) * 1000

    return {
        "trending": suggestions,
        "cache_hit": cache_hit,
        "cache_node": node_name,
        "latency_ms": round(latency_ms, 3),
    }


@app.get("/metrics")
async def get_metrics():
    """Live performance snapshot: latency, cache hit rate, DB counters, batch stats."""
    return {
        **metrics.snapshot(),
        **batch_writer.stats(),
        "cache_node_sizes": cache_ring.node_stats(),
    }


@app.get("/health")
async def health():
    return {"status": "ok"}
