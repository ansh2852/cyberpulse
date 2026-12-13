import { BAND_COLORS, BAND_ORDER } from "../colors";

export default function Legend() {
  return (
    <div className="legend" aria-label="What the colours mean">
      {BAND_ORDER.map((band) => (
        <span key={band}><i style={{ background: BAND_COLORS[band] }} /> {band}</span>
      ))}
    </div>
  );
}
