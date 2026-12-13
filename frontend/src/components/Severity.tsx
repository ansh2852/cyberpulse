// Small pieces used in many places: the 1 to 5 "how bad" meter and the
// country threat-level pill. Both always show a word next to the colour.
import { BAND_COLORS, RATING_COLORS } from "../colors";
import type { Band } from "../api";
import { TrendIcon } from "./icons";

export function SeverityMeter({ rating, label, large }: { rating: number; label: string; large?: boolean }) {
  return (
    <span className={`severity ${large ? "severity-large" : ""}`} title={`How bad: ${rating} out of 5`}
      aria-label={`How bad: ${rating} out of 5, ${label}`}>
      <span className="severity-bars" aria-hidden>
        {[1, 2, 3, 4, 5].map((n) => (
          <span key={n} style={{ background: n <= rating ? RATING_COLORS[rating] : undefined }} />
        ))}
      </span>
      <span className="severity-label">{label}</span>
    </span>
  );
}

export function LevelPill({ score, band, trend }: { score: number | null; band: Band; trend?: string | null }) {
  const trendWords = trend === "up" ? ", rising" : trend === "down" ? ", falling" : "";
  return (
    <span className="level-pill" aria-label={score === null ? "Not enough data" : `${score} out of 100, ${band}${trendWords}`}>
      <span className="level-dot" style={{ background: BAND_COLORS[band] }} aria-hidden />
      {score === null ? (
        <span className="muted">Not enough data</span>
      ) : (
        <>
          <b>{score}</b>
          <span className="level-band">{band}</span>
          <span className={`trend trend-${trend}`}><TrendIcon trend={trend} /></span>
        </>
      )}
    </span>
  );
}

// Grey placeholder rows while something is loading, so the layout doesn't jump.
export function SkeletonRows({ count = 5 }: { count?: number }) {
  return (
    <div className="skeleton-list" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => (
        <div className="skeleton-row" key={i}>
          <span className="sk sk-short" />
          <span className="sk" />
          <span className="sk sk-mid" />
        </div>
      ))}
    </div>
  );
}
