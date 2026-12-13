// The card for one country: its score, why it has that score, and this week's attacks.
import type { CountryDetail } from "../api";
import { BAND_COLORS } from "../colors";
import AttackCard from "./AttackCard";

const TREND_WORDS = { up: "↑ Up from last week", down: "↓ Down from last week", steady: "→ About the same as last week" };

export default function CountryPanel({ country, onClose }: { country: CountryDetail; onClose: () => void }) {
  const hasScore = country.score !== null;
  return (
    <section className="panel" aria-label={`${country.name} details`}>
      <button className="close" onClick={onClose} aria-label="Back to world overview">← World</button>
      <h2><span className={`fi fi-${country.flag}`} aria-hidden /> {country.name}</h2>

      <div className="score-row">
        <div className="score-big" style={{ borderColor: BAND_COLORS[country.band] }}>
          {hasScore ? country.score : "–"}
          <small>/100</small>
        </div>
        <div>
          <div className="band" style={{ color: BAND_COLORS[country.band] }}>{country.band}</div>
          {country.trend && <div className="muted">{TREND_WORDS[country.trend]}</div>}
        </div>
      </div>
      <p>{country.score_in_words}</p>

      {hasScore && (
        <details className="why">
          <summary>Why this score?</summary>
          <ul>
            <li>
              News about attacks: <b>{country.news_this_week}</b> stories this week, a normal week has{" "}
              {country.news_normal_week}. Adds <b>{country.news_part}</b> of 50 points.
            </li>
            <li>
              Criminal groups' claims: <b>{country.ransomware_this_week}</b> this week, a normal week has{" "}
              {country.ransomware_normal_week}. Adds <b>{country.ransomware_part}</b> of 50 points.
            </li>
          </ul>
          {country.still_learning && (
            <p className="muted">We're still learning what a normal week looks like, so for now countries are compared with each other.</p>
          )}
        </details>
      )}

      <h3>This week's attacks</h3>
      {country.attacks.length === 0 && <p className="muted">No attack news for {country.name} this week.</p>}
      {country.attacks.map((a) => <AttackCard key={a.id} attack={a} />)}

      {country.claims.length > 0 && (
        <>
          <h3>Claims by criminal groups</h3>
          <p className="muted small">Criminals post these to pressure victims. They may be false or old.</p>
          {country.claims.map((a) => <AttackCard key={a.id} attack={a} />)}
        </>
      )}

      <div className="caveats">
        <b>Good to know</b>
        <ul>{country.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
      </div>
    </section>
  );
}
