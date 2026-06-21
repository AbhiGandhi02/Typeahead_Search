import time

# Recency boost decays from (1 + WEIGHT) down to 1.0 over DECAY_WINDOW seconds.
# A query searched 1 minute ago on 10k count can outrank a 20k count query
# searched 2 hours ago; after DECAY_WINDOW passes they sort by raw count again.
RECENCY_WEIGHT = 0.5
DECAY_WINDOW_SECONDS = 3600  # 1 hour


def apply_recency_score(rows: list[dict]) -> list[dict]:
    """
    Augments each row with a `score` and `recency_boost` field.

    score = count * recency_boost
    recency_boost = 1.0 + RECENCY_WEIGHT * freshness_ratio
    freshness_ratio = max(0, 1 - age_seconds / DECAY_WINDOW)

    freshness_ratio is 1.0 for just-searched queries and 0.0 for queries
    older than DECAY_WINDOW — at which point score equals the raw count.
    """
    now = time.time()
    result = []
    for row in rows:
        last_searched_at = row.get("last_searched_at") or 0
        age = now - last_searched_at
        freshness = max(0.0, 1.0 - age / DECAY_WINDOW_SECONDS)
        boost = 1.0 + RECENCY_WEIGHT * freshness
        result.append({
            **row,
            "score": row["count"] * boost,
            "recency_boost": round(boost, 3),
        })
    return result
