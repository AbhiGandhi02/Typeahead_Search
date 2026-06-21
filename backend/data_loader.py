"""
Real dataset loader for the Search Typeahead assignment.

TWO data sources are combined:

1. Wikimedia Pageviews API  (real view counts)
   ─────────────────────────────────────────────
   Endpoint: https://wikimedia.org/api/rest_v1/metrics/pageviews/top/
             en.wikipedia.org/all-access/{year}/{month:02d}/all-days
   Returns the top-1000 most-viewed English Wikipedia articles per calendar
   month.  We pull 12 consecutive months to collect ~8 000–12 000 unique
   popular articles with their actual page-view counts (used directly as
   "search counts").  These are real topics people search: "United States",
   "World War II", "Albert Einstein", "Machine learning", etc.

2. Wikipedia Titles Dump  (long-tail, derived counts)
   ─────────────────────────────────────────────────
   URL: https://dumps.wikimedia.org/enwiki/latest/
        enwiki-latest-all-titles-in-ns0.gz
   License: Creative Commons Attribution-ShareAlike 4.0 International
   Supplements Phase 1 up to 100 000 total entries.  Counts are derived
   via a Zipf-like formula (explicitly permitted by the assignment brief).

Usage:
    python data_loader.py                # default: 100 000 entries
    python data_loader.py --count 120000
    python data_loader.py --verify       # print top-20 after loading
    python data_loader.py --offline      # skip downloads, use cached files
    python data_loader.py --force-download  # re-fetch even if cache exists
"""

import argparse
import gzip
import json
import os
import random
import sqlite3
import sys
import time
import urllib.request
import urllib.error

from database import DB_PATH

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

DATA_DIR        = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
RAW_DUMP_CACHE  = os.path.join(DATA_DIR, "wikipedia_titles_raw.gz")
PAGEVIEWS_CACHE = os.path.join(DATA_DIR, "pageviews_cache.json")

WIKIPEDIA_DUMP_URL = (
    "https://dumps.wikimedia.org/enwiki/latest/"
    "enwiki-latest-all-titles-in-ns0.gz"
)
PAGEVIEWS_API = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
    "en.wikipedia.org/all-access/{year}/{month:02d}/all-days"
)
HEADERS = {"User-Agent": "SearchTypeaheadAssignment/1.0 (academic project)"}


# ---------------------------------------------------------------------------
# Phase 1 — Wikimedia Pageviews API (real counts)
# ---------------------------------------------------------------------------

def _fetch_month(year: int, month: int) -> list[tuple[str, int]]:
    url = PAGEVIEWS_API.format(year=year, month=month)
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
        articles = data["items"][0]["articles"]
        results = []
        for a in articles:
            title = a["article"].replace("_", " ")
            views = int(a["views"])
            # Skip special pages, main page, numeric-only titles
            if (title.lower() in ("main page", "special:search") or
                    ":" in title or
                    title.replace(" ", "").isdigit()):
                continue
            results.append((title.lower(), views))
        return results
    except Exception as e:
        print(f"    Warning: could not fetch {year}/{month:02d}: {e}")
        return []


def fetch_pageviews(offline: bool = False, force: bool = False) -> dict[str, int]:
    """
    Return {query: view_count} for the most-viewed Wikipedia articles.
    Fetches 12 months; caches results to PAGEVIEWS_CACHE.
    """
    if not force and os.path.exists(PAGEVIEWS_CACHE):
        with open(PAGEVIEWS_CACHE, encoding="utf-8") as f:
            cached = json.load(f)
        print(f"  Loaded {len(cached):,} popular articles from cache")
        return cached

    if offline:
        print("  --offline: no pageviews cache found, skipping API phase")
        return {}

    print("  Fetching top-1000 Wikipedia articles for 12 months from Wikimedia API…")
    combined: dict[str, int] = {}
    # Use 2024 (full year of data available)
    for month in range(1, 13):
        entries = _fetch_month(2024, month)
        for title, views in entries:
            # Accumulate views across months for the same article
            combined[title] = combined.get(title, 0) + views
        print(f"    Fetched 2024/{month:02d}: {len(entries)} articles  "
              f"(unique so far: {len(combined):,})")
        time.sleep(0.3)   # be polite to the API

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PAGEVIEWS_CACHE, "w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False)
    print(f"  Cached {len(combined):,} articles -> {PAGEVIEWS_CACHE}")
    return combined


# ---------------------------------------------------------------------------
# Phase 2 — Wikipedia Titles Dump (long tail)
# ---------------------------------------------------------------------------

def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(downloaded / total_size * 100, 100)
        sys.stdout.write(f"\r    {pct:5.1f}%  ({downloaded/1_048_576:.1f} MB)")
        sys.stdout.flush()
    if total_size > 0 and downloaded >= total_size:
        print()


def download_dump(force: bool = False) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(RAW_DUMP_CACHE) and not force:
        mb = os.path.getsize(RAW_DUMP_CACHE) / 1_048_576
        print(f"  Using cached dump ({mb:.1f} MB): {RAW_DUMP_CACHE}")
        return RAW_DUMP_CACHE
    print(f"  Downloading Wikipedia titles dump…")
    urllib.request.urlretrieve(WIKIPEDIA_DUMP_URL, RAW_DUMP_CACHE, reporthook=_progress)
    return RAW_DUMP_CACHE


def _is_valid_supplement(title: str) -> bool:
    """Looser filter for long-tail titles from the dump."""
    if len(title) < 4 or len(title) > 60:
        return False
    if ":" in title:
        return False
    if title.endswith("(disambiguation)") or title.startswith("list of"):
        return False
    words = title.split()
    # Reject if first word is a 4-digit year
    if words and words[0].isdigit() and len(words[0]) == 4:
        return False
    # Reject very short words (acronyms, codes)
    if any(len(w) < 3 for w in words):
        return False
    # Require average word length >= 4
    avg_wl = sum(len(w) for w in words) / max(len(words), 1)
    if avg_wl < 4.0:
        return False
    if not any(c.isalpha() for c in title):
        return False
    # Limit digits
    digit_ratio = sum(c.isdigit() for c in title) / max(len(title), 1)
    if digit_ratio > 0.15:
        return False
    return True


def load_supplement_titles(
    path: str,
    exclude: set[str],
    needed: int,
    seed: int = 42,
) -> list[str]:
    """
    Read the dump and return up to `needed` titles that are NOT in `exclude`.
    Reads every 7th line (systematic sampling) to cover the full alphabet
    without reading the entire ~140 MB uncompressed file.
    """
    print(f"  Sampling dump for {needed:,} supplemental titles…")
    collected: list[str] = []
    MAX_READ = 7_000_000

    with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as fh:
        for i, raw_line in enumerate(fh):
            if i >= MAX_READ:
                break
            if i % 7 != 0:          # sample every 7th → ~1M candidates
                continue
            title = raw_line.strip().replace("_", " ").lower()
            if title not in exclude and _is_valid_supplement(title):
                collected.append(title)
            if len(collected) >= needed * 3:
                break

    random.seed(seed)
    random.shuffle(collected)
    result = collected[:needed]
    print(f"  Selected {len(result):,} supplemental titles")
    return result


# ---------------------------------------------------------------------------
# Count derivation for long-tail titles
# ---------------------------------------------------------------------------

def derive_counts(titles: list[str], base_max: int, seed: int = 42) -> list[tuple[str, int]]:
    """Zipf counts; base_max is the starting count (below the pageviews ceiling)."""
    random.seed(seed)
    N = max(len(titles), 1)
    result = []
    for rank, title in enumerate(titles, start=1):
        base  = base_max / (rank ** 0.8)
        noise = random.uniform(0.85, 1.15)
        count = max(1, int(base * noise))
        result.append((title, count))
    return result


# ---------------------------------------------------------------------------
# SQLite write
# ---------------------------------------------------------------------------

def load_into_db(queries: list[tuple[str, int]]) -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, isolation_level=None)
    conn.execute("BEGIN")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS queries (
            query            TEXT PRIMARY KEY,
            count            INTEGER NOT NULL DEFAULT 1,
            last_searched_at REAL    NOT NULL DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_count ON queries(count DESC)")
    conn.executemany(
        "INSERT OR REPLACE INTO queries (query, count, last_searched_at) VALUES (?, ?, 0)",
        queries,
    )
    conn.execute("COMMIT")
    conn.close()


# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------

def verify(top_n: int = 25) -> None:
    conn = sqlite3.connect(DB_PATH)
    total = conn.execute("SELECT COUNT(*) FROM queries").fetchone()[0]
    rows  = conn.execute(
        "SELECT query, count FROM queries ORDER BY count DESC LIMIT ?", (top_n,)
    ).fetchall()
    conn.close()
    print(f"\nTotal queries in DB: {total:,}")
    print(f"\nTop {top_n}:")
    for i, (q, c) in enumerate(rows, 1):
        print(f"  {i:3}. {q:<55} {c:>12,}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Load Wikipedia-sourced search queries into the typeahead DB"
    )
    parser.add_argument("--count",          type=int, default=100_000)
    parser.add_argument("--verify",         action="store_true")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--offline",        action="store_true")
    args = parser.parse_args()

    print("=" * 62)
    print("  Search Typeahead — Wikipedia Dataset Loader")
    print("=" * 62)
    t0 = time.time()

    # ── Phase 1: real counts from pageviews API ──────────────────────
    print("\n[1/4] Wikimedia Pageviews API (real view counts)…")
    pageviews = fetch_pageviews(offline=args.offline, force=args.force_download)

    # Sort by views descending → most popular first
    popular = sorted(pageviews.items(), key=lambda x: x[1], reverse=True)
    popular = popular[:args.count]        # cap at target

    popular_set  = {q for q, _ in popular}
    popular_max  = popular[0][1] if popular else 1_000_000
    print(f"  Phase 1: {len(popular):,} popular articles, "
          f"view range {popular[-1][1]:,} – {popular_max:,}")

    # ── Phase 2: supplement from dump ────────────────────────────────
    needed = max(0, args.count - len(popular))
    supplement: list[tuple[str, int]] = []
    if needed > 0:
        print(f"\n[2/4] Wikipedia Titles Dump (supplemental {needed:,} entries)…")
        if args.offline and not os.path.exists(RAW_DUMP_CACHE):
            print("  --offline: dump not cached, skipping supplement")
        else:
            if not args.offline:
                dump_path = download_dump(force=args.force_download)
            else:
                dump_path = RAW_DUMP_CACHE
            sup_titles = load_supplement_titles(dump_path, popular_set, needed)
            # Supplement counts must be below the lowest pageviews count
            ceiling    = popular[-1][1] if popular else 5_000
            supplement = derive_counts(sup_titles, base_max=int(ceiling * 0.9))
    else:
        print("\n[2/4] No supplemental titles needed (pageviews already hit target).")

    # ── Phase 3: merge & write ────────────────────────────────────────
    print(f"\n[3/4] Merging and writing {args.count:,} entries to DB…")
    all_queries: list[tuple[str, int]] = list(popular) + supplement
    all_queries = all_queries[: args.count]
    load_into_db(all_queries)
    print(f"  Wrote {len(all_queries):,} rows -> {DB_PATH}")

    elapsed = time.time() - t0
    counts  = [c for _, c in all_queries]
    print(f"\n[4/4] Done in {elapsed:.1f}s  ·  "
          f"count range {min(counts):,} – {max(counts):,}")

    if args.verify:
        verify()

    print("\nStart the server with:")
    print("  uvicorn main:app --reload --port 8000")
