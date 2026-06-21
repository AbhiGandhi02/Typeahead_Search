interface Props {
  cacheHit: boolean | null
  cacheNode: string
  latencyMs: number
}

export function CacheDebugBar({ cacheHit, cacheNode, latencyMs }: Props) {
  if (cacheHit === null) return null

  return (
    <div className={`cache-debug-bar ${cacheHit ? 'hit' : 'miss'}`}>
      <span className="debug-pill">
        Cache: <strong>{cacheHit ? 'HIT' : 'MISS'}</strong>
      </span>
      <span className="debug-pill">
        Node: <strong>{cacheNode}</strong>
      </span>
      <span className="debug-pill">
        Latency: <strong>{latencyMs.toFixed(1)} ms</strong>
      </span>
    </div>
  )
}
