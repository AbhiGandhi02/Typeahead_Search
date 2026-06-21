from cache import cache_ring
from database import search_prefix
from trending_service import apply_recency_score
from metrics import metrics


def get_suggestions(prefix: str, limit: int = 10) -> tuple[list[dict], str, bool]:
    """
    Returns (suggestions, cache_node_name, was_cache_hit).

    Flow:
      1. Normalise prefix to lowercase.
      2. Look up in the cache ring — O(log(virtual_nodes)) via bisect.
      3. Cache hit  → return immediately (no DB access).
      4. Cache miss → query SQLite, apply recency scoring, sort, take top-N.
      5. Write result back to the owning cache node for future hits.
    """
    key = prefix.lower().strip()

    node_name, cached_data, is_hit = cache_ring.get(key)

    if is_hit:
        metrics.record_cache_hit()
        return cached_data, node_name, True

    metrics.record_cache_miss()
    metrics.record_db_read()

    # Fetch a larger candidate set from DB so recency re-sorting is meaningful
    candidate_limit = max(limit * 10, 100)
    rows = search_prefix(key, limit=candidate_limit)

    # Score and sort by recency-aware score
    scored = apply_recency_score(rows)
    scored.sort(key=lambda r: r["score"], reverse=True)
    top = scored[:limit]

    result = [
        {
            "query": r["query"],
            "count": r["count"],
            "score": round(r["score"], 2),
            "recency_boost": r["recency_boost"],
        }
        for r in top
    ]

    # Populate cache so the next request for this prefix is a hit
    cache_ring.set(key, result)

    return result, node_name, False


def invalidate_prefixes(query: str) -> None:
    """
    Delete cache entries for every prefix of the query plus the empty-prefix
    (trending) key. Called immediately on search submission so the next
    suggestion request reflects the new count without waiting for TTL expiry.
    """
    q = query.lower().strip()
    for length in range(1, len(q) + 1):
        cache_ring.delete(q[:length])
    cache_ring.delete("")  # empty-prefix = trending
