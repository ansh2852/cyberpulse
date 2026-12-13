// The search box: type "aus" and pick Australia from the list, with its flag.
// Fuse.js does forgiving "fuzzy" matching, and the aliases mean "USA", "UK"
// or "UAE" all work.
import { useMemo, useState } from "react";
import Fuse from "fuse.js";
import type { CountrySummary } from "../api";
import { BAND_COLORS } from "../colors";

interface Props {
  countries: CountrySummary[];
  onSelect: (iso2: string) => void;
}

export default function CountrySearch({ countries, onSelect }: Props) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);

  const fuse = useMemo(
    () => new Fuse(countries, { keys: ["name", "aliases", "iso2"], threshold: 0.35 }),
    [countries],
  );
  const results = text.trim() ? fuse.search(text).slice(0, 6).map((r) => r.item) : [];

  function choose(c: CountrySummary) {
    onSelect(c.iso2);
    setText("");
    setOpen(false);
  }

  // Arrow keys move through the list, Enter picks, Escape closes.
  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") setActive((a) => Math.min(a + 1, results.length - 1));
    else if (e.key === "ArrowUp") setActive((a) => Math.max(a - 1, 0));
    else if (e.key === "Enter" && results[active]) choose(results[active]);
    else if (e.key === "Escape") setOpen(false);
  }

  return (
    <div className="search">
      <input
        type="search"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls="search-results"
        aria-label="Search for a country"
        placeholder="Search a country, e.g. Japan"
        value={text}
        onChange={(e) => { setText(e.target.value); setActive(0); setOpen(true); }}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
      />
      {open && results.length > 0 && (
        <ul className="search-results" id="search-results" role="listbox">
          {results.map((c, i) => (
            <li
              key={c.iso2}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseDown={() => choose(c)}
              onMouseEnter={() => setActive(i)}
            >
              <span className={`fi fi-${c.flag}`} aria-hidden />
              <span className="search-name">{c.name}</span>
              <span className="pill" style={{ background: BAND_COLORS[c.band] }}>
                {c.score === null ? "No score" : c.score}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
