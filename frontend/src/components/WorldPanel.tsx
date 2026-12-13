// What you see before picking a country: the busiest countries this week
// and the worst attacks of the last 24 hours, anywhere in the world.
import type { CountrySummary, WorldOverview } from "../api";
import { BAND_COLORS } from "../colors";
import AttackCard from "./AttackCard";

interface Props {
  world: WorldOverview;
  countries: Map<string, CountrySummary>;
  onSelect: (iso2: string) => void;
}

export default function WorldPanel({ world, countries, onSelect }: Props) {
  return (
    <section className="panel" aria-label="World overview">
      <h2>Around the world</h2>
      <p className="muted">Spin the globe or search for a country to see its attacks and what to do.</p>

      <h3>Most attack news this week</h3>
      {world.busiest.length === 0 && <p className="muted">Collecting news. Scores appear as stories come in.</p>}
      <ol className="busiest">
        {world.busiest.map((c) => (
          <li key={c.iso2}>
            <button onClick={() => onSelect(c.iso2)}>
              <span className={`fi fi-${c.flag}`} aria-hidden />
              <span className="search-name">{c.name}</span>
              <span className="pill" style={{ background: BAND_COLORS[c.band] }}>{c.score} {c.band}</span>
            </button>
          </li>
        ))}
      </ol>

      <h3>Worst attacks in the last 24 hours</h3>
      {world.worst_recent.length === 0 && <p className="muted">Nothing reported in the last 24 hours yet.</p>}
      {world.worst_recent.map((a) => (
        <AttackCard key={a.id} attack={a} showCountry={countries.get(a.country)?.name} />
      ))}
    </section>
  );
}
