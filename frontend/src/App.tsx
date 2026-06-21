import { useState, useCallback } from 'react'
import { SearchBox } from './components/SearchBox'
import { TrendingSection } from './components/TrendingSection'
import { CacheDebugBar } from './components/CacheDebugBar'
import { MetricsPanel } from './components/MetricsPanel'

interface SearchResult {
  query: string
  message: string
}

interface CacheInfo {
  hit: boolean
  node: string
  latency: number
}

function App() {
  const [searchResult, setSearchResult] = useState<SearchResult | null>(null)
  const [cacheInfo, setCacheInfo] = useState<CacheInfo | null>(null)

  const handleSearch = useCallback((query: string, message: string) => {
    setSearchResult({ query, message })
  }, [])

  const handleCacheUpdate = useCallback((hit: boolean, node: string, latency: number) => {
    setCacheInfo({ hit, node, latency })
  }, [])

  return (
    <div className="app">
      <header className="app-header">
        <h1>Search Typeahead</h1>
        <p className="app-subtitle">Distributed cache &middot; Consistent hashing &middot; Recency-aware ranking</p>
      </header>

      <main className="app-main">
        <div className="search-section">
          <SearchBox
            onSearch={handleSearch}
            onCacheUpdate={handleCacheUpdate}
          />

          {cacheInfo && (
            <CacheDebugBar
              cacheHit={cacheInfo.hit}
              cacheNode={cacheInfo.node}
              latencyMs={cacheInfo.latency}
            />
          )}

          {searchResult && (
            <div className="search-result">
              <span className="result-label">Result:</span>
              <span className="result-message">
                &ldquo;{searchResult.message}&rdquo; — searched for &ldquo;{searchResult.query}&rdquo;
              </span>
            </div>
          )}
        </div>

        <div className="bottom-panels">
          <TrendingSection />
          <MetricsPanel />
        </div>
      </main>
    </div>
  )
}

export default App
