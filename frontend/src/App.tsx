// The whole page: search at the top, the globe, and a side panel that shows
// either the world overview or the country you picked.
// Everything refreshes every minute, so new attacks appear without reloading.
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type CountryDetail, type CountrySummary, type Status, type WorldOverview } from "./api";
import Globe from "./components/Globe";
import CountrySearch from "./components/CountrySearch";
import CountryPanel from "./components/CountryPanel";
import WorldPanel from "./components/WorldPanel";
import FreshnessStrip from "./components/FreshnessStrip";
import Legend from "./components/Legend";
import RankedList from "./components/RankedList";

const REFRESH_MS = 60_000;

// Can this device draw 3D graphics? If not, we show a list instead of the globe.
function canDraw3D(): boolean {
  try {
    return !!document.createElement("canvas").getContext("webgl");
  } catch {
    return false;
  }
}

export default function App() {
  const [countries, setCountries] = useState<CountrySummary[]>([]);
  const [world, setWorld] = useState<WorldOverview | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<CountryDetail | null>(null);
  const [error, setError] = useState(false);
  const [listView, setListView] = useState(() => !canDraw3D());

  const loadAll = useCallback(async () => {
    try {
      const [c, w, s] = await Promise.all([api.countries(), api.world(), api.status()]);
      setCountries(c);
      setWorld(w);
      setStatus(s);
      setError(false);
    } catch {
      setError(true);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, REFRESH_MS);
    return () => clearInterval(timer);
  }, [loadAll]);

  // Load the chosen country's card (and reload it with everything else).
  useEffect(() => {
    if (!selected) return setDetail(null);
    api.country(selected).then(setDetail).catch(() => setError(true));
  }, [selected, countries]);

  const byCode = useMemo(() => new Map(countries.map((c) => [c.iso2, c])), [countries]);

  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo" aria-hidden>◉</span>
          <div>
            <h1>CyberPulse</h1>
            <p>Cyber attack news from every country, in plain words</p>
          </div>
        </div>
        <CountrySearch countries={countries} onSelect={setSelected} />
        <button className="view-toggle" onClick={() => setListView(!listView)}>
          {listView ? "Show globe" : "Show as list"}
        </button>
      </header>

      {error && <div className="banner">We can't reach the server right now. We'll keep trying every minute.</div>}

      <main>
        <div className="map-area">
          {listView ? (
            <RankedList countries={countries} onSelect={setSelected} />
          ) : (
            <Globe countries={byCode} rings={world?.rings ?? []} selected={selected} onSelect={setSelected} />
          )}
          {!listView && <Legend />}
        </div>

        <aside>
          {detail ? (
            <CountryPanel country={detail} onClose={() => setSelected(null)} />
          ) : world ? (
            <WorldPanel world={world} countries={byCode} onSelect={setSelected} />
          ) : (
            <section className="panel"><p className="muted">Loading…</p></section>
          )}
        </aside>
      </main>

      <FreshnessStrip status={status} />
    </div>
  );
}
