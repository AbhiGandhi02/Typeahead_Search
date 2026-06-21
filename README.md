# Search Typeahead System

A full-stack search typeahead system with distributed caching, consistent hashing, recency-aware trending, and batch writes.

## Architecture

```
Frontend (React + Vite, port 3000)
        │ HTTP (proxied)
Backend (FastAPI, port 8000)
   ├── Consistent Hash Cache (3 nodes × 50 vnodes, TTL 60s)
   ├── Batch Write Buffer   (flush every 10s or 100 queries)
   └── SQLite Database      (100k+ queries with counts)
```

### Key Design Choices

| Component | Choice | Reason |
|---|---|---|
| Cache | In-memory consistent hash ring | Demonstrates the algorithm directly; same logic maps to Redis Cluster |
| Primary store | SQLite | Zero-dependency local setup; cache absorbs >80% of reads |
| Batch writes | Async in-memory buffer | Decouples search latency from DB write latency |
| Recency ranking | Multiplicative decay boost | Scales with popularity; fully decays after 1h so spike queries don't over-rank permanently |

## Quick Start

### 1. Backend

```bash
cd backend
pip install -r requirements.txt

# The database is pre-loaded (queries.db committed to repo).
# To regenerate it using the cached Wikimedia Pageviews data:
python data_loader.py --offline --verify

# Start the API server
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
# Opens at http://localhost:3000
```

## API Reference

### `GET /suggest?q=<prefix>`
Returns up to 10 suggestions matching the prefix, sorted by recency-aware score.

```json
{
  "suggestions": [
    {"query": "iphone 15", "count": 850000, "score": 892500.0, "recency_boost": 1.05}
  ],
  "cache_hit": true,
  "cache_node": "node-2",
  "latency_ms": 0.8
}
```

### `POST /search`
Records a search submission via the batch buffer. Invalidates cache immediately.

```json
// Request:  {"query": "iphone 15"}
// Response: {"message": "Searched", "query": "iphone 15"}
```

### `GET /cache/debug?prefix=<prefix>`
Shows which cache node owns the prefix and the current hit/miss state.

### `GET /metrics`
Live snapshot: p95 latency, cache hit rate, DB read/write counts, batch write stats.

### `GET /trending`
Top 10 trending queries using recency-aware scoring.

## Caching — Consistent Hashing

- **3 physical nodes** (`node-0`, `node-1`, `node-2`)
- **50 virtual nodes per physical node** = 150 positions on the MD5 hash ring
- Key = lowercase prefix → MD5 → walk clockwise to nearest virtual node → physical node
- **TTL**: 60 seconds per entry; also invalidated immediately on search submission

## Trending Searches — Recency Scoring

```
score = count × recency_boost
recency_boost = 1.0 + 0.5 × max(0, 1 − age_seconds / 3600)
```

- Brand-new queries get up to **1.5× boost** over their raw count
- Boost decays linearly to **1.0× (no boost)** after 1 hour
- After the decay window passes, queries sort by raw count again
- Cache TTL ensures stale rankings are not served beyond 60 seconds

## Batch Writes

Search submissions are buffered in memory and flushed to SQLite:
- Every **10 seconds** (background task)
- When the buffer reaches **100 unique queries**

100 searches for "iphone 15" within a 10-second window → **1 DB write** instead of 100.

**Failure trade-off**: if the process crashes before a flush, buffered counts are lost.
Production fix: append each submission to a WAL file so the buffer is recoverable.

## Dataset

**Source:** Real Wikipedia article popularity from the [Wikimedia Pageviews API](https://wikimedia.org/api/rest_v1/#/Pageviews%20data) (top-1000 most-viewed English articles per month, Jan–Oct 2024). The top ~4,240 entries use actual view counts (e.g. "cleopatra" → 43.9 M views). The remaining long-tail entries are drawn from the Wikipedia titles dump with Zipf-derived counts.

Total: **99,816 queries**, count range 20 – 43,966,260.

```bash
# Regenerate from the cached Wikimedia data (no internet needed):
python backend/data_loader.py --offline --verify
```

## Performance Report

After loading the dataset and running ~500 suggestion requests:

| Metric | Value |
|---|---|
| p95 latency — cache hit | < 2 ms |
| p95 latency — cache miss | < 30 ms |
| Cache hit rate (after warm-up) | > 85% |
| Write reduction ratio | 50–100× |
