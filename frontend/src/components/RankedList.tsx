// A simple ranked list of countries. Used when the device can't draw the 3D
// globe, and for anyone who prefers a list (it also works well with screen readers).
import type { CountrySummary } from "../api";
import { BAND_COLORS } from "../colors";

export default function RankedList({ countries, onSelect }: { countries: CountrySummary[]; onSelect: (iso2: string) => void }) {
  const scored = countries.filter((c) => c.score !== null).sort((a, b) => b.score! - a.score!);
  return (
    <div className="ranked">
      <h2>Countries by score this week</h2>
      <ol>
        {scored.map((c) => (
          <li key={c.iso2}>
            <button onClick={() => onSelect(c.iso2)}>
              <span className={`fi fi-${c.flag}`} aria-hidden />
              <span className="search-name">{c.name}</span>
              <span className="pill" style={{ background: BAND_COLORS[c.band] }}>{c.score} {c.band}</span>
            </button>
          </li>
        ))}
      </ol>
      <p className="muted">{countries.length - scored.length} countries don't have enough news this week for a score.</p>
    </div>
  );
}
