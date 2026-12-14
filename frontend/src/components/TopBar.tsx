// The bar across the top: name, search, whether the news is fresh, and the view switch.
import type { CountrySummary, Status } from "../api";
import { timeAgo } from "../api";
import CountrySearch from "./CountrySearch";
import { AskIcon, GlobeIcon, InfoIcon, ListIcon, Logo } from "./icons";

interface Props {
  countries: CountrySummary[];
  status: Status | null;
  listView: boolean;
  canShowGlobe: boolean;
  onSelect: (iso2: string) => void;
  onHome: () => void;
  onToggleView: (list: boolean) => void;
  onAbout: () => void;
  onAsk: (() => void) | null; // null when there's no server to ask (the static demo)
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
  // Only say "delayed" when nothing has worked yet. One busy source among several isn't worth a warning.
  const delayed = status.sources.length > 0 && times.length === 0;
  return (
    <span className={`status-chip ${delayed ? "status-delayed" : "status-live"}`}
      title={delayed ? "The news sources aren't responding yet. We'll keep trying." : "New stories are checked every 5 minutes"}>
      <span className="status-dot" />
      {delayed ? "News delayed" : `Updated ${timeAgo(newest)}`}
    </span>
  );
}

export default function TopBar({ countries, status, listView, canShowGlobe, onSelect, onHome, onToggleView, onAbout, onAsk }: Props) {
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
        {onAsk && (
          <button className="ask-button" onClick={onAsk} title="Ask a question about the news">
            <AskIcon size={16} /> <span className="hide-mobile">Ask</span>
          </button>
        )}
        <button className="icon-button" onClick={onAbout} aria-label="How CyberPulse works" title="How it works">
          <InfoIcon />
        </button>
      </div>
    </header>
  );
}
