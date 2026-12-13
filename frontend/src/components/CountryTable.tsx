// The list view: every country with a score in one table. Used when you pick "List",
// or automatically on devices that can't draw the 3D globe.
import type { CountrySummary } from "../api";
import { LevelPill } from "./Severity";

export default function CountryTable({ countries, onSelect }: { countries: CountrySummary[]; onSelect: (iso2: string) => void }) {
  const ranked = countries.filter((c) => c.score !== null).sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const quiet = countries.length - ranked.length;
  return (
    <div className="table-wrap">
      <table className="country-table">
        <thead>
          <tr><th>#</th><th>Country</th><th>Score</th><th className="num">Stories this week</th></tr>
        </thead>
        <tbody>
          {ranked.map((c, i) => (
            <tr key={c.iso2} onClick={() => onSelect(c.iso2)} tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && onSelect(c.iso2)}>
              <td className="rank">{i + 1}</td>
              <td><span className={`fi fi-${c.flag}`} aria-hidden /> {c.name}</td>
              <td><LevelPill score={c.score} band={c.band} trend={c.trend} /></td>
              <td className="num">{(c.news_this_week ?? 0) + (c.ransomware_this_week ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {quiet > 0 && <p className="list-note">{quiet} more countries don't have enough news this week to score.</p>}
    </div>
  );
}
