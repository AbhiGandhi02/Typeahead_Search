import { useState, useEffect } from 'react'
import { fetchSuggestions, Suggestion } from '../api'

export function TrendingSection() {
  const [trending, setTrending] = useState<Suggestion[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetchSuggestions('')
      .then((data) => setTrending(data.suggestions))
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [])

  return (
    <section className="trending-section">
      <h2 className="trending-title">Trending Searches</h2>
      {loading && <p className="trending-loading">Loading...</p>}
      {error && <p className="trending-error">Could not load trending data</p>}
      {!loading && !error && (
        <ol className="trending-list">
          {trending.map((s) => (
            <li key={s.query} className="trending-item">
              <span className="trending-query">{s.query}</span>
              <span className="trending-count">{s.count.toLocaleString()} searches</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
