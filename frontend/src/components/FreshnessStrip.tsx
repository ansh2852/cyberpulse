// The thin bar at the bottom: when each source last updated.
// It shows the data is live, and it's honest when a source is having trouble.
import { timeAgo, type Status } from "../api";

const PLAIN_NAMES: Record<string, string> = {
  gdelt: "World news",
  "ransomware.live": "Criminal group claims",
  sample: "Sample data",
};

export default function FreshnessStrip({ status }: { status: Status | null }) {
  if (!status) return null;
  return (
    <footer className="freshness" aria-live="polite">
      {status.demo && <span className="demo-badge">Showing sample data, not real news</span>}
      {status.sources.length === 0 && <span>Getting the first data, this takes about a minute…</span>}
      {status.sources.map((s) => (
        <span key={s.source} className={s.last_error ? "stale" : ""}>
          {PLAIN_NAMES[s.source] ?? s.source}: updated {timeAgo(s.last_success)}
          {s.last_error && " (having trouble, will retry)"}
        </span>
      ))}
    </footer>
  );
}
