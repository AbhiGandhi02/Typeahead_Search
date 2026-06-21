export interface Suggestion {
  query: string
  count: number
  score: number
  recency_boost: number
}

export interface SuggestResponse {
  suggestions: Suggestion[]
  cache_hit: boolean
  cache_node: string
  latency_ms: number
}

export interface SearchResponse {
  message: string
  query: string
}

export interface CacheDebugResponse {
  prefix: string
  cache_key: string
  cache_node: string
  cache_hit: boolean
  cached_suggestions_count: number
  node_stats: Record<string, number>
}

export interface MetricsResponse {
  cache_hits: number
  cache_misses: number
  cache_hit_rate_pct: number
  db_reads: number
  db_writes: number
  p95_latency_ms: number
  buffer_size: number
  total_searches_buffered: number
  total_batch_flushes: number
  write_reduction_ratio: number
  cache_node_sizes: Record<string, number>
}

export async function fetchSuggestions(prefix: string): Promise<SuggestResponse> {
  const res = await fetch(`/suggest?q=${encodeURIComponent(prefix)}`)
  if (!res.ok) throw new Error('Failed to fetch suggestions')
  return res.json()
}

export async function submitSearch(query: string): Promise<SearchResponse> {
  const res = await fetch('/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query }),
  })
  if (!res.ok) throw new Error('Failed to submit search')
  return res.json()
}

export async function fetchMetrics(): Promise<MetricsResponse> {
  const res = await fetch('/metrics')
  if (!res.ok) throw new Error('Failed to fetch metrics')
  return res.json()
}
