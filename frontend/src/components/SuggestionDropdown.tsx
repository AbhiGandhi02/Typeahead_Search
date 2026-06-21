import { Suggestion } from '../api'

interface Props {
  suggestions: Suggestion[]
  selectedIndex: number
  onSelect: (query: string) => void
}

export function SuggestionDropdown({ suggestions, selectedIndex, onSelect }: Props) {
  if (suggestions.length === 0) return null

  return (
    <ul className="suggestion-list" role="listbox">
      {suggestions.map((s, i) => (
        <li
          key={s.query}
          role="option"
          aria-selected={i === selectedIndex}
          className={`suggestion-item ${i === selectedIndex ? 'selected' : ''}`}
          onMouseDown={(e) => { e.preventDefault(); onSelect(s.query) }}
        >
          <span className="suggestion-query">{s.query}</span>
          <span className="suggestion-meta">
            <span className="suggestion-count">{s.count.toLocaleString()}</span>
            {s.recency_boost > 1.01 && (
              <span className="trending-badge" title={`Recency boost ×${s.recency_boost}`}>
                trending
              </span>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}
