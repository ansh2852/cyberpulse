// The small key in the corner of the globe.
import { BAND_COLORS, BAND_ORDER } from "../colors";

export default function Legend() {
  return (
    <div className="legend" aria-label="What the colours mean">
      <span className="legend-title">Attack news vs a normal week</span>
      <span className="legend-items">
        {BAND_ORDER.map((b) => (
          <span key={b}><span className="level-dot" style={{ background: BAND_COLORS[b] }} />{b === "Not enough data" ? "No data" : b}</span>
        ))}
      </span>
    </div>
  );
}
