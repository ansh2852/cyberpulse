// One attack, answering three questions in plain words:
// What happened? Does it affect me? What should I do?
import { useState } from "react";
import { timeAgo, type AttackCard as Attack } from "../api";
import { RATING_COLORS } from "../colors";

export function RatingDots({ rating, label }: { rating: number; label: string }) {
  return (
    <span className="rating" aria-label={`How bad: ${rating} out of 5, ${label}`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className="dot" style={{ background: n <= rating ? RATING_COLORS[rating] : undefined }} />
      ))}
      <span className="rating-label">{rating}/5 {label}</span>
    </span>
  );
}

export default function AttackCard({ attack, showCountry }: { attack: Attack; showCountry?: string }) {
  const [open, setOpen] = useState(false);
  const [showTech, setShowTech] = useState(false);

  return (
    <article className="attack">
      <div className="attack-top">
        <span className="tag">{attack.type}</span>
        {attack.is_claim && <span className="tag tag-claim">Unconfirmed claim</span>}
        {showCountry && <span className="tag">{showCountry}</span>}
      </div>
      <h4>{attack.headline}</h4>
      <div className="attack-meta">
        <RatingDots rating={attack.rating} label={attack.rating_label} />
        <span>
          {timeAgo(attack.published_at)}
          {!attack.is_claim && ` · reported by ${attack.reported_by} ${attack.reported_by === 1 ? "site" : "sites"}`}
        </span>
      </div>

      <button className="link-button" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? "Hide" : "See what to do"}
      </button>

      {open && (
        <div className="attack-body">
          <p><b>What happened:</b> {attack.what_happened}</p>
          <p><b>Does it affect me:</b> {attack.does_it_affect_me}</p>
          <p><b>What to do:</b></p>
          <ol>{attack.what_to_do.map((step) => <li key={step}>{step}</li>)}</ol>
          <p className="muted">
            <b>Why {attack.rating}/5:</b>{" "}
            {attack.rating_reasons.length ? attack.rating_reasons.join(". ") : "Few details known yet"}.
            {attack.rating_may_change && " The rating may change as we learn more."}
          </p>
          <button className="link-button small" onClick={() => setShowTech(!showTech)}>
            {showTech ? "Hide technical details" : "Technical details"}
          </button>
          {showTech && (
            <p className="muted small">
              Source: {attack.details.source}
              {attack.details.notes && ` · ${attack.details.notes}`}
              {attack.details.link && (
                <> · <a href={attack.details.link} target="_blank" rel="noreferrer">Read the original</a></>
              )}
            </p>
          )}
        </div>
      )}
    </article>
  );
}
