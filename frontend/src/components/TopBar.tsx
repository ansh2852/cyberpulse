// The bar across the top: name, search, whether the news is fresh, and the view switch.
import type { CountrySummary, Status } from "../api";
import { timeAgo } from "../api";
import CountrySearch from "./CountrySearch";
import { GlobeIcon, InfoIcon, ListIcon, Logo } from "./icons";

interface Props {
  countries: CountrySummary[];
  status: Status | null;
  listView: boolean;
  canShowGlobe: boolean;
  onSelect: (iso2: string) => void;
  onHome: () => void;
  onToggleView: (list: boolean) => void;
  onAbout: () => void;
}

export function StatusChip({ status }: { status: Status | null }) {
  if (!status) return null;
  if (status.demo) {
    return (
      <span className="status-chip status-sample" title="The organisations in these stories are made up">
        <span className="status-dot" /> Sample data
      </span>
    );
  }
  const times = status.sources.map((s) => s.last_success).filter(Boolean) as string[];
  const newest = times.sort()[times.length - 1] ?? null;
  const delayed = status.sources.some((s) => s.last_error && !s.last_success);
  return (
    <span className={`status-chip ${delayed ? "status-delayed" : "status-live"}`}
      title={delayed ? "Some news sources aren't responding. We'll keep trying." : "New stories are checked every 15 minutes"}>
      <span className="status-dot" />
      {delayed ? "Some sources delayed" : `Updated ${timeAgo(newest)}`}
    </span>
  );
}

export default function TopBar({ countries, status, listView, canShowGlobe, onSelect, onHome, onToggleView, onAbout }: Props) {
  return (
    <header className="topbar">
      <a className="brand" href="#/" onClick={(e) => { e.preventDefault(); onHome(); }} aria-label="CyberPulse home">
        <Logo />
        <span className="brand-name">CyberPulse</span>
      </a>
      <CountrySearch countries={countries} onSelect={onSelect} />
      <div className="topbar-right">
        <span className="hide-mobile"><StatusChip status={status} /></span>
        {canShowGlobe && (
          <div className="segmented hide-mobile" role="radiogroup" aria-label="View">
            <button role="radio" aria-checked={!listView} onClick={() => onToggleView(false)}><GlobeIcon size={15} /> Globe</button>
            <button role="radio" aria-checked={listView} onClick={() => onToggleView(true)}><ListIcon size={15} /> List</button>
          </div>
        )}
        <button className="icon-button" onClick={onAbout} aria-label="How CyberPulse works" title="How it works">
          <InfoIcon />
        </button>
      </div>
    </header>
  );
}
