import { useState, useRef, useCallback, useEffect } from 'react'
import { fetchSuggestions, submitSearch, Suggestion } from '../api'
import { SuggestionDropdown } from './SuggestionDropdown'

interface Props {
  onSearch: (query: string, message: string) => void
  onCacheUpdate: (hit: boolean, node: string, latency: number) => void
}

function useDebounce<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs)
    return () => clearTimeout(timer)
  }, [value, delayMs])
  return debounced
}

export function SearchBox({ onSearch, onCacheUpdate }: Props) {
  const [input, setInput] = useState('')
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [selectedIndex, setSelectedIndex] = useState(-1)
  const [isOpen, setIsOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // 300ms debounce prevents a backend call on every keystroke
  const debouncedInput = useDebounce(input, 300)

  useEffect(() => {
    if (debouncedInput.length === 0) {
      setSuggestions([])
      setIsOpen(false)
      return
    }

    let cancelled = false
    setLoading(true)
    setError(null)

    fetchSuggestions(debouncedInput)
      .then((data) => {
        if (cancelled) return
        setSuggestions(data.suggestions)
        setIsOpen(data.suggestions.length > 0)
        setSelectedIndex(-1)
        onCacheUpdate(data.cache_hit, data.cache_node, data.latency_ms)
      })
      .catch(() => {
        if (!cancelled) setError('Backend unreachable')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => { cancelled = true }
  }, [debouncedInput, onCacheUpdate])

  const doSearch = useCallback(async (query: string) => {
    if (!query.trim()) return
    setIsOpen(false)
    setSuggestions([])
    try {
      const res = await submitSearch(query)
      onSearch(query, res.message)
    } catch {
      onSearch(query, 'Error — backend unreachable')
    }
  }, [onSearch])

  const handleSelect = useCallback((query: string) => {
    setInput(query)
    doSearch(query)
  }, [doSearch])

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex((i) => Math.min(i + 1, suggestions.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex((i) => Math.max(i - 1, -1))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (selectedIndex >= 0 && isOpen) {
        handleSelect(suggestions[selectedIndex].query)
      } else {
        doSearch(input)
      }
    } else if (e.key === 'Escape') {
      setIsOpen(false)
    }
  }

  return (
    <div className="search-box-wrapper">
      <div className="search-input-row">
        <input
          ref={inputRef}
          className="search-input"
          type="text"
          placeholder="Search anything..."
          value={input}
          aria-label="Search"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => suggestions.length > 0 && setIsOpen(true)}
          onBlur={() => setTimeout(() => setIsOpen(false), 150)}
          autoComplete="off"
          spellCheck={false}
        />
        <button className="search-btn" onClick={() => doSearch(input)}>
          Search
        </button>
      </div>

      {loading && <div className="loading-bar" />}
      {error && <div className="error-msg">{error}</div>}

      {isOpen && (
        <SuggestionDropdown
          suggestions={suggestions}
          selectedIndex={selectedIndex}
          onSelect={handleSelect}
        />
      )}
    </div>
  )
}
