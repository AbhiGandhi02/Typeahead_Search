import { useState, useEffect } from 'react'
import { fetchMetrics, MetricsResponse } from '../api'

export function MetricsPanel() {
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null)

  useEffect(() => {
    const load = () => fetchMetrics().then(setMetrics).catch(() => {})
    load()
    const interval = setInterval(load, 5000)
    return () => clearInterval(interval)
  }, [])

  if (!metrics) return null

  return (
    <section className="metrics-panel">
      <h3 className="metrics-title">Live Metrics</h3>
      <div className="metrics-grid">
        <div className="metric-card">
          <span className="metric-label">Cache Hit Rate</span>
          <span className="metric-value">{metrics.cache_hit_rate_pct}%</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">p95 Latency</span>
          <span className="metric-value">{metrics.p95_latency_ms} ms</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">DB Reads</span>
          <span className="metric-value">{metrics.db_reads}</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">DB Writes</span>
          <span className="metric-value">{metrics.db_writes}</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">Write Reduction</span>
          <span className="metric-value">{metrics.write_reduction_ratio}×</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">Buffer Size</span>
          <span className="metric-value">{metrics.buffer_size}</span>
        </div>
      </div>
      <div className="metrics-nodes">
        {Object.entries(metrics.cache_node_sizes).map(([node, size]) => (
          <span key={node} className="node-badge">
            {node}: {size} keys
          </span>
        ))}
      </div>
    </section>
  )
}
