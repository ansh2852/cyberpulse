// The search box: type "jap" and pick Japan from the list, with its flag.
// Fuse.js does forgiving "fuzzy" matching, and the aliases mean "USA", "UK"
// or "UAE" all work. Press "/" anywhere to jump to the box.
import { useEffect, useMemo, useRef, useState } from "react";
import Fuse from "fuse.js";
import type { CountrySummary } from "../api";
import { LevelPill } from "./Severity";
import { SearchIcon } from "./icons";

interface Props {
  countries: CountrySummary[];
  onSelect: (iso2: string) => void;
}

export default function CountrySearch({ countries, onSelect }: Props) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const fuse = useMemo(
    () => new Fuse(countries, { keys: ["name", "aliases", "iso2"], threshold: 0.35 }),
    [countries],
  );
  const results = text.trim() ? fuse.search(text).slice(0, 6).map((r) => r.item) : [];

  // "/" focuses the search box, unless you're already typing somewhere.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
      if (e.key === "/" && !typing) {
        e.preventDefault();
        input.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function choose(c: CountrySummary) {
    onSelect(c.iso2);
    setText("");
    setOpen(false);
    input.current?.blur();
  }

  // Arrow keys move through the list, Enter picks, Escape closes.
  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter" && results[active]) choose(results[active]);
    else if (e.key === "Escape") { setText(""); setOpen(false); input.current?.blur(); }
  }

  const showList = open && text.trim().length > 0;
  return (
    <div className="search">
      <SearchIcon size={16} />
      <input
        ref={input}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        aria-expanded={showList}
        aria-controls="search-results"
        aria-label="Search for a country"
        placeholder="Search a country"
        value={text}
        onChange={(e) => { setText(e.target.value); setActive(0); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
      />
      <kbd className="search-key" aria-hidden>/</kbd>
      {showList && (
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
              <LevelPill score={c.score} band={c.band} />
            </li>
          ))}
          {results.length === 0 && <li className="search-empty">No country matches "{text}"</li>}
        </ul>
      )}
    </div>
  );
}
